from datetime import datetime, timedelta, timezone
from pathlib import Path
import sqlite3

# ------------------------------------------------------------
# Ruta absoluta: la base de datos vive junto al paquete backend.
# Antes se usaba una ruta relativa, lo que generaba DOS bases
# de datos distintas según el directorio desde donde se lanzara
# uvicorn. Con ruta absoluta eso ya no puede pasar.
# ------------------------------------------------------------
DB_PATH = Path(__file__).resolve().parent.parent / "estacion_meteo.db"

# Copias de seguridad consistentes de la base (ver `respaldar_base_datos`).
# La carpeta está en .gitignore: nunca se sube al repositorio.
BACKUP_DIR = DB_PATH.parent / "backups"

# Hora local de la estación (Argentina, UTC-3). El "día" de los
# agregados es el día local, no el UTC de los timestamps guardados.
ZONA_LOCAL = timezone(timedelta(hours=-3))


def rango_dia_local_utc(ahora: datetime | None = None) -> tuple[str, str]:
    """Devuelve (inicio, fin) del día local actual como ISO UTC.

    Los límites se devuelven como texto con el mismo formato que
    `fecha_hora` / `fecha_observacion`, para poder compararlos con
    SQLite directamente (orden lexicográfico = orden cronológico).
    """
    referencia = ahora or datetime.now(timezone.utc)
    local = referencia.astimezone(ZONA_LOCAL)
    inicio_local = local.replace(hour=0, minute=0, second=0, microsecond=0)
    fin_local = inicio_local + timedelta(days=1)
    return (
        inicio_local.astimezone(timezone.utc).isoformat(timespec="seconds"),
        fin_local.astimezone(timezone.utc).isoformat(timespec="seconds"),
    )


def init_db():
    """Crea la tabla de mediciones si no existe y agrega columnas si faltan."""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS mediciones (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts_adquisicion TEXT,
            fecha_hora TEXT NOT NULL,
            temp_dht REAL,
            humedad REAL,
            temp_bmp REAL,
            presion REAL,
            altitud REAL,
            punto_rocio REAL,
            sensacion_termica REAL,
            rssi INTEGER,
            lux REAL,
            t_chip REAL,
            viento_velocidad REAL,
            viento_rafaga REAL,
            viento_direccion TEXT,
            fuente_viento TEXT,
            lluvia_mm_h REAL,
            fuente_lluvia TEXT,
            fuente_sensores TEXT
        )
        """
    )

    # Migración automática para bases preexistentes sin estas columnas
    columnas_nuevas = [
        ("ts_adquisicion", "TEXT"),
        ("lux", "REAL"),
        ("t_chip", "REAL"),
        ("viento_velocidad", "REAL"),
        ("viento_rafaga", "REAL"),
        ("viento_direccion", "TEXT"),
        ("fuente_viento", "TEXT"),
        ("lluvia_mm_h", "REAL"),
        ("fuente_lluvia", "TEXT"),
        ("fuente_sensores", "TEXT"),
    ]

    cursor.execute("PRAGMA table_info(mediciones)")
    columnas_existentes = [col[1] for col in cursor.fetchall()]

    for col_nombre, col_tipo in columnas_nuevas:
        if col_nombre not in columnas_existentes:
            cursor.execute(
                f"ALTER TABLE mediciones ADD COLUMN {col_nombre} {col_tipo}"
            )

    # Índice por tiempo: es la consulta dominante en un histórico
    cursor.execute(
        "CREATE INDEX IF NOT EXISTS idx_mediciones_fecha_hora "
        "ON mediciones (fecha_hora)"
    )

    # --------------------------------------------------------
    # Referencia regional de Open-Meteo (salida de modelo numérico,
    # NO medición local). Tabla separada de `mediciones` a propósito:
    # mezclar modelo con instrumento fabricaría datos falsos.
    # --------------------------------------------------------
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS referencia_openmeteo (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            fecha_observacion TEXT NOT NULL,
            fecha_recepcion TEXT NOT NULL,
            fuente TEXT NOT NULL,
            latitud REAL,
            longitud REAL,
            temp_c REAL,
            humedad REAL,
            presion_msl_hpa REAL,
            presion_superficie_hpa REAL,
            viento_kmh REAL,
            viento_dir INTEGER,
            rafagas_kmh REAL,
            lluvia_mm_h REAL,
            prob_lluvia REAL
        )
        """
    )

    # Unicidad por hora de observación del modelo: consultar dos veces
    # el mismo estado no duplica filas.
    cursor.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_referencia_observacion "
        "ON referencia_openmeteo (fecha_observacion)"
    )

    # Migración de la tabla de referencia para bases preexistentes.
    cursor.execute("PRAGMA table_info(referencia_openmeteo)")
    columnas_referencia = [col[1] for col in cursor.fetchall()]
    if "lluvia_mm_h" not in columnas_referencia:
        cursor.execute(
            "ALTER TABLE referencia_openmeteo ADD COLUMN lluvia_mm_h REAL"
        )
    if "prob_lluvia" not in columnas_referencia:
        cursor.execute(
            "ALTER TABLE referencia_openmeteo ADD COLUMN prob_lluvia REAL"
        )

    # Migración: la tabla observaciones_metar quedó vacía (SAFS no
    # emite METAR). Se elimina solo si realmente está vacía.
    cursor.execute(
        "SELECT name FROM sqlite_master WHERE type='table' "
        "AND name='observaciones_metar'"
    )
    if cursor.fetchone():
        cursor.execute("SELECT COUNT(*) FROM observaciones_metar")
        if cursor.fetchone()[0] == 0:
            cursor.execute("DROP TABLE observaciones_metar")
            print("[DB] Tabla observaciones_metar vacía eliminada")
        else:
            print("[DB] AVISO: observaciones_metar tiene datos; no se eliminó")

    conn.commit()
    conn.close()


