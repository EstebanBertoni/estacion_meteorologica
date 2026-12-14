"""Integración con el SIGA (INTA) para el respaldo de la estación física.

El SIGA publica la red de estaciones automáticas del INTA. Para Rafaela
se usa la estación ``A872862`` ("Rafaela - EEA Rafaela"), que coincide
con la planilla adjunta de estaciones:

    Id Interno | Nombre                | Localidad | Provincia | Latitud  | Longitud
    A872862    | Rafaela - EEA Rafaela | Rafaela   | Santa Fe  | -31,1999 | -61,5001

Endpoints públicos (sin autenticación):

- ``param_type=estacionautomatica`` devuelve el listado completo con el
  estado actual de cada estación. El servidor ignora ``param_value``, así
  que hay que filtrar localmente por ``idInterno``.
- ``param_type=datosestaciones`` devuelve la serie de registros (cada
  ~10 minutos) de una estación para un rango de fechas. El formato que
  usa el propio frontend del SIGA es:

      <id numérico>/<d-m-aaaa> 00:00:00/<d-m-aaaa> 23:59:59

  Los separadores ``/`` deben quedar sin codificar y los espacios se
  envían como ``%20``; por eso la URL se arma a mano.

El SIGA no publica viento ni presión para esta estación: el respaldo
solo aporta temperatura, humedad y precipitación. El viento del modelo
Open-Meteo se conserva por separado con su propia procedencia.

Este módulo no imprime nada: devuelve un diccionario normalizado para
que ``main.py`` registre el resultado en la bitácora.
"""

from datetime import datetime, timedelta, timezone

import requests

URL_BASE = "https://siga.inta.gob.ar/fbiwRvFJhJLjjwhN.php"

# Estación de referencia (la de la planilla adjunta).
ESTACION_ID = "A872862"
ESTACION_ID_NUMERICO = 292
ESTACION_NOMBRE = "Rafaela - EEA Rafaela"
ESTACION_LOCALIDAD = "Rafaela"
ESTACION_PROVINCIA = "Santa Fe"
ESTACION_LATITUD = -31.1999
ESTACION_LONGITUD = -61.5001
ESTACION_FUENTE = "SIGA-INTA (EEA Rafaela)"

# Si el último registro de la estación tiene más antigüedad que esto, se
# considera que el SIGA tampoco está entregando datos actuales y se pasa
# al siguiente nivel de la jerarquía (Open-Meteo). Ventana amplia para
# priorizar la medición real INTA sobre el modelo cuando hay demoras.
MAX_EDAD_DATO_S = 12 * 60 * 60

# Encabezados de la serie: no se publica viento, pero sí lluvia acumulada
# del día (``precDiaCrono``). La diferencia entre dos registros separados
# por ~1 hora permite estimar la lluvia de la última hora.
_VENTANA_LLUVIA_S = 60 * 60
_TOLERANCIA_LLUVIA_S = 30 * 60

_CABECERAS = {
    "Accept": "application/json",
    "User-Agent": "estacion-meteo-rafaela/1.0",
}


def _numero(valor):
    """Convierte a float un valor del SIGA; None si no es numérico."""
    if valor is None or isinstance(valor, bool):
        return None
    try:
        return float(valor)
    except (TypeError, ValueError):
        return None


def _parsear_fecha(valor):
    """Normaliza las fechas del SIGA (``...Z[UTC]``) a datetime UTC."""
    if not valor:
        return None
    texto = str(valor).strip()
    texto = texto.replace("Z[UTC]", "").replace("[UTC]", "")
    if texto.endswith("Z"):
        texto = texto[:-1] + "+00:00"
    try:
        fecha = datetime.fromisoformat(texto)
    except ValueError:
        return None
    if fecha.tzinfo is None:
        fecha = fecha.replace(tzinfo=timezone.utc)
    return fecha.astimezone(timezone.utc)


def _get_json(url, timeout):
    respuesta = requests.get(url, timeout=timeout, headers=_CABECERAS)
    respuesta.raise_for_status()
    return respuesta.json()


