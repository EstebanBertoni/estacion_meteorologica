"""
Autenticación y sesiones para la administración remota.

Decisiones de diseño
--------------------
- Las contraseñas se guardan como **hash PBKDF2-HMAC-SHA256** con sal
  aleatoria. El archivo `backend/credentials.py` está en `.gitignore` y
  solo contiene el hash, nunca la contraseña en claro.
- Las sesiones viven **en memoria** del proceso (12 h por defecto). Si el
  servicio se reinicia, las sesiones se invalidan: es el comportamiento
  esperado para una administración de red local.
- La cookie es `HttpOnly` y `SameSite=Lax`; `Secure` se activa desde
  `credentials.py` cuando el acceso se publique por HTTPS. En HTTP de la
  LAN debe quedar en `False` o el navegador no la envía.
- Los intentos fallidos se limitan por IP y por usuario. El bloqueo es
  temporal y se guarda solo en memoria.
- Cada evento relevante se registra en `backend/logs/auditoria.log`
  (gitignoreado) y se expone en el panel de administración.
"""

from __future__ import annotations

import hashlib
import hmac
import math
import secrets
import threading
import time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path

from fastapi import HTTPException, Request, Response, status

# Configuración opcional: si credentials.py no existe, el login queda
# deshabilitado sin romper el arranque del backend.
try:
    import credentials as _cred
except ModuleNotFoundError:
    _cred = None


ADMIN_USUARIO = getattr(_cred, "ADMIN_USUARIO", None)
ADMIN_PASSWORD_HASH = getattr(_cred, "ADMIN_PASSWORD_HASH", None)
ADMIN_ROL = "admin"

SESSION_TTL_S = int(getattr(_cred, "SESSION_TTL_S", 12 * 60 * 60))
COOKIE_NOMBRE = "estacion_sesion"
COOKIE_SECURE = bool(getattr(_cred, "COOKIE_SECURE", False))
COOKIE_SAMESITE = "lax"

ITERACIONES_PBKDF2 = 600_000
ALGORITMO_HASH = "pbkdf2_sha256"

# Rate limiting: 5 fallos por usuario/IP o 10 por IP en 5 minutos
# bloquean 15 minutos.
MAX_FALLOS_USUARIO = 5
MAX_FALLOS_IP = 10
VENTANA_FALLOS_S = 5 * 60
BLOQUEO_S = 15 * 60

RUTA_AUDITORIA = Path(__file__).resolve().parent.parent / "logs" / "auditoria.log"

_sesiones: dict[str, dict] = {}
_sesiones_lock = threading.Lock()

_fallos: dict[str, list[float]] = {}
_fallos_lock = threading.Lock()

_auditoria: deque[dict] = deque(maxlen=300)
_auditoria_lock = threading.Lock()


# ============================================================
# CONTRASEÑAS
# ============================================================

def hash_password(password: str, iteraciones: int = ITERACIONES_PBKDF2) -> str:
    """Devuelve un hash autocontenido con formato `algoritmo$iter$sal$hash`."""
    if not isinstance(password, str) or not password:
        raise ValueError("La contraseña no puede estar vacía")

    sal = secrets.token_bytes(16)
    digesto = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        sal,
        iteraciones,
    )
    return f"{ALGORITMO_HASH}${iteraciones}${sal.hex()}${digesto.hex()}"


def verificar_password(password: str, almacenado: str | None) -> bool:
    """Compara en tiempo constante la contraseña con el hash guardado."""
    if not password or not almacenado:
        return False

    try:
        algoritmo, iteraciones_txt, sal_hex, hash_hex = almacenado.split("$")
        if algoritmo != ALGORITMO_HASH:
            return False
        iteraciones = int(iteraciones_txt)
        sal = bytes.fromhex(sal_hex)
        esperado = bytes.fromhex(hash_hex)
    except (ValueError, TypeError):
        return False

    # Un PBKDF2 exageradamente alto permitiría un DoS si el archivo de
    # credenciales fuera manipulado; se acota a un rango razonable.
    if not (10_000 <= iteraciones <= 2_000_000):
        return False

    digesto = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        sal,
        iteraciones,
    )
    return hmac.compare_digest(digesto, esperado)


def auth_configurada() -> bool:
    """True solo si hay usuario y hash de administrador cargados."""
    return bool(ADMIN_USUARIO and ADMIN_PASSWORD_HASH)


def credenciales_validas(usuario: str, password: str) -> bool:
    """Valida usuario y contraseña sin filtrar cuál de los dos falló."""
    if not auth_configurada():
        return False

    usuario_ok = hmac.compare_digest(
        str(usuario).encode("utf-8"),
        str(ADMIN_USUARIO).encode("utf-8"),
    )
    # Se calcula siempre el hash para no distinguir por tiempo entre un
    # usuario inexistente y una contraseña incorrecta.
    password_ok = verificar_password(password, ADMIN_PASSWORD_HASH)
    return usuario_ok and password_ok


# ============================================================
# SESIONES EN MEMORIA
# ============================================================

def _limpiar_sesiones_vencidas(ahora: float) -> None:
    for token in list(_sesiones):
        if _sesiones[token]["expira"] <= ahora:
            _sesiones.pop(token, None)


def crear_sesion(
    usuario: str,
    rol: str,
    ip: str | None = None,
    agente: str | None = None,
) -> tuple[str, dict]:
    """Crea una sesión y devuelve (token, datos públicos de la sesión)."""
    ahora = time.time()
    token = secrets.token_urlsafe(32)

    sesion = {
        "usuario": usuario,
        "rol": rol,
        "ip": ip,
        "agente": (agente or "")[:200],
        "creada": ahora,
        "expira": ahora + SESSION_TTL_S,
    }

    with _sesiones_lock:
        _limpiar_sesiones_vencidas(ahora)
        _sesiones[token] = sesion

    return token, _sesion_publica(sesion)


