# Pendientes — Estación Meteorológica IoT

Backlog vivo del proyecto. Actualizado el **2026-12-04** sobre `main`
(`281fd09`). Los puntos 5–8 están cerrados y verificados; solo quedan mejoras
opcionales.

## Resumen

| # | Pendiente | Tipo | Estado | Notas |
|---|---|---|---|---|
| 5 | Prueba real de compactación del buffer | Verificación | Verificado | Build de prueba flasheado; se observó recorte de pendientes (212→422→208). Producción reflasheada OK |
| 6 | Inicio de sesión y administración remota | Seguridad + UX | Verificado | Login, cookie, endpoints protegidos y panel funcionando en vivo |
| 7 | Recursos del sistema en tiempo real | Observabilidad | Verificado | `/api/v1/admin/sistema`, `/ws/sistema`, panel y respaldo manual funcionando |
| 8 | Temperatura del chip y gráfico histórico | Sensores + UI | Verificado | `t_chip` llega por MQTT, se guarda en SQLite y se muestra en dashboard |

---

## 5. Prueba real de compactación del buffer

**Objetivo:** confirmar en hardware que la compactación funciona al superar
el umbral calculado (208 KB en la partición `huge_app`).

**Estado (2026-12-04): verificado en hardware.**

- El sketch acepta `BUFFER_COMPACTAR_BYTES_PRUEBA` para forzar un umbral bajo
  en compilación de prueba.
- Build de prueba compilado y flasheado en el ESP32 (COM7, `huge_app`,
  `UploadSpeed=115200`).
- Se observó el recorte del buffer pendiente: `212 → 422 → 208` bytes, con
  `[BUFFER] Compactado: tramo confirmado eliminado`.
- Build de producción reflasheado sin el define: compacta desde 208 KB,
  MQTT conectado y telemetría válida.
- Sin pérdida ni duplicación de mediciones al reconectar.

---

## 6. Inicio de sesión y administración remota

**Objetivo:** poder administrar la estación desde la red local con usuario y
contraseña, sin exponer el sistema abierto.

**Estado (2026-12-04): verificado en vivo.**

Implementado:

- Botón **Ingresar** en la cabecera y modal de login.
- Contraseña hasheada con **PBKDF2-HMAC-SHA256** (600.000 iteraciones, sal
  aleatoria). Solo el hash se guarda en `backend/credentials.py`
  (gitignoreado); la contraseña original no se guarda.
- Sesión en memoria con token aleatorio, TTL 12 h, cookie `estacion_sesion`
  `HttpOnly` + `SameSite=Lax` + `path=/`; `Secure` configurable por
  `COOKIE_SECURE` (apagado para HTTP de LAN).
- Rol `admin` protegido por dependencia `requiere_admin`.
- Rate limiting: 5 fallos por usuario/IP o 10 por IP en 5 minutos → bloqueo
  15 minutos (respuesta `429` con `Retry-After`).
- Auditoría en memoria (300 eventos) y en `backend/logs/auditoria.log`
  (gitignoreado), visible en el panel.
- CORS cerrado a `CORS_ORIGENES` (localhost/127.0.0.1 por defecto). El
  dashboard usa mismo origen.
- Endpoints: `/api/v1/auth/sesion`, `/api/v1/auth/login`,
  `/api/v1/auth/logout`, `/api/v1/admin/sistema`, `/api/v1/admin/respaldos`
  (GET/POST), `/api/v1/admin/auditoria`.
- `/ws/sistema` exige sesión admin; si no hay sesión válida cierra con 1008.
- `/ws/clima` y las lecturas públicas siguen sin autenticación.

**Decisión tomada:** administración pensada para **red local por HTTP**. Para
publicarla en Internet hace falta HTTPS (reverse proxy/certificado), activar
`COOKIE_SECURE=True` y revisar superficie expuesta. No se publica a Internet
en esta versión.

**Verificación realizada:**

- Servicio `EstacionBackend` reiniciado con el código nuevo.
- Login correcto/incorrecto, cookie de sesión, logout, endpoints protegidos,
  panel de administración, respaldo manual y auditoría probados en vivo.
- Si se publica fuera de la LAN, corresponde generar una contraseña nueva y
  activar HTTPS/`COOKIE_SECURE`; `credentials.py` sigue sin versionarse.

---

## 7. Recursos del sistema en tiempo real

**Objetivo:** ver en el dashboard qué está consumiendo el equipo que corre
el backend.

**Estado (2026-12-04): verificado en vivo.**

Implementado:

- `psutil==7.2.2` en `backend/requirements.txt`.
- `backend/funciones/sistema.py`: CPU %, núcleos/carga, RAM usada/total/swap,
  disco usado/total/libre, I/O y red (tasas por intervalo), uptime del equipo,
  uptime/PID/CPU/RSS/hilos del proceso.
- Estado del proyecto: tamaño de `estacion_meteo.db`, cantidad de filas,
  cantidad/tamaño/último respaldo.
- Avisos configurables simples en el snapshot (`CPU >= 85%`, `RAM >= 90%`,
  `disco >= 90%`).
- `GET /api/v1/admin/sistema` y `WS /ws/sistema` (cada 3 s, autenticado).
- Panel en frontend con barras y listado de respaldos/auditoría.
- Acción manual de respaldo verificado (`POST /api/v1/admin/respaldos`).

**Verificación realizada:**

- `psutil` instalado en el Python global del servicio NSSM.
- `/api/v1/admin/sistema` y `/ws/sistema` responden autenticados y el panel
  muestra CPU, RAM, disco, red, uptime, estado de SQLite y respaldos.
- Respaldo manual verificado y auditoría visible en el panel.

---

## 8. Temperatura del chip y gráfico histórico

**Objetivo:** registrar y graficar la temperatura del chip.

**Estado (2026-12-04): verificado en vivo.**

Decisión tomada:

- **Fuente elegida: ESP32** (`temperatureRead()`), publicada como `t_chip` por
  MQTT. Es orientativa (±5 °C), sube con el Wi-Fi y **no** mide temperatura
  ambiente.
- **No** se usa temperatura del servidor/Windows para esta tarjeta.
- Se rotula claramente como “Temperatura del chip ESP32”.

Implementado:

- Firmware: `doc["t_chip"] = temperatureRead()` en `Test_MQTT_buffer.ino`.
- Backend: validación `-40..125 °C`, campo `t_chip` en `latest_data`,
  promedio por minuto, migración `mediciones.t_chip REAL`, inserción SQL
  (20 columnas) y exposición por REST/WS.
- Frontend: tarjeta `t_chip` con ayuda explicativa y mapeo de historial
  (`MAPA_HISTORIAL.t_chip = "t_chip"`).
- Docs: README, ARQUITECTURA y firmware README actualizados.

**Verificación realizada:**

- Firmware de producción flasheado en el ESP32 y publicando `t_chip`.
- Backend reiniciado; `/api/v1/actual` y `/ws/clima` exponen `t_chip` con
  valor real.
- La tarjeta grafica el histórico y la columna `mediciones.t_chip` se llena
  en SQLite.

---

## Otros pendientes menores

- Borrar `feature/tarjetas-graficos-tema` cuando se confirme que está
  mergeada.
- Evaluar mover `tests/` de `.git/info/exclude` a `.gitignore`, si se
  quiere que la regla viaje con el repositorio.
- Considerar endpoint de login con protección CSRF adicional si alguna vez se
  expone fuera de mismo origen/LAN (hoy el riesgo está acotado por CORS y
  uso en red local).