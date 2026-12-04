"""
Métricas del equipo que ejecuta el backend.

Se usan para el panel de administración (HTTP + WebSocket autenticado).
`psutil` es opcional: si no está instalado, el snapshot devuelve
`disponible: False` en lugar de romper el arranque del servicio.

La temperatura del equipo **no** se incluye aquí a propósito: la única
temperatura de chip que muestra el proyecto es la del ESP32 (`t_chip`),
que llega por MQTT y se guarda en la tabla `mediciones`.
"""

from __future__ import annotations

import os
import sqlite3
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

try:
    import psutil

    PSUTIL_DISPONIBLE = True
except ImportError:  # pragma: no cover - depende del entorno
    psutil = None
    PSUTIL_DISPONIBLE = False

from funciones.database import BACKUP_DIR, DB_PATH


# Umbrales de aviso del panel (no disparan alarmas sonoras).
UMBRAL_CPU = 85.0
UMBRAL_RAM = 90.0
UMBRAL_DISCO = 90.0

# Caché breve del conteo de filas: el WebSocket pide un snapshot cada 3 s
# y un COUNT(*) grande no necesita repetirse a esa cadencia.
_TTL_DB_S = 15.0
_cache_db: dict | None = None
_cache_db_ms = 0.0
_cache_lock = threading.Lock()

# Estado para calcular tasas de red/disco entre snapshots.
_ultimo_net: tuple[float, int, int] | None = None
_ultimo_disco: tuple[float, int, int] | None = None
_tasas_lock = threading.Lock()

_inicio_proceso = time.time()


def invalidar_cache() -> None:
    """Fuerza a recalcular los datos de la base en el próximo snapshot."""
    global _cache_db, _cache_db_ms
    with _cache_lock:
        _cache_db = None
        _cache_db_ms = 0.0


def _info_base_datos() -> dict:
    """Tamaño, filas y respaldos de SQLite, con caché breve."""
    global _cache_db, _cache_db_ms

    ahora = time.monotonic()
    with _cache_lock:
        if _cache_db is not None and ahora - _cache_db_ms < _TTL_DB_S:
            return dict(_cache_db)

    info = {
        "ruta": str(DB_PATH),
        "bytes": 0,
        "filas": None,
        "respaldos": {
            "cantidad": 0,
            "bytes": 0,
            "ultimo": None,
            "cuando": None,
        },
    }

    try:
        if DB_PATH.exists():
            info["bytes"] = DB_PATH.stat().st_size
            conn = sqlite3.connect(DB_PATH)
            try:
                info["filas"] = conn.execute(
                    "SELECT COUNT(*) FROM mediciones"
                ).fetchone()[0]
            finally:
                conn.close()
    except (OSError, sqlite3.Error) as error:
        info["error"] = str(error)

    try:
        if BACKUP_DIR.exists():
            copias = sorted(
                BACKUP_DIR.glob("estacion_meteo_*.db"),
                key=lambda ruta: ruta.stat().st_mtime,
            )
            info["respaldos"]["cantidad"] = len(copias)
            info["respaldos"]["bytes"] = sum(
                ruta.stat().st_size for ruta in copias
            )
            if copias:
                ultima = copias[-1]
                info["respaldos"]["ultimo"] = ultima.name
                info["respaldos"]["cuando"] = datetime.fromtimestamp(
                    ultima.stat().st_mtime, tz=timezone.utc
                ).isoformat(timespec="seconds")
    except OSError as error:
        info["respaldos"]["error"] = str(error)

    with _cache_lock:
        _cache_db = info
        _cache_db_ms = ahora

    return dict(info)


def _tasa_red(ahora: float) -> dict:
    """Bytes totales y tasa desde el snapshot anterior."""
    global _ultimo_net

    if not PSUTIL_DISPONIBLE:
        return {}

    try:
        net = psutil.net_io_counters()
    except (OSError, RuntimeError):
        return {}

    with _tasas_lock:
        tasa_envio = tasa_recepcion = 0.0
        anterior = _ultimo_net
        _ultimo_net = (ahora, net.bytes_sent, net.bytes_recv)

    if anterior is not None:
        delta_t = max(ahora - anterior[0], 0.001)
        tasa_envio = max(0.0, (net.bytes_sent - anterior[1]) / delta_t)
        tasa_recepcion = max(0.0, (net.bytes_recv - anterior[2]) / delta_t)

    return {
        "enviado": net.bytes_sent,
        "recibido": net.bytes_recv,
        "envio_bps": round(tasa_envio, 1),
        "recepcion_bps": round(tasa_recepcion, 1),
    }