def insertar_medicion(data: dict, fecha_hora: str | None = None):
    """
    Inserta una medición en `mediciones`.

    Distingue dos timestamps (requisito del diseño):
    - ts_adquisicion: hora de medición/adquisición (ISO 8601 UTC).
      En filas promediadas es el inicio del minuto de la ventana.
    - fecha_hora: momento de recepción, o inicio del minuto cerrado
      cuando se pasa `fecha_hora` explícitamente.

    Los valores ausentes (sensor fallido) se guardan como NULL,
    nunca como 0.
    """
    if not data:
        return

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    if fecha_hora is None:
        fecha_hora = datetime.now(timezone.utc).isoformat(timespec="seconds")

    cursor.execute(
        """
        INSERT INTO mediciones (
            ts_adquisicion, fecha_hora, temp_dht, humedad,
            temp_bmp, presion, altitud, punto_rocio, sensacion_termica, rssi,
            lux, t_chip,
            viento_velocidad, viento_rafaga, viento_direccion, fuente_viento,
            lluvia_mm_h, fuente_lluvia, fuente_sensores
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            data.get("ts_adquisicion"),
            fecha_hora,
            data.get("t_dht"),
            data.get("humedad"),
            data.get("t_bmp"),
            data.get("presion"),
            data.get("altitud"),
            data.get("punto_rocio"),
            data.get("sensacion_termica"),
            data.get("rssi"),
            data.get("lux"),
            data.get("t_chip"),
            data.get("viento_velocidad"),
            data.get("viento_rafaga"),
            data.get("viento_direccion"),
            data.get("fuente_viento"),
            data.get("lluvia_mm_h"),
            data.get("fuente_lluvia"),
            data.get("fuente_sensores"),
        ),
    )

    conn.commit()
    conn.close()


def obtener_historial(limite=100):
    """Devuelve las últimas N mediciones registradas (más recientes primero)."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    cursor.execute(
        """
        SELECT * FROM mediciones ORDER BY id DESC LIMIT ?
        """,
        (limite,),
    )

    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]


