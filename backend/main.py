import asyncio
import json
import math
import re
import threading
import time
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

import paho.mqtt.client as mqtt
from fastapi import (
    Depends,
    FastAPI,
    HTTPException,
    Request,
    Response,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from funciones.database import (
    BACKUP_DIR,
    ZONA_LOCAL,
    init_db,
    insertar_medicion,
    insertar_referencia,
    listar_respaldos,
    obtener_historial,
    obtener_ultima_referencia,
    respaldar_base_datos,
)
from funciones.openmeteo import obtener_openmeteo
from funciones.siga import consultar_siga
from funciones.consultar_datos import CLAVES_AGREGADOS, consultar_datos

from funciones.alerta import activar_sonido, evaluar_alertas
from funciones.auth import (
    ADMIN_ROL,
    COOKIE_NOMBRE,
    aplicar_cookie,
    auth_configurada,
    bloqueo_restante,
    borrar_cookie,
    cerrar_sesion,
    crear_sesion,
    credenciales_validas,
    ip_cliente,
    limpiar_fallos,
    listar_auditoria,
    RUTA_AUDITORIA,
    obtener_sesion,
    registrar_auditoria,
    registrar_fallo,
    requiere_admin,
    sesion_publica_desde_request,
)
from funciones.sistema import (
    invalidar_cache as invalidar_cache_sistema,
    obtener_metricas_sistema,
)

# Configuración MQTT: vive en credentials.py (gitignoreado).
# El broker puede ser local o remoto (nube); la estación y el backend
# solo deben coincidir en host/puerto/TLS/tópico. Si el archivo no
# existe —o es una versión antigua— se usan valores por defecto.
try:
    import credentials as _cred
except ModuleNotFoundError:
    _cred = None
    print(
        "[MQTT] AVISO: backend/credentials.py no existe - "
        "usando broker local sin credenciales"
    )

MQTT_HOST = getattr(_cred, "MQTT_HOST", "127.0.0.1")
MQTT_PORT = getattr(_cred, "MQTT_PORT", 1883)
MQTT_USER = getattr(_cred, "MQTT_USER", None)
MQTT_PASS = getattr(_cred, "MQTT_PASS", None)
# TLS para brokers en la nube (p. ej. 8883). Opcional, por defecto OFF
# para no romper un Mosquitto local existente.
MQTT_TLS = getattr(_cred, "MQTT_TLS", False)
# Ruta a un CA propio (self-signed). Vacío = usar CAs del sistema.
MQTT_CA_CERTS = getattr(_cred, "MQTT_CA_CERTS", None)
# Solo para pruebas con certificados auto-firmados SIN CA cargada.
MQTT_TLS_INSECURE = getattr(_cred, "MQTT_TLS_INSECURE", False)

# Orígenes permitidos para CORS. El dashboard se sirve desde el mismo
# backend, así que no necesita CORS; se dejan solo los locales por si se
# prueba el frontend por separado. Para la LAN alcanza con el mismo origen.
CORS_ORIGENES = list(getattr(_cred, "CORS_ORIGENES", [
    "http://localhost:8000",
    "http://127.0.0.1:8000",
]))


# ============================================================
# CONFIGURACIÓN
# ============================================================

MQTT_TOPIC = "estacion/telemetria"

ALTURA_M = 90.0


# Tiempo de espera para reconectar MQTT
INTERVALO_RECONEXION_MQTT = 5

# Frecuencia de consulta de la referencia regional (Open-Meteo).
# El modelo actualiza su estado cada ~15 min; consultar más seguido
# no aporta datos nuevos y el índice único deduplica igual.
INTERVALO_REFERENCIA_S = 900

# Frecuencia con la que se recalculan los agregados diarios y se
# empujan al dashboard (mínimos, máximos, promedios y lluvia del modelo).
INTERVALO_AGREGADOS_S = 15

# Cadencia del snapshot de recursos del sistema enviado por /ws/sistema.
INTERVALO_SISTEMA_S = 3.0

# Cada ventana de 1 minuto se cierra y se escribe en SQLite con esta
# cadencia de chequeo (el minuto natural se cierra solo, sin esperar
# que llegue una medición nueva).
INTERVALO_CIERRE_MINUTO_S = 2.0

# Respaldo de la estación física. Orden obligatorio:
#   1.º estación física (MQTT en vivo)
#   2.º SIGA-INTA, estación automática Rafaela (A872862)
#   3.º Open-Meteo (modelo)
# Mientras la estación no responde, la consulta al respaldo se hace cada
# 1 hora. Al restablecerse la conexión se abre una ventana de
# estabilización: controles cada 15 min durante 2 h; si no hay cortes en
# ese lapso, se vuelve al tiempo real.
FALLBACK_SENSOR_S = 60.0
# El silencio MQTT se chequea seguido para detectar la caída sin esperar
# a que termine un ciclo largo.
FALLBACK_CHEQUEO_S = 10.0
# Cadencia de consulta al respaldo mientras la estación está caída.
FALLO_CONSULTA_S = 60 * 60
# Ventana de estabilización después de reconectar.
RECUPERACION_CHEQUEO_S = 15 * 60
RECUPERACION_DURACION_S = 2 * 60 * 60
# Si la referencia de Open-Meteo es más vieja que esto, se refresca antes
# de usarla como último nivel del respaldo.
FALLBACK_REFERENCIA_MAX_EDAD_S = 300.0

# Bitácora en texto plano: todo lo que hace la estación queda registrado
# (caídas, consultas al SIGA, respaldo Open-Meteo, reconexión y ventana de
# estabilización). La carpeta `logs/` está en .gitignore.
BITACORA_RUTA = Path(__file__).resolve().parent / "logs" / "bitacora_estacion.txt"
BITACORA_MAX_BYTES = 2 * 1024 * 1024

# Respaldo automático de SQLite. La copia es consistente (API backup),
# se verifica con PRAGMA integrity_check y se conservan las últimas N.
# Cada 6 h son ~4 copias/día: con retención de 8 cubre ~2 días.
INTERVALO_RESPALDO_S = 6 * 60 * 60
RESPALDO_INICIAL_S = 20.0
RESPALDOS_A_RETENER = 8

# Coordenadas de la estación (Rafaela, Santa Fe, Argentina).
# Son la ubicación del microclima: la referencia del modelo se
# interpola a este punto.
LATITUD_ESTACION = -31.2262
LONGITUD_ESTACION = -61.4903


# ============================================================
# ESTADO GLOBAL DE LA ESTACIÓN
# ============================================================

# Estado inicial: None (no ceros). Un cero parecería una medición
# real de 0 °C; un None el dashboard lo muestra como "--".
latest_data = {
    "t_dht": None,
    "humedad": None,
    "t_bmp": None,
    "presion": None,
    "rssi": None,
    # Temperatura interna del chip ESP32 (temperatureRead()). Es
    # orientativa y NO mide la temperatura ambiente.
    "t_chip": None,

    "altitud": None,
    "punto_rocio": None,
    "sensacion_termica": None,

    "humedad_absoluta": None,
    "vpd": None,
    "bulbo_humedo": None,
    "base_nubes": None,
    "presion_mar": None,
    "densidad_aire": None,

    "timestamp": None,

    # Mensajes de alerta activos (se envían por WebSocket al dashboard).
    "alertas": [],

    # Procedencia de temperatura/humedad/presión: "estacion" u
    # "open-meteo (fallback)".
    "fuente_sensores": None,

    # Referencia regional (modelo). Se completa en tarea_referencia().
    "vel_viento": None,
    "raf_viento": None,
    "viento_direccion": None,
    "lluvia_mm_h": None,
    "fuente_viento": None,
    "fuente_lluvia": None,
    # Alias con el nombre de columna de SQLite.
    "viento_velocidad": None,
    "viento_rafaga": None,

    # Agregados diarios / última hora (tarea_agregados).
    **{clave: None for clave in CLAVES_AGREGADOS},

    # Grupo "Día" (Open-Meteo) y "Conexión".
    "dia": None,
    "noche": None,
    "lunar": None,
    "h_solar": None,
    "med-solar": None,
    "servidor": None,
    "calidad": None,
}


# ============================================================
# VARIABLES GLOBALES DE EJECUCIÓN
# ============================================================

main_loop = None

# Estado de conexión MQTT, usado por /health.
mqtt_conectado = False

# Última referencia regional (Open-Meteo). Es MODELO, no medición local:
# se marca la fuente en cada valor para que nunca se confunda con el
# instrumento propio de la estación.
referencia_actual = {
    "fecha_observacion": None,
    "temp_c": None,
    "humedad": None,
    "presion_superficie_hpa": None,
    "presion_msl_hpa": None,
    "vel_viento": None,
    "raf_viento": None,
    "viento_direccion": None,
    "lluvia_mm_h": None,
    "salida_sol": None,
    "puesta_sol": None,
    "fuente": None,
}

# Últimos agregados calculados. Se reinyectan en latest_data cada vez
# que una medición MQTT reconstruye el estado (que si no los borraría).
agregados_actuales = {}

# Reloj monotonico: detecta cuándo dejaron de llegar mediciones reales.
ultimo_mqtt_ms = None
ultima_referencia_ms = None
usando_fallback = False

# ------------------------------------------------------------
# Estado de conexión de la estación física y ventana de recuperación.
#   "en_linea"     -> llega telemetría en vivo; no se consulta respaldo.
#   "recuperacion" -> volvió la estación; se controla cada 15 min durante 2 h.
#   "sin_estacion" -> no hay telemetría; respaldo cada 1 hora.
# El estado se comparte entre el hilo MQTT y la tarea asíncrona.
# ------------------------------------------------------------
estado_estacion = "en_linea"
inicio_recuperacion_ms = None
ultimo_control_recuperacion_ms = None
ultimo_intento_fallback_ms = None
primera_telemetria_registrada = False
estado_estacion_lock = threading.Lock()
bitacora_lock = threading.Lock()

# Resultado del último respaldo de SQLite, expuesto en /health.
ultimo_respaldo = {
    "cuando": None,
    "archivo": None,
    "bytes": None,
    "filas": None,
    "verificacion": None,
    "ok": None,
    "error": None,
}

mqtt_queue = asyncio.Queue()

# Muestras crudas agrupadas por (minuto natural UTC, fuente_sensores).
# Solo se escriben en SQLite al cerrar el minuto: una fila promediada
# por minuto y por fuente. El estado WebSocket sigue siendo instantáneo.
acumuladores_minuto = {}


# ============================================================
# FUNCIONES METEOROLÓGICAS
# ============================================================

def calcular_altitud(presion_hpa, p0_hpa=1032.0):
    """
    Calcula una altitud aproximada a partir de la presión atmosférica.

    Args:
        presion_hpa (float): Presión atmosférica medida en hPa.
        p0_hpa (float): Presión de referencia.

    Returns:
        float: Altitud aproximada en metros.
    """

    if presion_hpa <= 0:
        return 0.0

    altitud = 44330.0 * (
        1.0 - (presion_hpa / p0_hpa) ** 0.1903
    )

    return round(altitud, 1)


def calcular_punto_rocio(temp_c, humedad_pct):
    """
    Calcula el punto de rocío mediante la aproximación de Magnus.

    Args:
        temp_c (float): Temperatura en °C.
        humedad_pct (float): Humedad relativa en %.

    Returns:
        float: Punto de rocío en °C.
    """

    if humedad_pct <= 0:
        return 0.0

    a = 17.27
    b = 237.7

    alpha = (
        (a * temp_c) / (b + temp_c)
        + math.log(humedad_pct / 100.0)
    )

    punto_rocio = (b * alpha) / (a - alpha)

    return round(punto_rocio, 1)


def calcular_sensacion_termica(temp_c, humedad_pct):
    """
    Calcula una aproximación de sensación térmica.

    Para temperaturas inferiores a 27 °C se utiliza
    una aproximación de Steadman.

    Para temperaturas superiores se utiliza
    la fórmula de Rothfusz del índice de calor.
    """

    if humedad_pct <= 0:
        return round(temp_c, 1)

    # Conversión a Fahrenheit
    temp_f = temp_c * 9 / 5 + 32

    # Aproximación para temperaturas moderadas
    if temp_c < 27:
        hi_f = (
            0.5
            * (
                temp_f
                + 61.0
                + ((temp_f - 68.0) * 1.2)
                + (humedad_pct * 0.094)
            )
        )

    else:
        h = humedad_pct

        hi_f = (
            -42.379
            + 2.04901523 * temp_f
            + 10.14333127 * h
            - 0.22475541 * temp_f * h
            - 0.00683783 * temp_f ** 2
            - 0.05481717 * h ** 2
            + 0.00122874 * temp_f ** 2 * h
            + 0.00085282 * temp_f * h ** 2
            - 0.00000199 * temp_f ** 2 * h ** 2
        )

    sensacion_c = (hi_f - 32) * 5 / 9

    return round(max(temp_c, sensacion_c), 1)


def presion_vapor_saturacion(temp_c):
    """
    Calcula la presión de vapor de saturación.

    Args:
        temp_c (float): Temperatura en °C.

    Returns:
        float: Presión de vapor de saturación en hPa.
    """

    return 6.112 * math.exp(
        (17.62 * temp_c) / (243.12 + temp_c)
    )


def presion_vapor(temp_c, humedad_pct):
    """
    Calcula la presión parcial de vapor de agua.
    """

    return (
        humedad_pct
        / 100.0
        * presion_vapor_saturacion(temp_c)
    )


def calcular_humedad_absoluta(temp_c, humedad_pct):
    """
    Calcula la humedad absoluta.

    Returns:
        float: g/m³
    """

    vapor = presion_vapor(temp_c, humedad_pct)

    return (
        216.7
        * vapor
        / (temp_c + 273.15)
    )


def calcular_vpd(temp_c, humedad_pct):
    """
    Calcula el déficit de presión de vapor (VPD).

    Returns:
        float: kPa
    """

    saturacion = presion_vapor_saturacion(temp_c)
    vapor = presion_vapor(temp_c, humedad_pct)

    return (saturacion - vapor) / 10


def calcular_presion_nivel_mar(presion_hpa, altura_m, temp_c):
    """
    Estima la presión atmosférica equivalente al nivel del mar.

    Returns:
        float: hPa
    """

    if presion_hpa <= 0:
        return 0.0

    denominador = (
        temp_c
        + 0.0065 * altura_m
        + 273.15
    )

    return (
        presion_hpa
        * (
            1
            - (
                0.0065
                * altura_m
                / denominador
            )
        ) ** -5.257
    )


def calcular_densidad_aire(presion_hpa, temp_c, humedad_pct):
    """
    Calcula la densidad del aire húmedo.

    Returns:
        float: kg/m³
    """

    vapor_hpa = presion_vapor(
        temp_c,
        humedad_pct
    )

    vapor_pa = vapor_hpa * 100
    presion_pa = presion_hpa * 100

    presion_aire_seco = presion_pa - vapor_pa

    temperatura_k = temp_c + 273.15

    densidad_aire_seco = (
        presion_aire_seco
        / (287.058 * temperatura_k)
    )

    densidad_vapor = (
        vapor_pa
        / (461.495 * temperatura_k)
    )

    return densidad_aire_seco + densidad_vapor


def calcular_bulbo_humedo(temp_c, humedad_pct):
    """
    Aproximación de temperatura de bulbo húmedo
    mediante Stull (2011).
    """

    return (
        temp_c
        * math.atan(
            0.151977
            * math.sqrt(humedad_pct + 8.313659)
        )
        + math.atan(temp_c + humedad_pct)
        - math.atan(humedad_pct - 1.676331)
        + 0.00391838
        * humedad_pct ** 1.5
        * math.atan(0.023101 * humedad_pct)
        - 4.686035
    )


# ============================================================
# CONSTRUCCIÓN DE LOS DATOS METEOROLÓGICOS
# ============================================================

def construir_datos(
    t_dht,
    humedad,
    t_bmp,
    presion,
    rssi,
    ts_adquisicion=None,
    lux=None,
    t_chip=None,
):
    """
    Construye el objeto final que utilizará
    el backend, WebSocket y base de datos.
    """

    # Solo se calculan derivadas si las variables de entrada existen.
    hay_datos_humedad = t_dht is not None and humedad is not None

    datos = {
        "t_dht": t_dht,
        "humedad": humedad,
        "t_bmp": t_bmp,
        "presion": presion,
        "rssi": rssi,
        # Iluminancia del BH1750 (Nano → ESP32 → MQTT). None si el sensor
        # falló o si el dato viene del fallback (Open-Meteo no da lux).
        "lux": lux,

        # Temperatura interna del chip ESP32 (sensor del propio SoC).
        # Orientativa (±5 °C): sube con el Wi-Fi y no es temperatura
        # ambiente. El fallback de Open-Meteo no la inventa: queda None.
        "t_chip": t_chip,

        # La altitud de la estación es una constante geográfica, no una
        # medición: la altitud derivada de la presión solo refleja el
        # ruido barométrico (±1 hPa equivale a ±8-10 m).
        "altitud": ALTURA_M,

        "punto_rocio": (
            calcular_punto_rocio(t_dht, humedad)
            if hay_datos_humedad
            else None
        ),

        "sensacion_termica": (
            calcular_sensacion_termica(t_dht, humedad)
            if hay_datos_humedad
            else None
        ),

        # Prioridad del timestamp: hora de adquisición del ESP32.
        # Si no llegó (o era inválida), se usa la hora de recepción.
        # "timestamp": para el frontend (puede ser epoch de respaldo).
        # "ts_adquisicion": para la DB — DEBE conservar el ISO UTC
        #   del ESP32 tal cual; sin esta clave, insertar_medicion
        #   guarda NULL y se pierde la hora real de adquisición.
        "timestamp": (
            ts_adquisicion
            if ts_adquisicion is not None
            else int(time.time())
        ),

        "ts_adquisicion": ts_adquisicion,
    }

    # --------------------------------------------------------
    # Variables relacionadas con humedad
    # --------------------------------------------------------

    if humedad is not None and humedad > 0:

        datos["humedad_absoluta"] = round(
            calcular_humedad_absoluta(
                t_dht,
                humedad
            ),
            1,
        )

        datos["vpd"] = round(
            calcular_vpd(
                t_dht,
                humedad
            ),
            2,
        )

        datos["bulbo_humedo"] = round(
            calcular_bulbo_humedo(
                t_dht,
                humedad
            ),
            1,
        )

        datos["base_nubes"] = round(
            max(
                0.0,
                125
                * (
                    t_dht
                    - datos["punto_rocio"]
                ),
            ),
            1,
        )

    else:
        datos["humedad_absoluta"] = None
        datos["vpd"] = None
        datos["bulbo_humedo"] = None
        datos["base_nubes"] = None

    # --------------------------------------------------------
    # Variables relacionadas con presión
    # --------------------------------------------------------

    if presion is not None and presion > 0:

        datos["presion_mar"] = round(
            calcular_presion_nivel_mar(
                presion,
                ALTURA_M,
                t_bmp,
            ),
            1,
        )

        if humedad is not None and humedad > 0:
            datos["densidad_aire"] = round(
                calcular_densidad_aire(
                    presion,
                    t_dht,
                    humedad,
                ),
                3,
            )
        else:
            datos["densidad_aire"] = None

    else:
        datos["presion_mar"] = None
        datos["densidad_aire"] = None

    return datos


# ============================================================
# CAMPOS DERIVADOS LOCALES (DÍA / CONEXIÓN)
# ============================================================

_inicio_backend = time.monotonic()


def calidad_wifi(rssi):
    # Etiqueta legible de calidad Wi-Fi a partir del RSSI (dBm).
    if rssi is None:
        return None
    try:
        rssi = int(rssi)
    except (TypeError, ValueError):
        return None
    if rssi >= -50:
        return "Excelente"
    if rssi >= -60:
        return "Buena"
    if rssi >= -70:
        return "Regular"
    if rssi >= -80:
        return "Débil"
    return "Muy débil"


def uptime_servidor_min():
    # Minutos desde que inició el proceso backend.
    return max(0, int((time.monotonic() - _inicio_backend) / 60))


def _fase_lunar_nombre(fecha):
    # Nombre de fase lunar en español (aproximación astronómica simple).
    # Referencia: luna nueva 2000-01-06 18:14 UTC (ciclo sinódico 29.530588853 días).
    ref = datetime(2000, 1, 6, 18, 14, tzinfo=timezone.utc)
    dt = fecha if fecha.tzinfo else fecha.replace(tzinfo=timezone.utc)
    dias = (dt - ref).total_seconds() / 86400.0
    ciclo = 29.530588853
    edad = dias % ciclo
    if edad < 0:
        edad += ciclo
    frac = edad / ciclo
    if frac < 0.0625 or frac >= 0.9375:
        return "Luna nueva"
    if frac < 0.1875:
        return "Creciente"
    if frac < 0.3125:
        return "Cuarto creciente"
    if frac < 0.4375:
        return "Gibosa creciente"
    if frac < 0.5625:
        return "Luna llena"
    if frac < 0.6875:
        return "Gibosa menguante"
    if frac < 0.8125:
        return "Cuarto menguante"
    return "Menguante"


def _ecuacion_tiempo_minutos(dia_anio):
    # Ecuación del tiempo (minutos), aproximación suficiente para display.
    b = 2 * math.pi * (dia_anio - 81) / 364.0
    return 9.87 * math.sin(2 * b) - 7.53 * math.cos(b) - 1.5 * math.sin(b)


def _mediodia_solar_local(fecha_local, longitud):
    # Hora local aproximada del mediodía solar.
    # Argentina usa UTC-3 fijo todo el año.
    tz_offset_h = -3.0
    meridiano_estandar = 15.0 * tz_offset_h
    correccion_min = 4.0 * (longitud - meridiano_estandar) + _ecuacion_tiempo_minutos(fecha_local.timetuple().tm_yday)
    mediodia = fecha_local.replace(hour=12, minute=0, second=0, microsecond=0)
    return mediodia - timedelta(minutes=correccion_min)


def campos_dia_para_estado(ahora_utc=None):
    # Campos del grupo "Día" y "Conexión" (no dependen de la medición MQTT).
    ahora_utc = ahora_utc or datetime.now(timezone.utc)
    ahora_local = ahora_utc.astimezone(ZONA_LOCAL)
    mediodia = _mediodia_solar_local(ahora_local, LONGITUD_ESTACION)
    # Hora solar aproximada: hora local + corrección (mediodía solar -> 12:00).
    correccion = mediodia - ahora_local.replace(hour=12, minute=0, second=0, microsecond=0)
    hora_solar = ahora_local + correccion

    def _fmt_hora_local_iso(iso_utc):
        if not iso_utc:
            return None
        try:
            dt = datetime.fromisoformat(iso_utc)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(ZONA_LOCAL).strftime("%H:%M")
        except (TypeError, ValueError):
            return None

    return {
        "dia": _fmt_hora_local_iso(referencia_actual.get("salida_sol")),
        "noche": _fmt_hora_local_iso(referencia_actual.get("puesta_sol")),
        "lunar": _fase_lunar_nombre(ahora_utc),
        "h_solar": hora_solar.strftime("%H:%M"),
        "med-solar": mediodia.strftime("%H:%M"),
        "servidor": uptime_servidor_min(),
        "calidad": calidad_wifi(latest_data.get("rssi")),
    }


# ============================================================
# REFERENCIA REGIONAL Y FALLBACK
# ============================================================

def _hora_local_texto(ahora=None):
    """Fecha y hora local de la estación para la bitácora."""
    momento = ahora or datetime.now(timezone.utc)
    return momento.astimezone(ZONA_LOCAL).strftime("%Y-%m-%d %H:%M:%S")


def _horario_local_texto(segundos_desde_ahora):
    """Hora local futura, para anunciar la próxima consulta."""
    momento = datetime.now(timezone.utc) + timedelta(seconds=segundos_desde_ahora)
    return momento.astimezone(ZONA_LOCAL).strftime("%H:%M")


def registrar_bitacora(categoria, mensaje):
    """Agrega una línea a la bitácora `.txt` de la estación.

    La escritura es segura entre hilos y nunca interrumpe la operación:
    si el disco falla, el error se informa por consola y se continúa.
    Rota el archivo cuando supera BITACORA_MAX_BYTES (conserva `.1`).
    """
    linea = f"{_hora_local_texto()} [{categoria}] {mensaje}"

    try:
        with bitacora_lock:
            BITACORA_RUTA.parent.mkdir(parents=True, exist_ok=True)

            if (
                BITACORA_RUTA.exists()
                and BITACORA_RUTA.stat().st_size >= BITACORA_MAX_BYTES
            ):
                anterior = BITACORA_RUTA.with_name(
                    BITACORA_RUTA.name + ".1"
                )
                try:
                    if anterior.exists():
                        anterior.unlink()
                    BITACORA_RUTA.replace(anterior)
                except OSError:
                    pass

            archivo_nuevo = not BITACORA_RUTA.exists()

            with BITACORA_RUTA.open(
                "a", encoding="utf-8", newline=""
            ) as archivo:
                if archivo_nuevo:
                    archivo.write(
                        "\ufeffBitácora de la estación meteorológica (Rafaela)\r\n"
                    )
                    archivo.write("=" * 60 + "\r\n")
                archivo.write(linea + "\r\n")

    except OSError as error:
        print(f"[BITACORA ERROR] {error}: {linea}")


def _valor_bitacora(valor, decimales=1):
    """Formatea un número para la bitácora; None se muestra como s/dato."""
    if valor is None:
        return "s/dato"
    try:
        return f"{float(valor):.{decimales}f}"
    except (TypeError, ValueError):
        return str(valor)


def _resumen_siga(datos):
    return (
        f"{datos.get('id_interno')} · "
        f"temp {_valor_bitacora(datos.get('temp_c'))} °C · "
        f"hum {_valor_bitacora(datos.get('humedad'), 0)} % · "
        f"lluvia {_valor_bitacora(datos.get('lluvia_mm'))} mm · "
        f"obs {datos.get('fecha_observacion')}"
    )


def _resumen_openmeteo(datos):
    return (
        "modelo · "
        f"temp {_valor_bitacora(datos.get('temp_c'))} °C · "
        f"hum {_valor_bitacora(datos.get('humedad'), 0)} % · "
        f"viento {_valor_bitacora(datos.get('viento_kmh'))} km/h · "
        f"lluvia {_valor_bitacora(datos.get('lluvia_mm_h'))} mm/h · "
        f"obs {datos.get('fecha_observacion')}"
    )


def actualizar_referencia(datos: dict) -> None:
    """Guarda en memoria la última respuesta del modelo (Open-Meteo)."""
    global referencia_actual, ultima_referencia_ms

    referencia_actual.update(
        {
            "fecha_observacion": datos.get("fecha_observacion"),
            "temp_c": datos.get("temp_c"),
            "humedad": datos.get("humedad"),
            "presion_superficie_hpa": datos.get("presion_superficie_hpa"),
            "presion_msl_hpa": datos.get("presion_msl_hpa"),
            "vel_viento": datos.get("viento_kmh"),
            "raf_viento": datos.get("rafagas_kmh"),
            "viento_direccion": datos.get("viento_dir"),
            "lluvia_mm_h": datos.get("lluvia_mm_h"),
            "salida_sol": datos.get("salida_sol"),
            "puesta_sol": datos.get("puesta_sol"),
            "fuente": "open-meteo (modelo)",
        }
    )
    ultima_referencia_ms = time.monotonic()


def campos_referencia_para_estado(incluir_lluvia=True) -> dict:
    """Campos del modelo que se exponen en latest_data / WebSocket.

    Durante el respaldo SIGA la lluvia es una medición de su
    pluviómetro, no del modelo: en ese caso se llama con
    ``incluir_lluvia=False`` para no pisarla con Open-Meteo.
    """
    campos = {
        "vel_viento": referencia_actual["vel_viento"],
        "raf_viento": referencia_actual["raf_viento"],
        "viento_direccion": referencia_actual["viento_direccion"],
        "fuente_viento": referencia_actual["fuente"],
        # Alias con el nombre de columna de SQLite.
        "viento_velocidad": referencia_actual["vel_viento"],
        "viento_rafaga": referencia_actual["raf_viento"],
    }
    if incluir_lluvia:
        campos.update(
            {
                "lluvia_mm_h": referencia_actual["lluvia_mm_h"],
                "fuente_lluvia": referencia_actual["fuente"],
            }
        )
    campos.update(campos_dia_para_estado())
    return campos


def construir_fallback() -> dict | None:
    """Arma un estado con datos del modelo cuando no hay telemetría local.

    La temperatura del modelo se usa tanto para DHT22 como para BMP180;
    la presión se toma de `surface_pressure` (no de `pressure_msl`) para
    aproximar la presión absoluta local a la altitud de la estación.
    Devuelve None si todavía no hay referencia con temperatura válida.
    """
    if referencia_actual.get("temp_c") is None:
        return None

    datos = construir_datos(
        t_dht=referencia_actual["temp_c"],
        humedad=referencia_actual["humedad"],
        t_bmp=referencia_actual["temp_c"],
        presion=referencia_actual["presion_superficie_hpa"],
        rssi=None,
        ts_adquisicion=None,
    )
    datos.update(campos_referencia_para_estado())
    datos.update(agregados_actuales)
    # Sin telemetría local no hay RSSI en vivo: no heredar una calidad vieja.
    datos["calidad"] = None
    datos["fuente_sensores"] = "open-meteo (fallback)"
    datos["alertas"] = evaluar_alertas(
        temperatura=datos["t_dht"],
        viento=datos["vel_viento"],
        lluvia=datos["lluvia_mm_h"],
    )
    return datos


def construir_fallback_siga(datos_siga: dict) -> dict:
    """Arma el estado de reemplazo con la estación SIGA de Rafaela.

    El SIGA aporta temperatura, humedad y precipitación. No publica
    viento ni presión para esta estación, así que:
    - el viento se conserva del modelo Open-Meteo, siempre marcado con
      su procedencia (`fuente_viento = "open-meteo (modelo)"`);
    - la presión queda en None: no se inventa un valor instrumental.

    La lluvia se marca como SIGA porque proviene de su pluviómetro (o de
    la serie de registros cuando se puede calcular la última hora).
    """
    temp = datos_siga.get("temp_c")
    humedad = datos_siga.get("humedad")
    lluvia = datos_siga.get("lluvia_mm")

    datos = construir_datos(
        t_dht=temp,
        humedad=humedad,
        t_bmp=None,
        presion=None,
        rssi=None,
        ts_adquisicion=datos_siga.get("fecha_observacion"),
    )

    datos.update(
        {
            "vel_viento": referencia_actual["vel_viento"],
            "raf_viento": referencia_actual["raf_viento"],
            "viento_direccion": referencia_actual["viento_direccion"],
            "fuente_viento": referencia_actual["fuente"],
            "viento_velocidad": referencia_actual["vel_viento"],
            "viento_rafaga": referencia_actual["raf_viento"],
            "lluvia_mm_h": lluvia,
            "fuente_lluvia": (
                datos_siga.get("fuente") if lluvia is not None else None
            ),
            **campos_dia_para_estado(),
        }
    )
    datos.update(agregados_actuales)
    datos["calidad"] = None
    datos["fuente_sensores"] = "SIGA-INTA (fallback)"
    datos["alertas"] = evaluar_alertas(
        temperatura=datos["t_dht"],
        viento=datos["vel_viento"],
        lluvia=datos["lluvia_mm_h"],
    )
    return datos


# ============================================================
# WEBSOCKET MANAGER
# ============================================================

class ConnectionManager:

    def __init__(self):
        self.active_connections: list[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()

        self.active_connections.append(websocket)

        print(
            "[WEBSOCKET] Cliente conectado. "
            f"Total: {len(self.active_connections)}"
        )

    def disconnect(self, websocket: WebSocket):

        if websocket in self.active_connections:
            self.active_connections.remove(websocket)

            print(
                "[WEBSOCKET] Cliente desconectado. "
                f"Quedan: {len(self.active_connections)}"
            )

    async def broadcast(self, message: dict):

        for connection in list(self.active_connections):

            try:
                await connection.send_json(message)

            except Exception as error:

                print(
                    "[WEBSOCKET ERROR] "
                    f"{error}"
                )

                self.disconnect(connection)


manager = ConnectionManager()


# ============================================================
# MQTT
# ============================================================

def a_float_validado(valor, minimo, maximo):
    """
    Convierte a float un valor recibido por MQTT y valida su rango
    físico. Devuelve None si:
    - el valor es None (el ESP32 reportó lectura fallida),
    - no es convertible a número,
    - o está fuera del rango plausible (lectura corrupta).

    Un None se propaga hasta la base de datos como NULL: jamás se
    convierte en 0, porque un 0 sí es un dato (y uno falso).
    """

    if valor is None:
        return None

    try:
        v = float(valor)
    except (TypeError, ValueError):
        return None

    if v < minimo or v > maximo:
        return None

    return v


def on_message(client, userdata, msg):
    """
    Callback ejecutado por Paho MQTT cuando llega
    una nueva medición desde el ESP32.
    """

    global latest_data, ultimo_mqtt_ms, usando_fallback
    global estado_estacion, inicio_recuperacion_ms
    global ultimo_control_recuperacion_ms, ultimo_intento_fallback_ms
    global primera_telemetria_registrada

    try:

        # Un mensaje retenido es un estado VIEJO que el broker entrega al
        # suscribirse. Tomarlo como telemetría nueva reactivaba la estación
        # en falso y mostraba datos de horas antes como si fueran en vivo.
        if msg.retain:
            print(
                "[MQTT] Mensaje retenido ignorado (no es medición en vivo)"
            )
            return

        raw_payload = msg.payload.decode("utf-8")

        print(
            f"\n[MQTT RECIBIDO] {raw_payload}"
        )

        data = json.loads(raw_payload)

        # ----------------------------------------------------
        # Extracción flexible
        # ----------------------------------------------------

        t_dht = a_float_validado(
            data.get("t_dht", data.get("temp_dht")),
            -50.0, 60.0,
        )

        humedad = a_float_validado(
            data.get("humedad", data.get("hum")),
            0.0, 100.0,
        )

        t_bmp = a_float_validado(
            data.get("t_bmp", data.get("temp_bmp")),
            -50.0, 60.0,
        )

        presion = a_float_validado(
            data.get("presion", data.get("press")),
            300.0, 1100.0,
        )

        rssi_bruto = data.get("rssi")
        rssi = int(rssi_bruto) if rssi_bruto is not None else None

        # BH1750: rango físico del sensor en modo alta resolución.
        lux = a_float_validado(data.get("lux"), 0.0, 65535.0)

        # Sensor interno del ESP32 (temperatureRead()). El rango físico
        # del SoC es amplio; fuera de eso se considera lectura corrupta.
        t_chip = a_float_validado(data.get("t_chip"), -40.0, 125.0)

        # ----------------------------------------------------
        # Timestamp de adquisición (epoch UTC desde el ESP32).
        # Se acepta solo si es razonablemente reciente
        # (>= nov. 2023) para rechazar relojes desincronizados.
        # ----------------------------------------------------
        ts_epoch = data.get("ts_epoch")
        ts_adquisicion = None

        if isinstance(ts_epoch, (int, float)) and ts_epoch >= 1_700_000_000:
            ts_adquisicion = datetime.fromtimestamp(
                ts_epoch, tz=timezone.utc
            ).isoformat(timespec="seconds")

        # ----------------------------------------------------
        # Construcción de datos derivados
        # ----------------------------------------------------

        nuevos_datos = construir_datos(
            t_dht=t_dht,
            humedad=humedad,
            t_bmp=t_bmp,
            presion=presion,
            rssi=rssi,
            ts_adquisicion=ts_adquisicion,
            lux=lux,
            t_chip=t_chip,
        )

        # ----------------------------------------------------
        # Referencia regional (MODELO): viento y lluvia
        # ----------------------------------------------------
        # Se toma del último dato de Open-Meteo y se marca la fuente
        # para no confundirlo con una medición instrumental propia.
        nuevos_datos.update(campos_referencia_para_estado())

        # La telemetría real manda: si venía usando el fallback, se
        # restaura la procedencia local en cuanto llega un dato válido.
        nuevos_datos["fuente_sensores"] = "estacion"

        # Solo cuenta como respuesta de la estación si al menos un
        # sensor entregó un valor. Un payload con todo null no reinicia
        # el temporizador del fallback ni la ventana de recuperación.
        hay_medicion = any(
            v is not None
            for v in (t_dht, humedad, t_bmp, presion, lux, t_chip)
        )

        if hay_medicion:
            ahora_monot = time.monotonic()
            eventos = []

            with estado_estacion_lock:
                estado_previo = estado_estacion
                hueco_s = (
                    ahora_monot - ultimo_mqtt_ms
                    if ultimo_mqtt_ms is not None
                    else None
                )
                ultimo_mqtt_ms = ahora_monot

                primera = not primera_telemetria_registrada
                if primera:
                    primera_telemetria_registrada = True

                if estado_previo == "sin_estacion":
                    estado_estacion = "recuperacion"
                    inicio_recuperacion_ms = ahora_monot
                    ultimo_control_recuperacion_ms = ahora_monot
                    ultimo_intento_fallback_ms = None
                    fin_ventana = _hora_local_texto(
                        datetime.now(timezone.utc)
                        + timedelta(seconds=RECUPERACION_DURACION_S)
                    )
                    eventos.append(
                        (
                            "ESTACION",
                            "Conexión restablecida. Se inicia la ventana "
                            f"de estabilización de 2 h (controles cada 15 min) "
                            f"hasta {fin_ventana}.",
                        )
                    )

                elif (
                    estado_previo == "recuperacion"
                    and hueco_s is not None
                    and hueco_s > FALLBACK_SENSOR_S
                ):
                    # Llegó una medición, pero el enlace estuvo caído más
                    # de lo tolerable dentro de la ventana: se reinicia.
                    inicio_recuperacion_ms = ahora_monot
                    ultimo_control_recuperacion_ms = ahora_monot
                    eventos.append(
                        (
                            "ESTACION",
                            "Interrupción de "
                            f"{hueco_s:.0f} s durante la ventana de "
                            "estabilización; se reinicia el control de 2 h.",
                        )
                    )

                if usando_fallback:
                    usando_fallback = False
                    eventos.append(
                        (
                            "FALLBACK",
                            "Se deja de publicar el respaldo: vuelve la "
                            "telemetría local.",
                        )
                    )

            if primera:
                registrar_bitacora(
                    "ESTACION",
                    "Primera telemetría recibida de la estación física.",
                )
            for categoria, mensaje in eventos:
                registrar_bitacora(categoria, mensaje)

        # ----------------------------------------------------
        # Alertas (temperatura local + referencia del modelo)
        # ----------------------------------------------------
        mensajes_alerta = evaluar_alertas(
            temperatura=t_dht,
            viento=nuevos_datos["vel_viento"],
            lluvia=nuevos_datos["lluvia_mm_h"],
        )
        nuevos_datos["alertas"] = mensajes_alerta

        if mensajes_alerta:
            print("[ALERTA] " + " | ".join(mensajes_alerta))

            # No bloquear el hilo MQTT mientras suena la alarma.
            threading.Thread(
                target=activar_sonido,
                daemon=True,
                name="Alerta-Sonido",
            ).start()

        # ----------------------------------------------------
        # Actualizar estado global
        # ----------------------------------------------------

        # Se muta el mismo dict (en lugar de reasignarlo) para que la
        # tarea de referencia pueda actualizar viento/lluvia sin perder
        # el objeto que ya están usando los clientes WebSocket.
        latest_data.clear()
        latest_data.update(nuevos_datos)
        # Los agregados no se recalculan en cada MQTT: se conservan
        # hasta que los actualice tarea_agregados().
        latest_data.update(agregados_actuales)
        # "calidad" depende del RSSI recién recibido.
        latest_data.update(campos_dia_para_estado())

        print(
            "[DATOS PROCESADOS]"
            f" Temp={t_dht} °C"
            f" Hum={humedad} %"
            f" Presión={presion} hPa"
            f" Lux={lux}"
            f" Chip={t_chip} °C"
        )

        # ----------------------------------------------------
        # Enviar a la cola asíncrona
        # ----------------------------------------------------

        if main_loop is not None and main_loop.is_running():

            main_loop.call_soon_threadsafe(
                mqtt_queue.put_nowait,
                nuevos_datos
            )

    except json.JSONDecodeError:
        print(
            "[MQTT ERROR] El payload no contiene "
            "un JSON válido."
        )

    except (TypeError, ValueError) as error:
        print(
            "[MQTT ERROR] Datos numéricos inválidos: "
            f"{error}"
        )

    except Exception as error:
        print(
            f"[MQTT ERROR PARSE] {error}"
        )


def start_mqtt_loop():
    """
    Ejecuta el cliente MQTT en un hilo independiente.
    """

    client = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2
    )

    client.on_message = on_message

    if MQTT_USER and MQTT_PASS:
        client.username_pw_set(MQTT_USER, MQTT_PASS)

    def on_connect(client, userdata, flags, reason_code, properties=None):
        global mqtt_conectado

        # La suscripción va en el callback de conexión: así se
        # (re)inscribe automáticamente en cada reconexión, en lugar
        # de suscribirse una sola vez antes de estar conectado.
        if reason_code == 0:
            mqtt_conectado = True
            print(f"[MQTT] Suscripto al tópico: '{MQTT_TOPIC}'")
            registrar_bitacora(
                "MQTT",
                f"Conectado al broker {MQTT_HOST}:{MQTT_PORT} y suscripto "
                f"a '{MQTT_TOPIC}'.",
            )
            client.subscribe(MQTT_TOPIC)
        elif reason_code in (4, 5) or str(reason_code) in ("Not authorized", "Bad user name or password"):
            mqtt_conectado = False
            print(f"[MQTT] AUTENTICACIÓN RECHAZADA ({reason_code}): revisar MQTT_USER/MQTT_PASS")
            registrar_bitacora(
                "MQTT",
                f"Autenticación rechazada por el broker ({reason_code}); "
                "revisar MQTT_USER/MQTT_PASS.",
            )
        else:
            mqtt_conectado = False
            print(f"[MQTT] Error de conexión: {reason_code}")
            registrar_bitacora(
                "MQTT",
                f"Error de conexión con el broker ({reason_code}).",
            )

    def on_disconnect(client, userdata, disconnect_flags, reason_code, properties=None):
        global mqtt_conectado

        mqtt_conectado = False
        print(f"[MQTT] Desconectado del broker ({reason_code})")
        registrar_bitacora(
            "MQTT",
            f"Desconectado del broker ({reason_code}); se reintentará "
            f"cada {INTERVALO_RECONEXION_MQTT} s.",
        )

    client.on_connect = on_connect
    client.on_disconnect = on_disconnect

    if MQTT_TLS:
        # ca_certs=None usa el store de CA del sistema (correcto para
        # brokers públicos). Para CA propia, cargar MQTT_CA_CERTS.
        client.tls_set(ca_certs=MQTT_CA_CERTS)
        if MQTT_TLS_INSECURE:
            client.tls_insecure_set(True)
            print("[MQTT] AVISO: verificación TLS desactivada (solo pruebas)")

    while True:

        try:

            print(
                "[MQTT] Conectando al broker "
                f"{MQTT_HOST}:{MQTT_PORT}"
                f"{' (TLS)' if MQTT_TLS else ''}..."
            )

            client.connect(
                MQTT_HOST,
                MQTT_PORT,
                keepalive=60
            )

            error_anunciado = False
            client.loop_forever()

        except Exception as error:

            print(
                "[MQTT ERROR] No se pudo conectar: "
                f"{error}"
            )

            print(
                f"[MQTT] Reintentando en "
                f"{INTERVALO_RECONEXION_MQTT}s..."
            )

            # Evitar una línea cada 5 s mientras el broker está caído:
            # se registra el primer error y se avisa cuando reconecte.
            if not locals().get("error_anunciado"):
                registrar_bitacora(
                    "MQTT",
                    f"No se pudo conectar al broker {MQTT_HOST}:{MQTT_PORT}: "
                    f"{error}. Se reintenta cada {INTERVALO_RECONEXION_MQTT} s.",
                )
                error_anunciado = True

            time.sleep(
                INTERVALO_RECONEXION_MQTT
            )


# ============================================================
# PROCESAMIENTO DE LA COLA MQTT
# ============================================================

def _minuto_utc(ahora=None):
    """Inicio del minuto natural UTC, con el formato de `fecha_hora`."""
    referencia = ahora or datetime.now(timezone.utc)
    return referencia.replace(second=0, microsecond=0).isoformat(timespec="seconds")


def _promedio(valores):
    """Media de los valores numéricos recibidos; None si no hay ninguno."""
    numeros = [
        float(v) for v in valores
        if isinstance(v, (int, float))
        and not isinstance(v, bool)
        and math.isfinite(float(v))
    ]
    return round(sum(numeros) / len(numeros), 2) if numeros else None


def acumular_medicion(data):
    """Guarda la lectura cruda en la ventana de su minuto y su fuente."""
    if not data:
        return
    fuente = data.get("fuente_sensores") or "estacion"
    clave = (_minuto_utc(), fuente)
    acumuladores_minuto.setdefault(clave, []).append(data)


def cerrar_minutos(ahora=None):
    """Devuelve (y quita) las ventanas cuyo minuto ya terminó."""
    minuto_actual = _minuto_utc(ahora)
    cerrados = []
    for clave in list(acumuladores_minuto):
        if clave[0] < minuto_actual:
            muestras = acumuladores_minuto.pop(clave)
            cerrados.append((clave[0], clave[1], muestras))
    return cerrados


def construir_fila_promediada(minuto, fuente, muestras):
    """Convierte N lecturas crudas en UNA fila promediada del minuto."""
    ultima = muestras[-1]
    rssi = _promedio([m.get("rssi") for m in muestras])

    # Las derivadas se recalculan desde los promedios, no se promedian:
    # así punto de rocío, sensación térmica, etc. siguen siendo
    # consistentes con la fila guardada.
    datos = construir_datos(
        t_dht=_promedio([m.get("t_dht") for m in muestras]),
        humedad=_promedio([m.get("humedad") for m in muestras]),
        t_bmp=_promedio([m.get("t_bmp") for m in muestras]),
        presion=_promedio([m.get("presion") for m in muestras]),
        rssi=int(round(rssi)) if rssi is not None else None,
        ts_adquisicion=minuto,
        lux=_promedio([m.get("lux") for m in muestras]),
        t_chip=_promedio([m.get("t_chip") for m in muestras]),
    )

    # Viento y lluvia son salida del MODELO: se toma el último estado
    # del minuto, nunca un promedio que sugiera una medición local.
    datos.update({
        "viento_velocidad": ultima.get("viento_velocidad", ultima.get("vel_viento")),
        "viento_rafaga": ultima.get("viento_rafaga", ultima.get("raf_viento")),
        "viento_direccion": ultima.get("viento_direccion"),
        "fuente_viento": ultima.get("fuente_viento"),
        "lluvia_mm_h": ultima.get("lluvia_mm_h"),
        "fuente_lluvia": ultima.get("fuente_lluvia"),
        "fuente_sensores": fuente,
    })
    return datos


async def process_mqtt_queue():

    while True:

        data = await mqtt_queue.get()

        try:
            # ------------------------------------------------
            # Difusión en tiempo real vía WebSocket
            # ------------------------------------------------
            # Cada lectura se publica; se envía una COPIA de
            # latest_data para no mutar el dict mientras se
            # serializa y para conservar los agregados de la DB.
            try:
                await manager.broadcast(dict(latest_data))
            except Exception as error:
                print("[WEBSOCKET ERROR]", error)

            # ------------------------------------------------
            # Acumulación para SQLite (no inserción inmediata)
            # ------------------------------------------------
            await asyncio.to_thread(acumular_medicion, data)

        finally:
            mqtt_queue.task_done()


async def tarea_cierre_minutos():
    """Cierra cada minuto natural y persiste su fila promediada."""
    await asyncio.sleep(2)

    while True:
        try:
            cerrados = await asyncio.to_thread(cerrar_minutos)
            for minuto, fuente, muestras in cerrados:
                try:
                    fila = await asyncio.to_thread(
                        construir_fila_promediada, minuto, fuente, muestras
                    )
                    await asyncio.to_thread(insertar_medicion, fila, minuto)
                    print(
                        f"[DB] Minuto {minuto} ({fuente}): "
                        f"{len(muestras)} muestras -> 1 fila promediada"
                    )
                except Exception as error:
                    # No perder la ventana si SQLite falla: se reencola y se
                    # reintenta en el próximo ciclo de cierre.
                    await asyncio.to_thread(
                        lambda: acumuladores_minuto.setdefault(
                            (minuto, fuente), []
                        ).extend(muestras)
                    )
                    print(
                        f"[DATABASE ERROR CIERRE MINUTO {minuto}] {error}; "
                        "se reintentará"
                    )
        except Exception as error:
            print("[DATABASE ERROR CIERRE MINUTO]", error)

        await asyncio.sleep(INTERVALO_CIERRE_MINUTO_S)


# ============================================================
# NOTA SOBRE EL ALMACENAMIENTO
# ============================================================
# Antes existía una tarea que guardaba latest_data cada 5 minutos,
# lo que descartaba casi todas las mediciones recibidas. Después se
# guardó cada lectura cruda (~3 s ≈ 28.800 filas/día). Ahora las
# lecturas se acumulan en memoria y, al cerrar el minuto natural,
# se escribe UNA fila promediada por minuto y por fuente (~1.440
# filas/día). Las alertas y el WebSocket siguen usando la lectura
# instantánea: el promedio solo gobierna lo que se guarda y lo que
# muestran las tarjetas prom_temp / prom_hum.


# ============================================================
# REFERENCIA REGIONAL (OPEN-METEO)
# ============================================================

async def tarea_referencia():
    """
    Consulta periódicamente Open-Meteo y almacena la referencia
    regional en su tabla propia.

    - Es una TAREA, no parte de la ingesta: los valores de
      Open-Meteo son SALIDA DE MODELO NUMÉRICO, no mediciones del
      microclima. Conviven con la estación, no la reemplazan.
    - El viento y la lluvia del modelo se exponen en el WebSocket y
      alimentan los umbrales de alerta, siempre con `fuente` explícita.
    - Si falla la consulta (sin internet, API caída), no es fatal:
      se reintenta en el próximo ciclo.
    - insertar_referencia deduplica por fecha_observacion.
    """
    global latest_data

    await asyncio.sleep(5)   # no competir con el arranque

    while True:

        try:

            datos = obtener_openmeteo(
                LATITUD_ESTACION,
                LONGITUD_ESTACION,
            )

            if datos:
                insertado = insertar_referencia(datos)
                actualizar_referencia(datos)

                # Con respaldo SIGA, la lluvia es del pluviómetro de esa
                # estación: no se reemplaza por la del modelo. El viento
                # sí se conserva del modelo porque el SIGA no lo publica.
                with estado_estacion_lock:
                    fuente_actual = latest_data.get("fuente_sensores")
                incluir_lluvia = (
                    fuente_actual != "SIGA-INTA (fallback)"
                )
                latest_data.update(
                    campos_referencia_para_estado(
                        incluir_lluvia=incluir_lluvia
                    )
                )
                latest_data.update(agregados_actuales)

                mensajes = evaluar_alertas(
                    temperatura=latest_data.get("t_dht"),
                    viento=referencia_actual["vel_viento"],
                    lluvia=latest_data.get("lluvia_mm_h"),
                )
                latest_data["alertas"] = mensajes

                if mensajes:
                    print("[ALERTA] " + " | ".join(mensajes))
                    threading.Thread(
                        target=activar_sonido,
                        daemon=True,
                        name="Alerta-Sonido",
                    ).start()

                # La referencia cambia sin que llegue una medición MQTT:
                # hay que empujar el nuevo estado a los clientes.
                try:
                    await manager.broadcast(latest_data)
                except Exception as error:
                    print("[WEBSOCKET ERROR]", error)

                if insertado:
                    print(
                        f"[REFERENCIA] Nueva observación del modelo "
                        f"({datos.get('fecha_observacion', 's/hora')})"
                    )
            else:
                print("[REFERENCIA] Sin datos en la respuesta")

        except Exception as error:
            print(f"[REFERENCIA ERROR] {error}")

        await asyncio.sleep(INTERVALO_REFERENCIA_S)


def _estacion_en_vivo() -> bool:
    """Indica si hay telemetría local dentro del umbral de silencio."""
    with estado_estacion_lock:
        ultima = ultimo_mqtt_ms
    return (
        ultima is not None
        and time.monotonic() - ultima <= FALLBACK_SENSOR_S
    )


def _publicar_respaldo(datos: dict, etiqueta: str) -> None:
    """Inyecta un estado de respaldo en el pipeline habitual.

    Se actualiza `latest_data` (WebSocket), se encola para persistencia
    y se dispara la alarma si corresponde. La procedencia ya viene en
    `datos["fuente_sensores"]`; nunca se marca como "estacion".

    Si la estación volvió mientras se consultaba la red, no se publica:
    la telemetría local ya es más reciente y no debe pisarse.
    """
    global latest_data, usando_fallback

    if _estacion_en_vivo():
        registrar_bitacora(
            "RESPALDO",
            f"La estación volvió durante la consulta; no se publica "
            f"{etiqueta}.",
        )
        return

    usando_fallback = True
    latest_data.clear()
    latest_data.update(datos)

    if datos.get("alertas"):
        print("[ALERTA] " + " | ".join(datos["alertas"]))
        threading.Thread(
            target=activar_sonido,
            daemon=True,
            name="Alerta-Sonido",
        ).start()

    # Entra al pipeline habitual: se persiste y se difunde por WS.
    mqtt_queue.put_nowait(datos)

    registrar_bitacora(
        "PUBLICADO",
        f"Respaldo {etiqueta} publicado en el dashboard y la base de datos.",
    )


async def consultar_respaldo() -> None:
    """Consulta la jerarquía SIGA → Open-Meteo mientras no hay estación.

    Cada intento queda registrado en la bitácora, con la fuente usada,
    los valores obtenidos y el motivo cuando una fuente falla.
    """
    registrar_bitacora(
        "RESPALDO",
        "Consultando SIGA-INTA, estación Rafaela - EEA Rafaela (A872862)...",
    )

    try:
        resultado = await asyncio.to_thread(consultar_siga)
    except Exception as error:
        resultado = {
            "ok": False,
            "motivo": f"error inesperado: {error}",
            "datos": None,
            "detalle": "error",
        }

    if resultado.get("ok") and resultado.get("datos"):
        datos_siga = resultado["datos"]
        registrar_bitacora(
            "SIGA",
            f"OK · {_resumen_siga(datos_siga)} "
            f"({resultado.get('detalle', 'consulta')})",
        )
        _publicar_respaldo(
            construir_fallback_siga(datos_siga),
            "SIGA-INTA (EEA Rafaela)",
        )
        return

    registrar_bitacora(
        "SIGA",
        f"Sin datos utilizables: {resultado.get('motivo', 'sin detalle')}. "
        "Se pasa a Open-Meteo.",
    )

    ahora = time.monotonic()
    referencia_vieja = (
        ultima_referencia_ms is None
        or ahora - ultima_referencia_ms > FALLBACK_REFERENCIA_MAX_EDAD_S
    )

    if referencia_vieja:
        registrar_bitacora(
            "OPEN-METEO",
            "Consultando el modelo Open-Meteo para las coordenadas de la "
            f"estación ({LATITUD_ESTACION}, {LONGITUD_ESTACION})...",
        )
        try:
            datos_modelo = await asyncio.to_thread(
                obtener_openmeteo,
                LATITUD_ESTACION,
                LONGITUD_ESTACION,
            )
        except Exception as error:
            datos_modelo = None
            registrar_bitacora(
                "OPEN-METEO",
                f"Error de consulta: {error}",
            )

        if datos_modelo:
            actualizar_referencia(datos_modelo)
            registrar_bitacora(
                "OPEN-METEO",
                f"OK · {_resumen_openmeteo(datos_modelo)}",
            )
            try:
                await asyncio.to_thread(
                    insertar_referencia, datos_modelo
                )
            except Exception as error:
                registrar_bitacora(
                    "OPEN-METEO",
                    f"No se pudo guardar la referencia: {error}",
                )
        else:
            registrar_bitacora(
                "OPEN-METEO",
                "La consulta no devolvió datos utilizables.",
            )
    else:
        registrar_bitacora(
            "OPEN-METEO",
            "Se reutiliza la referencia reciente del modelo (menos de "
            f"{FALLBACK_REFERENCIA_MAX_EDAD_S / 60:.0f} min).",
        )

    datos_fallback = construir_fallback()
    if datos_fallback is None:
        registrar_bitacora(
            "RESPALDO",
            "No se pudo publicar: sin datos válidos del SIGA ni de "
            "Open-Meteo. Se reintentará en la próxima consulta horaria.",
        )
        return

    _publicar_respaldo(datos_fallback, "Open-Meteo")


async def tarea_fallback_sensores():
    """Respaldo jerárquico y control de estabilidad de la estación.

    Orden obligatorio:

    1. Estación física (telemetría MQTT en vivo).
    2. SIGA-INTA, estación automática Rafaela (A872862).
    3. Open-Meteo (modelo numérico).

    Mientras no hay estación, se consulta el respaldo cada 1 hora. Al
    volver la conexión se abre una ventana de 2 horas con controles cada
    15 minutos; si la estación no se interrumpe en ese lapso, se vuelve
    al tiempo real. Todo se registra en la bitácora `.txt`.
    """
    global estado_estacion, inicio_recuperacion_ms
    global ultimo_control_recuperacion_ms, ultimo_intento_fallback_ms

    # Dar tiempo a que llegue la primera medición real antes de activar.
    await asyncio.sleep(FALLBACK_SENSOR_S + 5)

    while True:
        ahora = time.monotonic()

        with estado_estacion_lock:
            ultima_medicion = ultimo_mqtt_ms

        sin_datos = (
            ultima_medicion is None
            or ahora - ultima_medicion > FALLBACK_SENSOR_S
        )

        if sin_datos:
            eventos = []

            with estado_estacion_lock:
                # Revalidar dentro del lock: una medición pudo llegar
                # entre la lectura anterior y este bloque.
                ultima_medicion = ultimo_mqtt_ms
                ahora = time.monotonic()
                if (
                    ultima_medicion is not None
                    and ahora - ultima_medicion <= FALLBACK_SENSOR_S
                ):
                    sin_datos = False
                else:
                    sin_datos = True

                    if estado_estacion == "recuperacion":
                        estado_estacion = "sin_estacion"
                        inicio_recuperacion_ms = None
                        ultimo_control_recuperacion_ms = None
                        ultimo_intento_fallback_ms = None
                        eventos.append(
                            (
                                "ESTACION",
                                "Se interrumpió la conexión durante la "
                                "ventana de estabilización. Se cancela la "
                                "vuelta a tiempo real y se retoma el "
                                "respaldo cada 1 hora.",
                            )
                        )
                    elif estado_estacion in ("en_linea", "sin_estacion"):
                        primera_caida = estado_estacion == "en_linea"
                        estado_estacion = "sin_estacion"
                        if primera_caida:
                            ultimo_intento_fallback_ms = None

                        if ultima_medicion is None:
                            motivo = (
                                "No se detecta telemetría de la estación "
                                "física al iniciar"
                            )
                        else:
                            motivo = (
                                "Sin telemetría válida hace "
                                f"{ahora - ultima_medicion:.0f} s"
                            )

                        if primera_caida:
                            eventos.append(
                                (
                                    "ESTACION",
                                    f"{motivo}. Se activa el respaldo "
                                    "SIGA-INTA → Open-Meteo cada 1 hora.",
                                )
                            )

            for categoria, mensaje in eventos:
                registrar_bitacora(categoria, mensaje)

            if sin_datos:
                with estado_estacion_lock:
                    ya_toca = (
                        ultimo_intento_fallback_ms is None
                        or ahora - ultimo_intento_fallback_ms
                        >= FALLO_CONSULTA_S
                    )
                    if ya_toca:
                        ultimo_intento_fallback_ms = ahora

                if ya_toca:
                    await consultar_respaldo()
                    with estado_estacion_lock:
                        restante_s = max(
                            0,
                            FALLO_CONSULTA_S
                            - (time.monotonic() - ultimo_intento_fallback_ms),
                        )
                    registrar_bitacora(
                        "RESPALDO",
                        "Próxima consulta de respaldo en 1 hora "
                        f"(aprox. {_horario_local_texto(restante_s)}).",
                    )

            await asyncio.sleep(FALLBACK_CHEQUEO_S)
            continue

        # Hay telemetría reciente: controlar la ventana de recuperación.
        eventos = []
        with estado_estacion_lock:
            if estado_estacion == "sin_estacion":
                # Defensivo: normalmente on_message ya hizo la transición.
                estado_estacion = "recuperacion"
                inicio_recuperacion_ms = ahora
                ultimo_control_recuperacion_ms = ahora
                eventos.append(
                    (
                        "ESTACION",
                        "Conexión restablecida. Se inicia la ventana de "
                        "estabilización de 2 h (controles cada 15 min).",
                    )
                )

            if estado_estacion == "recuperacion":
                if inicio_recuperacion_ms is None:
                    inicio_recuperacion_ms = ahora
                if ultimo_control_recuperacion_ms is None:
                    ultimo_control_recuperacion_ms = ahora

                transcurrido = ahora - inicio_recuperacion_ms

                if transcurrido >= RECUPERACION_DURACION_S:
                    estado_estacion = "en_linea"
                    inicio_recuperacion_ms = None
                    ultimo_control_recuperacion_ms = None
                    eventos.append(
                        (
                            "ESTACION",
                            "Ventana de estabilización completada sin "
                            "interrupciones (2 h). Se vuelve al tiempo real.",
                        )
                    )
                elif (
                    ahora - ultimo_control_recuperacion_ms
                    >= RECUPERACION_CHEQUEO_S
                ):
                    ultimo_control_recuperacion_ms = ahora
                    minutos = int(transcurrido // 60)
                    restantes = max(
                        0,
                        int(
                            (RECUPERACION_DURACION_S - transcurrido) // 60
                        ),
                    )
                    eventos.append(
                        (
                            "ESTACION",
                            f"Control de estabilidad OK a los {minutos} min; "
                            f"restan {restantes} min para volver al tiempo real.",
                        )
                    )

        for categoria, mensaje in eventos:
            registrar_bitacora(categoria, mensaje)

        await asyncio.sleep(FALLBACK_CHEQUEO_S)


async def tarea_agregados():
    """Recalcula los agregados diarios y los empuja al dashboard.

    Se ejecuta en un hilo aparte porque consulta SQLite; así no frena
    el event loop ni el procesamiento de la cola MQTT.
    """
    global agregados_actuales, latest_data

    await asyncio.sleep(5)   # no competir con el arranque

    while True:
        try:
            nuevos = await asyncio.to_thread(consultar_datos)

            agregados_actuales.clear()
            agregados_actuales.update(nuevos)
            latest_data.update(agregados_actuales)
            # Hora solar, fase lunar y uptime cambian aunque no llegue MQTT.
            latest_data.update(campos_dia_para_estado())

            # El cambio no viene de MQTT: hay que notificar a los clientes.
            try:
                await manager.broadcast(dict(latest_data))
            except Exception as error:
                print("[WEBSOCKET ERROR]", error)

        except Exception as error:
            print(f"[AGREGADOS ERROR] {error}")

        await asyncio.sleep(INTERVALO_AGREGADOS_S)


# ============================================================
# RESPALDO AUTOMÁTICO DE SQLITE
# ============================================================

async def tarea_respaldo():
    """Copia la base cada INTERVALO_RESPALDO_S sin frenar el event loop.

    `respaldar_base_datos` usa la API de backup de SQLite y verifica la
    copia; se ejecuta en un hilo aparte vía `asyncio.to_thread`.
    """
    global ultimo_respaldo

    await asyncio.sleep(RESPALDO_INICIAL_S)

    while True:
        try:
            resultado = await asyncio.to_thread(
                respaldar_base_datos, RESPALDOS_A_RETENER
            )

            ultimo_respaldo.update({
                **resultado,
                "ok": True,
                "error": None,
            })

            print(
                "[RESPALDO] "
                f"{resultado['archivo']} "
                f"({resultado['bytes'] / 1024:.0f} KB, "
                f"{resultado['filas']} filas, "
                f"integridad={resultado['verificacion']})"
            )

            if resultado["eliminados"]:
                print(
                    "[RESPALDO] Copias antiguas eliminadas: "
                    + ", ".join(resultado["eliminados"])
                )

        except Exception as error:
            ultimo_respaldo.update({
                "cuando": datetime.now(timezone.utc).isoformat(
                    timespec="seconds"
                ),
                "ok": False,
                "error": str(error),
            })
            print(f"[RESPALDO ERROR] {error}")

        await asyncio.sleep(INTERVALO_RESPALDO_S)


# ============================================================
# LIFESPAN DE FASTAPI
# ============================================================

@asynccontextmanager
async def lifespan(app: FastAPI):

    global main_loop

    # Obtener event loop actual
    main_loop = asyncio.get_running_loop()

    print(
        "[SYSTEM] Inicializando base de datos..."
    )

    init_db()

    # --------------------------------------------------------
    # MQTT
    # --------------------------------------------------------

    mqtt_thread = threading.Thread(
        target=start_mqtt_loop,
        daemon=True,
        name="MQTT-Thread",
    )

    mqtt_thread.start()

    # --------------------------------------------------------
    # Tareas asíncronas
    # --------------------------------------------------------

    asyncio.create_task(
        process_mqtt_queue()
    )

    asyncio.create_task(
        tarea_cierre_minutos()
    )

    asyncio.create_task(
        tarea_referencia()
    )

    asyncio.create_task(
        tarea_fallback_sensores()
    )

    asyncio.create_task(
        tarea_agregados()
    )

    asyncio.create_task(
        tarea_respaldo()
    )

    print(
        "[SYSTEM] FastAPI iniciado correctamente."
    )

    registrar_bitacora(
        "SISTEMA",
        "Backend iniciado. Jerarquía de fuentes: estación física → "
        "SIGA-INTA Rafaela (A872862) → Open-Meteo. Sin estación: consulta "
        "cada 1 hora. Recuperación: controles cada 15 min durante 2 h.",
    )

    yield

    print(
        "[SYSTEM] Cerrando aplicación..."
    )

    registrar_bitacora("SISTEMA", "Backend detenido.")


# ============================================================
# FASTAPI
# ============================================================

app = FastAPI(
    title="Estación Meteorológica IoT",
    description=(
        "Sistema de adquisición, procesamiento y "
        "visualización de datos meteorológicos."
    ),
    version="1.0.0",
    lifespan=lifespan,
)
app.mount(
    "/static",
    StaticFiles(directory="../frontend"),
    name="static"
)
# El dashboard usa rutas /frontend/...; se monta el mismo directorio
# dos veces para mantener compatibilidad con /static/... histórico.
app.mount(
    "/frontend",
    StaticFiles(directory="../frontend"),
    name="frontend"
)


# ============================================================
# CORS
# ============================================================

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGENES,
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


# ============================================================
# RUTAS HTTP
# ============================================================

@app.get("/health")
async def health():
    """Chequeo liviano para el monitor del servicio (NSSM)."""
    with estado_estacion_lock:
        estado_actual = estado_estacion
        inicio = inicio_recuperacion_ms

    recuperacion_restante_s = None
    if estado_actual == "recuperacion" and inicio is not None:
        recuperacion_restante_s = max(
            0,
            int(RECUPERACION_DURACION_S - (time.monotonic() - inicio)),
        )

    return {
        "estado": "ok",
        "mqtt": "conectado" if mqtt_conectado else "desconectado",
        "broker": f"{MQTT_HOST}:{MQTT_PORT}",
        "mqtt_tls": MQTT_TLS,
        "ultima_medicion": latest_data.get("timestamp"),
        "alertas_activas": len(latest_data.get("alertas") or []),
        "fuente_sensores": latest_data.get("fuente_sensores"),
        "usando_fallback": usando_fallback,
        "estado_estacion": estado_actual,
        "recuperacion_restante_s": recuperacion_restante_s,
        "respaldo": {**ultimo_respaldo},
    }


# ============================================================
# AUTENTICACIÓN
# ============================================================

class LoginEntrada(BaseModel):
    usuario: str = Field(..., min_length=1, max_length=64)
    password: str = Field(..., min_length=1, max_length=256)


@app.get("/api/v1/auth/sesion")
async def auth_sesion(request: Request):
    """Estado público de la sesión actual (no expone datos sensibles)."""
    sesion = sesion_publica_desde_request(request)
    if sesion is None:
        return {
            "autenticado": False,
            "configurada": auth_configurada(),
        }
    return {
        "autenticado": True,
        "configurada": True,
        **sesion,
    }


@app.post("/api/v1/auth/login")
async def auth_login(
    payload: LoginEntrada,
    request: Request,
    response: Response,
):
    """Valida credenciales y crea la cookie de sesión HttpOnly."""
    ip = ip_cliente(request)
    usuario = payload.usuario.strip()
    restante = bloqueo_restante(ip, usuario)

    if restante > 0:
        registrar_auditoria(
            "login_bloqueado",
            usuario=usuario,
            ip=ip,
            detalle=f"reintentar en {restante} s",
            exito=False,
        )
        raise HTTPException(
            status_code=429,
            detail=(
                "Demasiados intentos fallidos. "
                f"Reintentá en {restante} segundos."
            ),
            headers={"Retry-After": str(restante)},
        )

    if not auth_configurada():
        raise HTTPException(
            status_code=503,
            detail=(
                "El acceso de administrador no está configurado. "
                "Cargá ADMIN_USUARIO y ADMIN_PASSWORD_HASH en "
                "backend/credentials.py."
            ),
        )

    if not credenciales_validas(usuario, payload.password):
        registrar_fallo(ip, usuario)
        registrar_auditoria(
            "login_fallido",
            usuario=usuario,
            ip=ip,
            exito=False,
        )
        raise HTTPException(
            status_code=401,
            detail="Usuario o contraseña incorrectos.",
        )

    limpiar_fallos(ip, usuario)
    token, sesion = crear_sesion(
        usuario=usuario,
        rol=ADMIN_ROL,
        ip=ip,
        agente=request.headers.get("user-agent"),
    )
    aplicar_cookie(response, token)
    registrar_auditoria("login_ok", usuario=usuario, ip=ip)

    return {
        "autenticado": True,
        "configurada": True,
        **sesion,
    }


@app.post("/api/v1/auth/logout")
async def auth_logout(request: Request, response: Response):
    """Cierra la sesión actual y borra la cookie."""
    ip = ip_cliente(request)
    token = request.cookies.get(COOKIE_NOMBRE)
    sesion = cerrar_sesion(token)
    borrar_cookie(response)

    if sesion:
        registrar_auditoria(
            "logout",
            usuario=sesion.get("usuario"),
            ip=ip,
        )

    return {"autenticado": False}


# ============================================================
# ADMINISTRACIÓN (requiere sesión admin)
# ============================================================

@app.get("/api/v1/admin/sistema")
async def admin_sistema(sesion: dict = Depends(requiere_admin)):
    """Snapshot de CPU, memoria, disco, red y estado de la base."""
    return await asyncio.to_thread(obtener_metricas_sistema)


@app.get("/api/v1/admin/respaldos")
async def admin_respaldos(sesion: dict = Depends(requiere_admin)):
    """Lista las copias de seguridad disponibles."""
    return {
        "respaldos": await asyncio.to_thread(listar_respaldos),
        "retencion": RESPALDOS_A_RETENER,
    }


@app.post("/api/v1/admin/respaldos")
async def admin_respaldo_manual(
    request: Request,
    sesion: dict = Depends(requiere_admin),
):
    """Fuerza una copia consistente de SQLite y verifica su integridad."""
    ip = ip_cliente(request)
    try:
        resultado = await asyncio.to_thread(
            respaldar_base_datos, RESPALDOS_A_RETENER
        )
        invalidar_cache_sistema()
        registrar_auditoria(
            "respaldo_manual",
            usuario=sesion.get("usuario"),
            ip=ip,
            detalle=resultado.get("archivo"),
        )
        return {**resultado, "ok": True, "error": None}
    except Exception as error:
        registrar_auditoria(
            "respaldo_manual",
            usuario=sesion.get("usuario"),
            ip=ip,
            detalle=str(error),
            exito=False,
        )
        raise HTTPException(status_code=500, detail=str(error))


@app.get("/api/v1/admin/auditoria")
async def admin_auditoria(
    limite: int = 100,
    sesion: dict = Depends(requiere_admin),
):
    """Eventos recientes de inicio de sesión y administración."""
    limite = max(1, min(limite, 300))
    return {"eventos": await asyncio.to_thread(listar_auditoria, limite)}


@app.get("/api/v1/admin/descargar/{tipo}")
async def admin_descargar(
    tipo: str,
    request: Request,
    archivo: str = "",
    sesion: dict = Depends(requiere_admin),
):
    """Descarga un respaldo SQLite o un log, validando nombre y ruta.

    Solo se permite un conjunto cerrado de nombres; nunca se usa una ruta
    arbitraria del usuario (evita path traversal). Cada descarga queda
    registrada en la auditoría.
    """
    ip = ip_cliente(request)
    if tipo == "respaldo":
        if not re.fullmatch(r"estacion_meteo_\d{8}_\d{6}_\d{6}Z\.db", archivo):
            raise HTTPException(status_code=400, detail="Nombre de respaldo inválido.")
        ruta = (BACKUP_DIR / archivo).resolve()
        if ruta.parent != BACKUP_DIR.resolve() or not ruta.is_file():
            raise HTTPException(status_code=404, detail="Respaldo no encontrado.")
        media_type = "application/vnd.sqlite3"
        evento = "descarga_respaldo"
    elif tipo == "log":
        rutas_log = {
            "bitacora_estacion.txt": BITACORA_RUTA,
            "auditoria.log": RUTA_AUDITORIA,
            "backend.log": BITACORA_RUTA.parent / "backend.log",
        }
        if archivo not in rutas_log:
            raise HTTPException(status_code=400, detail="Nombre de log inválido.")
        ruta = rutas_log[archivo].resolve()
        if not ruta.is_file():
            raise HTTPException(status_code=404, detail="Log no encontrado.")
        media_type = "text/plain; charset=utf-8"
        evento = "descarga_log"
    else:
        raise HTTPException(status_code=404, detail="Tipo de descarga desconocido.")

    registrar_auditoria(
        evento,
        usuario=sesion.get("usuario"),
        ip=ip,
        detalle=archivo,
    )
    return FileResponse(
        path=ruta,
        media_type=media_type,
        filename=archivo,
    )


@app.get("/")
async def inicio():
    """
    Devuelve el dashboard principal.
    """

    return FileResponse("../frontend/index.html")


@app.get("/api/v1/historial")
async def get_historial(limite: int = 100):
    """
    Devuelve las últimas mediciones almacenadas.
    """

    # Evita valores absurdos o negativos.
    limite = max(1, min(limite, 1000))

    return obtener_historial(limite)


@app.get("/api/v1/actual")
async def get_datos_actuales():
    """
    Devuelve la última medición recibida.
    """

    return latest_data


@app.get("/api/v1/referencia")
async def get_referencia():
    """
    Devuelve la última referencia regional almacenada
    (Open-Meteo: salida de modelo, no medición local).
    """

    datos = obtener_ultima_referencia()

    if datos is None:
        return {"estado": "SIN_DATOS"}

    return datos


# ============================================================
# WEBSOCKET
# ============================================================

@app.websocket("/ws/clima")
async def websocket_endpoint(
    websocket: WebSocket
):

    await manager.connect(websocket)

    try:

        # Enviar inmediatamente el estado completo (copia, para no
        # serializar un dict que otro hilo puede estar mutando).
        await websocket.send_json(
            dict(latest_data)
        )

        while True:

            # Mantener abierta la conexión.
            await websocket.receive_text()

    except WebSocketDisconnect:

        manager.disconnect(websocket)

    except Exception as error:

        print(
            f"[WEBSOCKET ERROR] {error}"
        )

        manager.disconnect(websocket)


# ============================================================
# WEBSOCKET DE RECURSOS DEL SISTEMA (SOLO ADMIN)
# ============================================================

@app.websocket("/ws/sistema")
async def websocket_sistema(websocket: WebSocket):
    """Envía un snapshot de recursos cada INTERVALO_SISTEMA_S.

    La autenticación se valida con la misma cookie HttpOnly del login.
    Si no hay sesión admin, se cierra con código 1008 y no se envía nada.
    """
    await websocket.accept()

    token = websocket.cookies.get(COOKIE_NOMBRE)
    sesion = obtener_sesion(token)

    if not sesion or sesion.get("rol") != ADMIN_ROL:
        await websocket.close(code=1008)
        return

    ip = websocket.client.host if websocket.client else "desconocida"
    registrar_auditoria(
        "ws_sistema_conectado",
        usuario=sesion.get("usuario"),
        ip=ip,
    )

    try:
        while True:
            datos = await asyncio.to_thread(obtener_metricas_sistema)
            await websocket.send_json(datos)
            await asyncio.sleep(INTERVALO_SISTEMA_S)

    except WebSocketDisconnect:
        pass

    except Exception as error:
        print(f"[WEBSOCKET SISTEMA ERROR] {error}")

    finally:
        try:
            await websocket.close()
        except Exception:
            pass