def _obtener_estacion(timeout):
    """Devuelve (estación, error) del listado completo del SIGA."""
    try:
        listado = _get_json(
            f"{URL_BASE}?param_type=estacionautomatica&param_value=",
            timeout,
        )
    except Exception as error:
        return None, f"listado: {error}"

    if not isinstance(listado, list):
        return None, "listado: respuesta inesperada"

    for estacion in listado:
        if str(estacion.get("idInterno", "")).strip().upper() == ESTACION_ID:
            return estacion, None

    return None, f"listado: no aparece la estación {ESTACION_ID}"


def _formatear_fecha_siga(fecha):
    """Formato ``d-m-aaaa`` que espera el endpoint de la serie."""
    return f"{fecha.day}-{fecha.month}-{fecha.year}"


def _obtener_serie(id_estacion, timeout):
    """Devuelve (registros ordenados, error) de las últimas 48 horas.

    Cada registro es una tupla ``(datetime_utc, diccionario_crudo)``.
    Se consulta desde el día anterior para poder calcular la lluvia de
    la última hora cuando la consulta cae cerca de la medianoche UTC.
    """
    hoy = datetime.now(timezone.utc).date()
    ayer = hoy - timedelta(days=1)
    rango = (
        f"{_formatear_fecha_siga(ayer)}%2000:00:00/"
        f"{_formatear_fecha_siga(hoy)}%2023:59:59"
    )
    url = (
        f"{URL_BASE}?param_type=datosestaciones"
        f"&param_value={id_estacion}/{rango}"
    )

    try:
        serie = _get_json(url, timeout)
    except Exception as error:
        return [], f"serie: {error}"

    if not isinstance(serie, list):
        return [], "serie: respuesta inesperada"

    registros = []
    for crudo in serie:
        fecha = _parsear_fecha(crudo.get("fechaHora"))
        if fecha is not None:
            registros.append((fecha, crudo))

    registros.sort(key=lambda registro: registro[0])
    return registros, None


def _lluvia_ultima_hora(registros):
    """Estima la lluvia de la última hora con ``precDiaCrono``.

    Devuelve None cuando no hay dos registros comparables o cuando el
    acumulado diario se reinició entre ambos (medianoche).
    """
    if len(registros) < 2:
        return None

    fecha_ultima, ultimo = registros[-1]
    objetivo = fecha_ultima - timedelta(seconds=_VENTANA_LLUVIA_S)

    anteriores = [
        (fecha, crudo)
        for fecha, crudo in registros
        if fecha <= objetivo
    ]
    fecha_base, base = anteriores[-1] if anteriores else registros[0]

    separacion_s = (fecha_ultima - fecha_base).total_seconds()
    if separacion_s <= 0 or separacion_s > _VENTANA_LLUVIA_S + _TOLERANCIA_LLUVIA_S:
        return None

    acumulado_ultimo = _numero(ultimo.get("precDiaCrono"))
    acumulado_base = _numero(base.get("precDiaCrono"))

    if acumulado_ultimo is None or acumulado_base is None:
        return None
    if acumulado_ultimo < acumulado_base:
        # El acumulado diario se reinició: la resta no representa 1 hora.
        return None

    return round(acumulado_ultimo - acumulado_base, 1)


