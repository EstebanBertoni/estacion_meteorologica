import requests
from datetime import datetime, timezone

from funciones.database import ZONA_LOCAL, rango_dia_local_utc

URL_BASE = "https://api.open-meteo.com/v1/forecast"

# Variables del estado actual que nos interesan (API de Open-Meteo)
VARIABLES_ACTUALES = (
    "temperature_2m,"
    "relative_humidity_2m,"
    "pressure_msl,"
    "surface_pressure,"
    "wind_speed_10m,"
    "wind_direction_10m,"
    "wind_gusts_10m,"
    "precipitation"
)


def obtener_openmeteo(latitud: float, longitud: float, timeout: int = 10) -> dict | None:
    """
    Consulta el estado actual del modelo para las coordenadas de la
    estación y lo devuelve normalizado.

    IMPORTANTE — procedencia del dato: los valores de Open-Meteo son
    SALIDA DE MODELO NUMÉRICO interpolada a la coordenada, NO una
    medición instrumental. Se almacenan en su propia tabla y con el
    campo `fuente` para no mezclarlos jamás con las mediciones reales
    de la estación.

    Nota sobre presiones:
    - pressure_msl: presión reducida al nivel del mar (comparable entre
      estaciones y con el METAR histórico).
    - surface_pressure: presión del modelo a la altitud de la celda.
    Ambas se almacenan; para comparar con nuestra `presion_mar` local,
    usar `presion_msl_hpa`.
    - precipitation: lluvia actual del modelo en mm/h (también modelo,
    no pluviómetro).
    - prob_lluvia: máxima probabilidad horaria de precipitación del día
    local, calculada sobre el bloque `hourly` del modelo.

    Devuelve None ante error de red o respuesta inesperada.
    """

    params = {
        "latitude": latitud,
        "longitude": longitud,
        "current": VARIABLES_ACTUALES,
        # Probabilidad horaria: se usa para el máximo diario mostrado
        # en el dashboard. Es modelo, no medición local.
        "hourly": "precipitation_probability",
        # Salida/puesta del sol (grupo "Día" del dashboard). Vienen en UTC
        # por la disciplina del proyecto y se convierten a hora local al normalizar.
        "daily": "sunrise,sunset",
        "forecast_days": 2,
        "wind_speed_unit": "kmh",
        # Disciplina UTC: la hora del modelo llega como ISO en UTC y la
        # local la calcula el frontend, igual que con el resto del sistema.
        "timezone": "UTC",
    }

    try:
        response = requests.get(URL_BASE, params=params, timeout=timeout)
        response.raise_for_status()
        datos = response.json()

    except requests.exceptions.RequestException as error:
        print(f"[OPEN-METEO ERROR] {error}")
        return None

    actual = datos.get("current")
    if not actual:
        print("[OPEN-METEO] Respuesta sin bloque 'current'")
        return None

    # Normalizar la hora del modelo a ISO 8601 UTC explícito.
    # Open-Meteo devuelve "2026-10-10T02:15" (con timezone=UTC).
    hora_modelo = actual.get("time")
    fecha_observacion = None
    if hora_modelo:
        try:
            fecha_observacion = (
                datetime.fromisoformat(hora_modelo)
                .replace(tzinfo=timezone.utc)
                .isoformat(timespec="seconds")
            )
        except ValueError:
            fecha_observacion = hora_modelo   # conservar crudo ante formatos nuevos

    # Probabilidad máxima de lluvia del día local. Open-Meteo entrega
    # horas como "2026-11-28T15:00" (sin offset); se normalizan al
    # mismo formato ISO UTC que el resto del sistema antes de comparar.
    prob_lluvia = None
    inicio_dia, fin_dia = rango_dia_local_utc()
    bloque_horario = datos.get("hourly") or {}
    horas = bloque_horario.get("time") or []
    probabilidades = bloque_horario.get("precipitation_probability") or []

    for hora, prob in zip(horas, probabilidades):
        if prob is None:
            continue
        try:
            hora_utc = (
                datetime.fromisoformat(hora)
                .replace(tzinfo=timezone.utc)
                .isoformat(timespec="seconds")
            )
        except (TypeError, ValueError):
            continue
        if inicio_dia <= hora_utc < fin_dia:
            prob_lluvia = prob if prob_lluvia is None else max(prob_lluvia, prob)

    # Salida/puesta del sol (ISO UTC). El bloque daily viene en UTC: se elige
    # la entrada cuyo día local (UTC-3) coincide con el día local actual.
    bloque_diario = datos.get("daily") or {}
    amaneceres = bloque_diario.get("sunrise") or []
    atardeceres = bloque_diario.get("sunset") or []
    hoy_local = datetime.now(timezone.utc).astimezone(ZONA_LOCAL).date()

    def _elegir_dia_local(valores):
        if not valores:
            return None
        for indice, valor in enumerate(valores):
            try:
                dt = datetime.fromisoformat(valor)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                if dt.astimezone(ZONA_LOCAL).date() == hoy_local:
                    return valores[indice]
            except (TypeError, ValueError):
                continue
        return valores[0]

    salida_sol = _elegir_dia_local(amaneceres)
    puesta_sol = _elegir_dia_local(atardeceres)
    # Normalizar a ISO UTC explícito (Open-Meteo devuelve sin offset con timezone=UTC).
    def _iso_utc(valor):
        if not valor:
            return None
        try:
            return datetime.fromisoformat(valor).replace(tzinfo=timezone.utc).isoformat(timespec="seconds")
        except (TypeError, ValueError):
            return valor
    salida_sol = _iso_utc(salida_sol)
    puesta_sol = _iso_utc(puesta_sol)

    return {
        "fecha_observacion": fecha_observacion,
        "fuente": "open-meteo",
        "latitud": latitud,
        "longitud": longitud,
        "temp_c": actual.get("temperature_2m"),
        "humedad": actual.get("relative_humidity_2m"),
        "presion_msl_hpa": actual.get("pressure_msl"),
        "presion_superficie_hpa": actual.get("surface_pressure"),
        "viento_kmh": actual.get("wind_speed_10m"),
        "viento_dir": actual.get("wind_direction_10m"),
        "rafagas_kmh": actual.get("wind_gusts_10m"),
        # Precipitación actual del modelo en mm/h. Es salida de modelo,
        # no lectura de un pluviómetro local.
        "lluvia_mm_h": actual.get("precipitation"),
        "prob_lluvia": prob_lluvia,
        # Salida/puesta del sol en ISO UTC (se formatea a hora local en main).
        "salida_sol": salida_sol,
        "puesta_sol": puesta_sol,
    }