def obtener_sesion(token: str | None) -> dict | None:
    """Devuelve la sesión si el token existe y no venció."""
    if not token:
        return None

    ahora = time.time()
    with _sesiones_lock:
        sesion = _sesiones.get(token)
        if not sesion:
            return None
        if sesion["expira"] <= ahora:
            _sesiones.pop(token, None)
            return None
        return dict(sesion)


def cerrar_sesion(token: str | None) -> dict | None:
    """Elimina la sesión y devuelve sus datos (para auditoría)."""
    if not token:
        return None
    with _sesiones_lock:
        return _sesiones.pop(token, None)


def _sesion_publica(sesion: dict) -> dict:
    return {
        "usuario": sesion["usuario"],
        "rol": sesion["rol"],
        "creada": datetime.fromtimestamp(
            sesion["creada"], tz=timezone.utc
        ).isoformat(timespec="seconds"),
        "expira": datetime.fromtimestamp(
            sesion["expira"], tz=timezone.utc
        ).isoformat(timespec="seconds"),
    }


def sesion_desde_request(request: Request) -> dict | None:
    """Lee la cookie de sesión del request HTTP."""
    return obtener_sesion(request.cookies.get(COOKIE_NOMBRE))


def sesion_publica_desde_request(request: Request) -> dict | None:
    sesion = sesion_desde_request(request)
    return _sesion_publica(sesion) if sesion else None


def requiere_admin(request: Request) -> dict:
    """Dependencia FastAPI: exige una sesión con rol admin."""
    sesion = sesion_desde_request(request)
    if not sesion:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sesión requerida",
            headers={"WWW-Authenticate": "Cookie"},
        )
    if sesion.get("rol") != ADMIN_ROL:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Permisos insuficientes",
        )
    return sesion


def aplicar_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=COOKIE_NOMBRE,
        value=token,
        max_age=SESSION_TTL_S,
        httponly=True,
        secure=COOKIE_SECURE,
        samesite=COOKIE_SAMESITE,
        path="/",
    )


def borrar_cookie(response: Response) -> None:
    response.delete_cookie(
        key=COOKIE_NOMBRE,
        path="/",
        secure=COOKIE_SECURE,
        httponly=True,
        samesite=COOKIE_SAMESITE,
    )


# ============================================================
# RATE LIMITING
# ============================================================

def _purgar_fallos(clave: str, ahora: float) -> list[float]:
    intentos = _fallos.get(clave, [])
    vigentes = [t for t in intentos if ahora - t <= VENTANA_FALLOS_S]
    if vigentes:
        _fallos[clave] = vigentes
    else:
        _fallos.pop(clave, None)
    return vigentes


def bloqueo_restante(ip: str | None, usuario: str | None) -> int:
    """Segundos de bloqueo restantes (0 si no está bloqueado)."""
    ahora = time.monotonic()
    restante = 0.0

    with _fallos_lock:
        claves = [(f"ip:{ip}", MAX_FALLOS_IP)]
        if usuario:
            claves.append((f"user:{ip}|{usuario.lower()}", MAX_FALLOS_USUARIO))

        for clave, maximo in claves:
            intentos = _purgar_fallos(clave, ahora)
            if len(intentos) >= maximo:
                transcurrido = ahora - intentos[-1]
                restante = max(restante, BLOQUEO_S - transcurrido)

    return max(0, math.ceil(restante))


def registrar_fallo(ip: str | None, usuario: str | None) -> None:
    ahora = time.monotonic()
    with _fallos_lock:
        claves = [f"ip:{ip}"]
        if usuario:
            claves.append(f"user:{ip}|{usuario.lower()}")
        for clave in claves:
            _purgar_fallos(clave, ahora)
            _fallos.setdefault(clave, []).append(ahora)


def limpiar_fallos(ip: str | None, usuario: str | None) -> None:
    with _fallos_lock:
        _fallos.pop(f"ip:{ip}", None)
        if usuario:
            _fallos.pop(f"user:{ip}|{usuario.lower()}", None)


def ip_cliente(request: Request) -> str:
    """IP directa del cliente (sin confiar en cabeceras reenviadas)."""
    return request.client.host if request.client else "desconocida"


# ============================================================
# AUDITORÍA
# ============================================================

def registrar_auditoria(
    evento: str,
    *,
    usuario: str | None = None,
    ip: str | None = None,
    detalle: str | None = None,
    exito: bool = True,
) -> None:
    """Agrega el evento al anillo en memoria, al log y a la consola."""
    entrada = {
        "cuando": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "evento": evento,
        "usuario": usuario,
        "ip": ip,
        "detalle": detalle,
        "exito": bool(exito),
    }

    with _auditoria_lock:
        _auditoria.appendleft(entrada)
        try:
            RUTA_AUDITORIA.parent.mkdir(parents=True, exist_ok=True)
            with RUTA_AUDITORIA.open("a", encoding="utf-8") as archivo:
                archivo.write(
                    f"{entrada['cuando']} | {evento} | "
                    f"usuario={usuario or '-'} | ip={ip or '-'} | "
                    f"exito={entrada['exito']} | {detalle or '-'}\n"
                )
        except OSError as error:
            print(f"[AUDITORIA] No se pudo escribir el log: {error}")

    print(
        f"[AUDITORIA] {evento} usuario={usuario or '-'} "
        f"ip={ip or '-'} exito={entrada['exito']}"
    )


def listar_auditoria(limite: int = 100) -> list[dict]:
    """Últimos eventos, más recientes primero."""
    with _auditoria_lock:
        return list(_auditoria)[: max(1, min(limite, 300))]