def consultar_siga(timeout=20):
    """Consulta la estación Rafaela del SIGA y normaliza el resultado.

    Devuelve un diccionario con esta forma::

        {
            "ok": bool,
            "motivo": str,      # texto listo para la bitácora
            "datos": dict|None, # valores normalizados si ok
            "detalle": str,     # qué endpoint aportó los datos
        }

    No lanza excepciones por fallas de red o formato: el llamador decide
    si corresponde bajar al siguiente nivel de la jerarquía.
    """
    estacion, error_listado = _obtener_estacion(timeout)

    id_numerico = (
        estacion.get("id") if isinstance(estacion, dict) else None
    ) or ESTACION_ID_NUMERICO

    registros, error_serie = _obtener_serie(id_numerico, timeout)
    ultimo = registros[-1] if registros else None

    if estacion is None and ultimo is None:
        return {
            "ok": False,
            "motivo": f"sin respuesta útil ({error_listado}; {error_serie})",
            "datos": None,
            "detalle": "sin datos",
        }

    # La fecha más reciente entre el listado y la serie.
    fechas = []
    fecha_listado = None
    if isinstance(estacion, dict):
        fecha_listado = _parsear_fecha(estacion.get("ultimoRegistro"))
        if fecha_listado is not None:
            fechas.append(fecha_listado)
    fecha_serie = ultimo[0] if ultimo is not None else None
    if fecha_serie is not None:
        fechas.append(fecha_serie)

    if not fechas:
        return {
            "ok": False,
            "motivo": "último registro sin fecha válida",
            "datos": None,
            "detalle": error_serie or "serie",
        }

    fecha_observacion = max(fechas)
    edad_s = (datetime.now(timezone.utc) - fecha_observacion).total_seconds()
    if edad_s > MAX_EDAD_DATO_S:
        return {
            "ok": False,
            "motivo": (
                "último registro hace "
                f"{edad_s / 3600:.1f} h (máximo {MAX_EDAD_DATO_S / 3600:.0f} h)"
            ),
            "datos": None,
            "detalle": error_serie or "serie",
        }

    # Usar los valores de la fuente con la observación más reciente, para
    # que temperatura/humedad y `fecha_observacion` hablen del mismo registro.
    crudo_ultimo = ultimo[1] if ultimo is not None else {}
    temp_listado = _numero(estacion.get("temperaturaActual")) if estacion else None
    humedad_listado = _numero(estacion.get("humedad")) if estacion else None
    temp_serie = _numero(crudo_ultimo.get("tempAbrigo150"))
    humedad_serie = _numero(crudo_ultimo.get("humedad"))

    usar_serie = fecha_serie is not None and (
        fecha_listado is None or fecha_serie >= fecha_listado
    )
    if usar_serie:
        temp = temp_serie if temp_serie is not None else temp_listado
        humedad = humedad_serie if humedad_serie is not None else humedad_listado
    else:
        temp = temp_listado if temp_listado is not None else temp_serie
        humedad = humedad_listado if humedad_listado is not None else humedad_serie

    if temp is None and humedad is None:
        return {
            "ok": False,
            "motivo": "la estación no informa temperatura ni humedad",
            "datos": None,
            "detalle": error_listado or "listado",
        }

    lluvia = _lluvia_ultima_hora(registros)
    if lluvia is not None:
        origen_lluvia = "serie SIGA (última hora)"
    else:
        # El listado publica `precipitacion`, pero no es una lluvia horaria
        # (para Rafaela puede superar el acumulado de 4 días). Sin serie
        # comparable se deja sin dato antes que inventar una tasa mm/h.
        origen_lluvia = "sin serie comparable para estimar la última hora"

    bateria = _numero(crudo_ultimo.get("bateria")) if crudo_ultimo else None

    datos = {
        "id_interno": (
            estacion.get("idInterno") if estacion else ESTACION_ID
        ) or ESTACION_ID,
        "nombre": (
            estacion.get("nombre") if estacion else ESTACION_NOMBRE
        ) or ESTACION_NOMBRE,
        "localidad": (
            estacion.get("localidad") if estacion else ESTACION_LOCALIDAD
        ) or ESTACION_LOCALIDAD,
        "provincia": (
            estacion.get("provincia") if estacion else ESTACION_PROVINCIA
        ) or ESTACION_PROVINCIA,
        "latitud": (
            _numero(estacion.get("latitud")) if estacion else ESTACION_LATITUD
        ),
        "longitud": (
            _numero(estacion.get("longitud")) if estacion else ESTACION_LONGITUD
        ),
        "fecha_observacion": fecha_observacion.isoformat(timespec="seconds"),
        "temp_c": temp,
        "humedad": humedad,
        "lluvia_mm": lluvia,
        "origen_lluvia": origen_lluvia,
        "bateria_v": bateria,
        "fuente": ESTACION_FUENTE,
    }

    detalle = "listado + serie" if estacion and ultimo else (
        "listado" if estacion else "serie"
    )
    return {
        "ok": True,
        "motivo": "consulta correcta",
        "datos": datos,
        "detalle": detalle,
    }