def _tasa_disco(ahora: float) -> dict:
    """Lectura/escritura acumulada y tasa desde el snapshot anterior."""
    global _ultimo_disco

    if not PSUTIL_DISPONIBLE:
        return {}

    try:
        disco = psutil.disk_io_counters()
    except (OSError, RuntimeError):
        return {}

    if disco is None:
        return {}

    with _tasas_lock:
        tasa_lectura = tasa_escritura = 0.0
        anterior = _ultimo_disco
        _ultimo_disco = (ahora, disco.read_bytes, disco.write_bytes)

    if anterior is not None:
        delta_t = max(ahora - anterior[0], 0.001)
        tasa_lectura = max(0.0, (disco.read_bytes - anterior[1]) / delta_t)
        tasa_escritura = max(0.0, (disco.write_bytes - anterior[2]) / delta_t)

    return {
        "leido": disco.read_bytes,
        "escrito": disco.write_bytes,
        "lectura_bps": round(tasa_lectura, 1),
        "escritura_bps": round(tasa_escritura, 1),
    }


def obtener_metricas_sistema() -> dict:
    """Snapshot consistente para el panel de administración."""
    ahora_mono = time.monotonic()
    ahora_utc = datetime.now(timezone.utc)

    datos = {
        "cuando": ahora_utc.isoformat(timespec="seconds"),
        "disponible": PSUTIL_DISPONIBLE,
        "plataforma": {
            "sistema": os.name,
            "python": f"{os.sys.version_info.major}.{os.sys.version_info.minor}.{os.sys.version_info.micro}",
            "proceso_pid": os.getpid(),
        },
        "alertas": [],
        "base_datos": _info_base_datos(),
    }

    if not PSUTIL_DISPONIBLE:
        datos["alertas"].append("psutil no está instalado: métricas no disponibles")
        datos["uptime_s"] = None
        datos["proceso"] = {"uptime_s": round(time.time() - _inicio_proceso, 0)}
        return datos

    try:
        cpu_pct = psutil.cpu_percent(interval=None)
        nucleos = psutil.cpu_count(logical=True) or 1
        fisicos = psutil.cpu_count(logical=False) or nucleos

        try:
            carga = list(psutil.getloadavg())
        except (AttributeError, OSError):
            carga = []

        memoria = psutil.virtual_memory()
        swap = psutil.swap_memory()
        disco = psutil.disk_usage(DB_PATH.drive or os.path.abspath(os.sep))

        proceso_ps = psutil.Process(os.getpid())
        with proceso_ps.oneshot():
            proceso_cpu = proceso_ps.cpu_percent(interval=None)
            proceso_rss = proceso_ps.memory_info().rss
            proceso_hilos = proceso_ps.num_threads()
            proceso_creado = proceso_ps.create_time()

        datos.update({
            "cpu": {
                "porcentaje": round(cpu_pct, 1),
                "nucleos": nucleos,
                "nucleos_fisicos": fisicos,
                "carga": [round(valor, 2) for valor in carga],
            },
            "memoria": {
                "porcentaje": round(memoria.percent, 1),
                "usado": memoria.used,
                "total": memoria.total,
                "libre": memoria.available,
                "swap_porcentaje": round(swap.percent, 1),
                "swap_usado": swap.used,
                "swap_total": swap.total,
            },
            "disco": {
                "porcentaje": round(disco.percent, 1),
                "usado": disco.used,
                "total": disco.total,
                "libre": disco.free,
                "io": _tasa_disco(ahora_mono),
            },
            "red": _tasa_red(ahora_mono),
            "uptime_s": round(time.time() - psutil.boot_time(), 0),
            "proceso": {
                "pid": os.getpid(),
                "cpu_porcentaje": round(proceso_cpu, 1),
                "memoria": proceso_rss,
                "hilos": proceso_hilos,
                "uptime_s": round(time.time() - proceso_creado, 0),
            },
        })

        if datos["cpu"]["porcentaje"] >= UMBRAL_CPU:
            datos["alertas"].append(
                f"CPU alta: {datos['cpu']['porcentaje']:.0f} %"
            )
        if datos["memoria"]["porcentaje"] >= UMBRAL_RAM:
            datos["alertas"].append(
                f"Memoria alta: {datos['memoria']['porcentaje']:.0f} %"
            )
        if datos["disco"]["porcentaje"] >= UMBRAL_DISCO:
            datos["alertas"].append(
                f"Disco casi lleno: {datos['disco']['porcentaje']:.0f} %"
            )

    except Exception as error:  # psutil puede fallar en equipos exóticos
        datos["alertas"].append(f"No se pudieron leer las métricas: {error}")
        datos["cpu"] = {"porcentaje": None, "nucleos": None, "carga": []}
        datos["memoria"] = {"porcentaje": None}
        datos["disco"] = {"porcentaje": None, "io": {}}
        datos["red"] = {}
        datos["uptime_s"] = None
        datos["proceso"] = {"uptime_s": round(time.time() - _inicio_proceso, 0)}

    return datos