def insertar_referencia(data: dict) -> bool:
    """
    Inserta una observación de referencia (Open-Meteo). Devuelve True
    solo si era nueva: el índice único sobre fecha_observacion hace
    que reconsultar el mismo estado del modelo no duplique filas.
    """
    if not data or not data.get("fecha_observacion"):
        return False

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    fecha_recepcion = datetime.now(timezone.utc).isoformat(timespec="seconds")

    cursor.execute(
        """
        INSERT OR IGNORE INTO referencia_openmeteo (
            fecha_observacion, fecha_recepcion, fuente,
            latitud, longitud, temp_c, humedad,
            presion_msl_hpa, presion_superficie_hpa,
            viento_kmh, viento_dir, rafagas_kmh, lluvia_mm_h, prob_lluvia
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            data.get("fecha_observacion"),
            fecha_recepcion,
            data.get("fuente"),
            data.get("latitud"),
            data.get("longitud"),
            data.get("temp_c"),
            data.get("humedad"),
            data.get("presion_msl_hpa"),
            data.get("presion_superficie_hpa"),
            data.get("viento_kmh"),
            data.get("viento_dir"),
            data.get("rafagas_kmh"),
            data.get("lluvia_mm_h"),
            data.get("prob_lluvia"),
        ),
    )

    insertado = cursor.rowcount > 0
    conn.commit()
    conn.close()
    return insertado


def obtener_ultima_referencia() -> dict | None:
    """Devuelve la última observación de referencia almacenada."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    cursor.execute(
        """
        SELECT * FROM referencia_openmeteo
        ORDER BY id DESC LIMIT 1
        """
    )

    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None


def respaldar_base_datos(retener: int = 8) -> dict:
    """Copia consistente de la base SQLite y verifica la copia.

    Se usa la API `sqlite3.Connection.backup`, que copia páginas de forma
    transaccional: no hace falta cerrar el backend ni detener las
    escrituras. Una copia manual del archivo podría quedar inconsistente
    si coincide con una escritura o con el WAL activo.

    La copia se guarda en `backend/backups/` y se conservan las últimas
    `retener` (0 o negativo = sin límite). Devuelve un resumen con la
    ruta, el tamaño, la verificación y las copias eliminadas.
    """
    if not DB_PATH.exists():
        raise FileNotFoundError(f"No existe la base de datos: {DB_PATH}")

    BACKUP_DIR.mkdir(parents=True, exist_ok=True)

    ahora = datetime.now(timezone.utc)
    destino = BACKUP_DIR / f"estacion_meteo_{ahora:%Y%m%d_%H%M%S_%fZ}.db"

    origen = sqlite3.connect(DB_PATH)
    copia = sqlite3.connect(destino)
    try:
        origen.backup(copia)
        copia.commit()
    finally:
        copia.close()
        origen.close()

    # Verificación: una copia que no pasa integrity_check se descarta.
    verificacion = sqlite3.connect(destino)
    try:
        resultado = verificacion.execute("PRAGMA integrity_check").fetchone()[0]
        filas = verificacion.execute(
            "SELECT COUNT(*) FROM mediciones"
        ).fetchone()[0]
    finally:
        verificacion.close()

    if resultado != "ok":
        destino.unlink(missing_ok=True)
        raise sqlite3.DatabaseError(
            f"La copia no pasó integrity_check: {resultado}"
        )

    eliminados = []
    if retener > 0:
        copias = sorted(BACKUP_DIR.glob("estacion_meteo_*.db"))
        for vieja in copias[:-retener]:
            try:
                vieja.unlink()
                eliminados.append(vieja.name)
            except OSError as error:
                print(f"[DB] No se pudo borrar la copia {vieja.name}: {error}")

    return {
        "cuando": ahora.isoformat(timespec="seconds"),
        "archivo": destino.name,
        "ruta": str(destino),
        "bytes": destino.stat().st_size,
        "filas": filas,
        "verificacion": resultado,
        "eliminados": eliminados,
    }


def listar_respaldos() -> list[dict]:
    """Lista las copias disponibles, de la más nueva a la más antigua."""
    if not BACKUP_DIR.exists():
        return []

    copias = sorted(
        BACKUP_DIR.glob("estacion_meteo_*.db"),
        key=lambda ruta: ruta.stat().st_mtime,
        reverse=True,
    )

    return [
        {
            "archivo": ruta.name,
            "bytes": ruta.stat().st_size,
            "modificado": datetime.fromtimestamp(
                ruta.stat().st_mtime, tz=timezone.utc
            ).isoformat(timespec="seconds"),
        }
        for ruta in copias
    ]
