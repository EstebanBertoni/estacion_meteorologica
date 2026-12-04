# Pendientes — Estación Meteorológica IoT

Backlog vivo del proyecto. Actualizado el **2026-12-04** sobre `main`
(`5266277`) + cambios locales sin commitear (auth/admin, métricas, `t_chip`,
docs).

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

**Estado (2026-12-04):**

- El sketch acepta `BUFFER_COMPACTAR_BYTES_PRUEBA` para forzar un umbral bajo
  en compilación de prueba.
- Build de prueba compilado OK con `-DBUFFER_COMPACTAR_BYTES_PRUEBA=8192`
  (salida en `%TEMP%\opencode\fw_prueba`).
- Build de producción compilado OK (sin el define).
- **Bloqueado por hardware:** el upload por COM7 falló con
  `Wrong boot mode detected (0x13)!`. Hay que mantener **BOOT** apretado
  durante toda la subida.

**Cómo probar:**

1. Flashear el build de prueba (COM7, `huge_app`, `UploadSpeed=115200`)
   manteniendo BOOT durante toda la subida.
2. Abrir Monitor Serie a 115200 y confirmar `[FS] MODO PRUEBA: umbral de
   compactación forzado`.
3. Dejar sin broker/Wi-Fi o esperar a superar ~8 KB de tramo confirmado.
4. Confirmar `[BUFFER] Compactado: tramo confirmado eliminado`.
5. Confirmar que `estado` muestra pendiente acotado y no hay pérdida/duplicado
   al reconectar.
6. (Opcional) Reiniciar durante compactación y confirmar recuperación de
   `buffer.tmp`.
7. **Reflashear build de producción** sin el define.

**Criterio de aceptación:**

- Aparece `[BUFFER] Compactado: tramo confirmado eliminado`.
- `estado` muestra el pendiente acotado y el archivo no crece sin límite.
- No se pierden mediciones pendientes ni se duplican al reconectar.
- Un corte durante la compactación deja `buffer.tmp` y se recupera al
  arrancar (`[BUFFER] Recuperado buffer.tmp tras corte`).

---

## 6. Inicio de sesión y administración remota

**Objetivo:** poder administrar la estación desde la red local con usuario y
contraseña, sin exponer el sistema abierto.

**Estado (2026-12-04): implementado en código, pendiente verificación en vivo.**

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

**Pendiente para cerrar:**

- Reiniciar `EstacionBackend` (requiere PowerShell elevado/UAC).
- Probar login correcto/incorrecto, expiración de bloqueo, logout, cookie y
  panel real.
- Cambiar la contraseña temporal de desarrollo si se va a usar fuera de la
  máquina local de pruebas (generar hash nuevo; no commitear `credentials.py`).

---

## 7. Recursos del sistema en tiempo real

**Objetivo:** ver en el dashboard qué está consumiendo el equipo que corre
el backend.

**Estado (2026-12-04): implementado en código, pendiente verificación en vivo.**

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

**Pendiente para cerrar:**

- Verificar en vivo tras reiniciar el servicio.
- Confirmar que `psutil` esté instalado en el Python global del servicio NSSM
  (`pip install -r backend/requirements.txt` en ese entorno).

---

## 8. Temperatura del chip y gráfico histórico

**Objetivo:** registrar y graficar la temperatura del chip.

**Estado (2026-12-04): implementado en código, pendiente verificación en vivo.**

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

**Pendiente para cerrar:**

- Flashear firmware al ESP32 (bloqueado por modo boot; ver punto 5).
- Reiniciar backend para que cargue el código nuevo con `t_chip`.
- Confirmar que `/api/v1/actual` y `/ws/clima` traen `t_chip` con valor real.
- Confirmar que la tarjeta grafica histórico y que la columna se llena en
  SQLite.

---

## Otros pendientes menores

- Borrar `feature/tarjetas-graficos-tema` cuando se confirme que está
  mergeada.
- Evaluar mover `tests/` de `.git/info/exclude` a `.gitignore`, si se
  quiere que la regla viaje con el repositorio.
- Considerar endpoint de login con protección CSRF adicional si alguna vez se
  expone fuera de mismo origen/LAN (hoy el riesgo está acotado por CORS y
  uso en red local).