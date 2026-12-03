# Pendientes — Estación Meteorológica IoT

Backlog vivo del proyecto. Actualizado el **2026-12-03** sobre `main`
(`8f4e452`). El orden es una recomendación, no una obligación.

## Resumen

| # | Pendiente | Tipo | Esfuerzo | Depende de |
|---|---|---|---|---|
| 5 | Prueba real de compactación del buffer | Verificación | Medio | — |
| 6 | Inicio de sesión y administración remota | Seguridad + UX | Alto | — |
| 7 | Recursos del sistema en tiempo real | Observabilidad | Medio | 6 (si se expone) |
| 8 | Temperatura del chip y gráfico histórico | Sensores + UI | Medio | 6 (si se expone) |

---

## 5. Prueba real de compactación del buffer

**Objetivo:** confirmar en hardware que la compactación funciona al superar
el umbral calculado (208 KB en la partición `huge_app`).

**Cómo probar:** dejar la estación sin broker (o sin Wi-Fi) hasta que el
tramo confirmado supere 208 KB, o bajar `bufferCompactarBytes` temporalmente
en una compilación de prueba.

**Criterio de aceptación:**

- Aparece `[BUFFER] Compactado: tramo confirmado eliminado`.
- `estado` muestra el pendiente acotado y el archivo no crece sin límite.
- No se pierden mediciones pendientes ni se duplican al reconectar.
- Un corte durante la compactación deja `buffer.tmp` y se recupera al
  arrancar (`[BUFFER] Recuperado buffer.tmp tras corte`).

---

## 6. Inicio de sesión y administración remota

**Objetivo:** poder administrar la estación desde fuera de la LAN con
usuario y contraseña, sin exponer el sistema abierto a Internet.

**Alcance mínimo:**

- Pantalla/botón de **Ingresar** con usuario y contraseña.
- Contraseñas hasheadas (argon2 o bcrypt) fuera del repositorio; sesión con
  cookie `HttpOnly` + `Secure` + `SameSite` o token con expiración.
- Roles: `viewer` (solo lectura) y `admin` (administración).
- Proteger las acciones sensibles:
  - configuración MQTT y umbrales de alerta;
  - reinicio/reconexión del backend y del ESP32;
  - gestión de respaldos (listar, descargar, restaurar);
  - comandos al ESP32 (portal `config`, `estado`, `mqtt`).
- Rate limiting y bloqueo temporal por intentos fallidos.
- Cerrar CORS `*`, restringir orígenes y exigir HTTPS si se publica fuera
  de la red local.
- Registro de auditoría: quién hizo qué y cuándo.

**Estado actual:** HTTP y WebSocket no tienen autenticación y CORS es `*`.
La gestión remota **no debe exponerse** hasta completar este punto.

**Decisión pendiente:** ¿administración solo desde la LAN o publicada en
Internet? Si es lo segundo, sumar HTTPS (reverse proxy o certificado),
protección de fuerza bruta y revisión de la superficie expuesta.

---

## 7. Recursos del sistema en tiempo real

**Objetivo:** ver en el dashboard qué está consumiendo el equipo que corre
el backend.

**Alcance:**

- Métricas con `psutil`: CPU %, memoria usada/total, disco, red, uptime y
  carga promedio.
- `GET /api/v1/sistema` para una foto y un canal en vivo
  (`/ws/sistema` o ampliar `/ws/clima`) cada 2–5 s.
- Panel con barras/sparklines y aviso cuando se superan umbrales
  configurables (por ejemplo CPU > 85 % durante 1 min).
- Incluir salud del proyecto: tamaño de `estacion_meteo.db`, última copia
  de respaldo y estado del servicio.
- Si se accede en remoto, requiere la autenticación del punto 6.

**Nota:** `psutil` no requiere privilegios para CPU/RAM/disco. La
temperatura del equipo es aparte (punto 8) y en Windows no siempre está
disponible.

---

## 8. Temperatura del chip y gráfico histórico

**Objetivo:** registrar y graficar la temperatura del chip, igual que las
demás variables.

**Decisión pendiente — fuente de la medición:**

| Opción | Fuente | Ventajas | Limitaciones |
|---|---|---|---|
| Servidor | CPU del equipo del backend vía WMI (`MSAcpi_ThermalZoneTemperature`) o LibreHardwareMonitor | No toca el firmware | En Windows suele faltar o requerir permisos; no todos los equipos exponen el sensor |
| ESP32 | Sensor interno (`temperatureRead()`), publicado como `t_chip` por MQTT | Directo del dispositivo; fácil de graficar | Es orientativo (±5 °C), se calienta con Wi-Fi y no mide el ambiente |

**Alcance si se elige el ESP32:**

1. Leer `temperatureRead()` en el firmware y publicar `t_chip` en el JSON.
2. Validar el rango en `backend/funciones/validacion` (o equivalente).
3. Migración `ALTER TABLE mediciones ADD COLUMN t_chip REAL`.
4. Agregar la tarjeta `Temperatura del chip` y su gráfico histórico.
5. Documentar en el contrato MQTT y en `firmware/README.md`.

**Alcance si se elige el servidor:** endpoint de sistema (punto 7) y
gráfico en memoria o tabla propia; evitar mezclarlo con `mediciones`
meteorológicas.

**Recomendación:** medir ambas por separado y rotular claramente
“servidor” vs “ESP32”, para no confundir la temperatura del chip con la
temperatura ambiente.

---

## Otros pendientes menores

- Borrar `feature/tarjetas-graficos-tema` cuando se confirme que está
  mergeada (no estaba incluida en la limpieza anterior).
- Evaluar mover `tests/` de `.git/info/exclude` a `.gitignore`, si se
  quiere que la regla viaje con el repositorio.
