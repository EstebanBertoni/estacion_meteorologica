# Pendientes - Estación Meteorológica IoT

Backlog vivo del proyecto. Actualizado el **2026-12-31** sobre `main`
(`c8091e4`). Los puntos 5-8 están cerrados y verificados; siguen pendientes
despliegue/validación en servidor, mejoras UI/UX y backlog funcional.

## Resumen

| # | Pendiente | Tipo | Estado | Notas |
|---|---|---|---|---|
| 5 | Prueba real de compactación del buffer | Verificación | Verificado | Build de prueba flasheado; se observó recorte de pendientes (212→422→208). Producción reflasheada OK |
| 6 | Inicio de sesión y administración remota | Seguridad + UX | Verificado | Login, cookie, endpoints protegidos y panel funcionando en vivo |
| 7 | Recursos del sistema en tiempo real | Observabilidad | Verificado | `/api/v1/admin/sistema`, `/ws/sistema`, panel y respaldo manual funcionando |
| 8 | Temperatura del chip y gráfico histórico | Sensores + UI | Verificado | `t_chip` llega por MQTT, se guarda en SQLite y se muestra en dashboard |
| 9 | Prioridad SIGA: ventana de antigüedad a 12 h | Backend | Verificado | MAX_EDAD_DATO_S=12h en siga.py (commit 132221a); confirmar si se quiere bajar a 6 h |
| 10 | URL local en lugar de IP | UX/Red | Pendiente | Elegir nombre/alcance/resolución (`.local`, DNS router, hosts, proxy) |
| 11 | Ingesta de datos abiertos (fuentes públicas) | Datos | Pendiente | Definir endpoints concretos (SMN/INTA/CONAE/IGN) y módulos |
| 12 | Validación de confiabilidad de la estación | Calidad de datos | Pendiente | Depende de etapa 11; comparar local vs referencia |
| 13 | Dataset ML-ready | ML/Datos | Pendiente | Depende de 11 y 12; esquema normalizado + exportación |
| 14 | Mejoras UI/UX dashboard (plan aplicado) | Frontend | Mergeado, falta validar | Pull en Debian + Ctrl+F5; validar visual/funcional en navegador real |
| 15 | Operación 24/7 en Debian | Operación | En curso | Tailscale, login remoto, alarma/secador, fallback, backup Windows 7 |
| 16 | Imágenes y renders del proyecto | Documentación | Pendiente | Faltan fotos reales; IA falló por credencial; renders STL locales sin commitear |
| 17 | Solucionar ingreso al panel de administración | Seguridad + Operación | Pendiente de confirmar en Debian | Causa encontrada: hash PBKDF2 generado en base64 en vez de hex (`auth.py` espera hex); corregido en local, falta aplicar en Debian y probar login |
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

- Borrar `feature/tarjetas-graficos-tema` cuando se confirme que esté mergeada.
- Evaluar mover `tests/` de `.git/info/exclude` a `.gitignore`, si se quiere que la regla viaje con el repositorio.
- Considerar endpoint de login con protección CSRF adicional si alguna vez se expone fuera de mismo origen/LAN (hoy el riesgo está acotado por CORS y uso en red local).
- Flashear el ESP32 con el firmware actual (`Test_MQTT_buffer`) para que tome la red Wi-Fi configurada en `wifi_redes.h` (local, gitignoreado) y las credenciales MQTT vigentes; verificar conexión por monitor serie.
- Migrar el backend a una PC siempre encendida para no depender de esta notebook: evaluar la PC vieja (Atom N2600, 2 GB RAM, 298 GB disco) instalando Debian 13 amd64 mínimo (sin escritorio, con SSH) y ejecutar el backend como servicio + Tailscale. *(Debian ya instalado; falta cerrar validaciones operativas, ver sección 15.)*
- Definir respaldo de energía e Internet para operación 24/7:
  UPS monofásica 220 V (ej. 1500 VA / 900 W) en lugar ventilado para
  router/modem + backend + fuente del ESP32; evaluar autonomía real y
  opción de baterías LiFePO4. Tiempo de conmutación típico: line-interactive 2-6 ms (suficiente para router/ESP32/PC). Probar corte de luz (conmutación UPS) y,
  si se agrega, respaldo de Internet (4G/failover). Instalación eléctrica
  exterior/techo a cargo de electricista matriculado.
- Hacer `git pull` en Debian para traer `c8091e4` (fix UI/UX dashboard) y recargar con Ctrl+F5.
- Confirmar que `backend/credentials.py` no se versiona y que la sesión admin usa `COOKIE_SECURE=False` solo en HTTP local/Tailscale sin HTTPS.
---

## 9. Prioridad SIGA: ventana de antigüedad a 12 h

**Objetivo:** dar más prioridad al SIGA frente a Open-Meteo cuando el SIGA
publica con demora.

**Estado:** cambio aplicado localmente, **pendiente de commit/push/merge**.

- `backend/funciones/siga.py`: `MAX_EDAD_DATO_S` de 2 h → 12 h.
- `README.md` y `docs/ARQUITECTURA.md`: texto actualizado.
- Trade-off: acepta datos SIGA más viejos (pero reales) antes de caer al modelo.

**Falta:** confirmar valor definitivo (6 h o 12 h) y commitear.

---

## 10. URL local en lugar de IP

**Objetivo:** acceder al dashboard por una URL local (ej. `http://estacion.local`)
en vez de una IP, manteniéndose en red local.

**Estado:** pendiente de definir enfoque.

Opciones a elegir:
- Nombre de host del PC (`http://NOMBRE-PC:8000`), sin cambios.
- mDNS `.local` (requiere soporte/Bonjour en Windows).
- Nombre fijo en `hosts` de clientes o DNS del router.
- Proxy local en puerto 80 (Caddy/nginx) para quitar el `:8000`.

**Falta:** elegir nombre, alcance (solo esta PC / LAN) y opción de resolución.

Nota de acceso remoto (Tailscale): para operación desatendida activar
“Run at startup”, desactivar expiración de clave de la PC en el admin
console y no usar la PC como Exit Node. Si se quiere HTTPS/candado,
habilitar MagicDNS+HTTPS y usar `tailscale serve` o `tailscale cert`
con uvicorn; al usar HTTPS poner `COOKIE_SECURE=True` en
`backend/credentials.py`.

---

## 11. Ingesta de datos abiertos (fuentes públicas)

**Objetivo:** leer datos de organismos públicos (sin permisos, uso legal) para
validar la estación y preparar un dataset para ML/red neuronal.

**Fuentes objetivo:** SMN datos abiertos, INTA/SIGA, CONAE Geoportal, IGN.

**Estado:** planificación.

- Definir fuente/URL concreta por organismo (preferir API/CSV/JSON antes que
  `pandas.read_html()`; `read_html` solo para tablas HTML estables sin API).
- Módulos por fuente en `backend/funciones/` (ej. `smn.py`, `conae.py`); SIGA ya existe.
- Normalizar unidades/nombres (`°C`, `%`, `hPa`, `mm`, `m/s`, `W/m²`) y zona horaria.
- Registrar cada ingesta en la bitácora (éxito, valores, error, antigüedad).
- Respetar licencias/términos y no scrapear donde haya API abierta.

**Falta:** elegir endpoints/archivos concretos y variables iniciales.

---

## 12. Validación de confiabilidad de la estación (dashboard + métricas)

**Objetivo:** verificar que los datos de la estación son fiables comparándolos
con referencias oficiales.

**Estado:** pendiente (depende de la etapa 11).

Datos de referencia por sensor:
- Temp/humedad/presión: SIGA/SMN estación cercana (sesgo, deriva, saturación).
- Lluvia: acumulado SIGA/SMN (conteo/plausibilidad).
- Viento: SMN/Open-Meteo como referencia externa (la estación local aún no mide).
- Luz: radiación/nubosidad (coherencia día/noche; unidades distintas).

Métricas por ventana: error, MAE/RMSE, sesgo, correlación, % disponibilidad.

Web:
- Tarjeta “Validación” (local vs referencia + delta + antigüedad).
- Indicador de confianza por sensor (verde/ámbar/rojo).
- Gráfico comparativo histórico.

---

## 13. Dataset ML-ready (preparación para red neuronal)

**Objetivo:** almacenar datos normalizados para entrenar/evaluar modelos futuros.

**Estado:** pendiente (depende de 11 y 12).

- Tabla de observaciones externas: `fuente, estacion_fuente, ts_observacion,
  ts_ingesta, variable, valor, unidad, lat, lon, calidad, raw_json`.
- Clave natural para no duplicar: `(fuente, estacion_fuente, ts_observacion, variable)`.
- Conservar crudo + normalizado (sin pisar) para auditoría/reentrenamiento.
- Vista/exportación (CSV/Parquet) con features por timestamp: lecturas locales,
  referencias, deltas, hora/día/estación del año, banderas de calidad.
- Evitar leakage: solo features disponibles al momento de la predicción.
- Base técnica: pandas + requests + SQLite; agregar xarray/rasterio recién para
  ráster satelital (CONAE/GOES) cuando haga falta.


---

## 14. Mejoras UI/UX del dashboard (aplicado en código, pendiente de validación)

**Objetivo:** aplicar el plan UI/UX al dashboard (menos ruido, más claridad,
visualizaciones útiles y evidencia defendible).

**Estado:** implementado y mergeado en `main` (`de1635f` + fixes `c8051b0`, `c8091e4`),
**pendiente de validación real** en navegador/servidor.

Implementado en frontend:
- Hero de resumen + tabs (Resumen/Atmósfera/Viento y lluvia/Día/Sistema).
- Altitud movida al header (90 m s. n. m., fija) y quitada como tarjeta.
- Badges de procedencia visibles (`LOCAL` / `MODELO` / `SIGA` / `FALLBACK`).
- Brújula de viento, arco solar, fase lunar, medidores de zona (VPD/sensación térmica), barras RSSI.
- Comparador ΔT DHT22/BMP180 y tendencia barométrica ΔP 3 h.
- Exportación CSV (general y por variable seleccionada).
- Tooltip/crosshair en gráfico; sin líneas planas falsas en variables sin histórico.
- Huevos de pascua ocultados/quitados del frontend en esta etapa.

**Falta / pendiente:**
- Hacer `git pull` en Debian y recargar con **Ctrl+F5** para confirmar que cargue el fix (`c8091e4`).
- Validar en navegador real: carga de datos por WS, botón **Ingresar**, hero/tabs, badges, brújula, arco solar, luna, medidores, ΔT/ΔP 3 h, export CSV, tooltip del gráfico.
- (Nuevo) Dashboard consulta /health al cargar y muestra estado de estación/recuperación/fallback en el hero.
- (Nuevo) Login muestra mensaje claro cuando no puede conectar con el backend (URL/IP/servicio).
- Validar layout móvil/desktop y tema claro/oscuro con el nuevo header/hero.
- Confirmar que ΔP 3 h aparece cuando hay histórico suficiente (depende de muestras en DB/historial).
- Revisar/limpiar CSS de overrides UI/UX (está funcional pero desprolijo).
- Mapear el PDF `Plan de Mejoras UI_UX - Estación Meteorológica IoT.pdf` número por número y marcar qué ítems del plan quedaron fuera.
- Revisar textos/acentos mojibake heredados en `frontend/app.js`/`frontend/index.html` (no romper funcionalidad).

---

## 15. Operación 24/7 en Debian (pendientes de campo)

**Estado:** servidor Debian 13 operativo; quedan validaciones de acceso y robustez.

- Confirmar Tailscale en Debian (`tailscale status`, `sudo tailscale up`, `tailscale ip -4`), dejarlo al arranque y desactivar expiración de clave.
- Confirmar acceso remoto por Tailscale tras `git pull` del fix frontend.
- Diagnosticar por qué falla el login admin desde otra PC ("usuario o contraseña incorrecta"): ver verificación específica en sección 17 (hash base64 vs hex, `credentials.py` de Debian, bloqueo, cookie).
- Reproducir y diagnosticar "al provocar la alarma con secador de pelo se queda colgado": revisar consola navegador (F12), `/health`, bitácora, CPU/RAM del servicio y comportamiento WS/sonido.
- Revisar bitácora si reaparece fallback a Open-Meteo con estación activa (causa no confirmada).
- Confirmar backup automático SQLite en Debian y probar restauración/lectura de backup.
- Confirmar que la copia de seguridad de Windows 7 en `D:\Netbook Gobierno NOVATECH` terminó antes de reutilizar/retirar la PC vieja.

---

## 16. Imágenes y renders del proyecto

**Estado:** pendiente.

- La generación de imágenes IA falló por credencial inválida (`Invalid credential`).
- Faltan imágenes/fotos de referencia reales del proyecto (hardware instalado, tablero, ubicación, etc.).
- Existen previews PNG generados localmente desde STL en `hardware/mecanica/renders/` (sin commitear). Decidir si se versionan o se dejan fuera.
- Cuando haya credencial/fotos, generar imágenes del proyecto y documentación visual.

---

## 17. Solucionar ingreso al panel de administración

**Objetivo:** poder entrar al panel de administración (`admin`) desde el
dashboard servido por Debian por Tailscale/LAN y consultar auditoría y
respaldos.

**Estado:** causa principal identificada y corregida en local; **falta
confirmar en Debian**.

**Causa raíz verificada:**
- Se generó `ADMIN_PASSWORD_HASH` con sal/digesto en **base64**, pero
  `backend/funciones/auth.py` (`hash_password` / `verificar_password`)
  espera **hex**: `pbkdf2_sha256$600000$<sal_hex>$<hash_hex>`.
- Resultado: el backend devolvía `401 Usuario o contraseña incorrectos`
  incluso con la contraseña correcta.
- Corregido en local `backend/credentials.py` usando `hash_password()` y
  verificado con `credenciales_validas("admin", ...)` → `True`.

**Pendiente para cerrar:**
- Actualizar `ADMIN_PASSWORD_HASH` en
  `/home/esteban/estacion_meteorologica/backend/credentials.py` de Debian
  con el hash hex vigente y reiniciar `estacion-meteo.service`.
- Si no existe `credentials.py` en Debian (solo `credentials.py.example`),
  crearlo con MQTT + admin (no lo crea `git pull` porque está en
  `.gitignore`).
- Probar login con `admin` / contraseña vigente desde otra PC por
  Tailscale (`http://100.102.139.96:8000`), verificar `/health` y revisar
  `backend/logs/auditoria.log` (`login_ok`).
- Confirmar `COOKIE_SECURE=False` en HTTP LAN/Tailscale sin HTTPS; si hay
  bloqueo por intentos fallidos (`429`), esperar el `Retry-After`.
- Resuelto: descarga directa desde el panel admin (solo con sesión) de los
  respaldos `.db` y de `bitacora_estacion.txt`, `auditoria.log` y
  `backend.log` vía `/api/v1/admin/descargar/{tipo}`; falta validar en
  Debian tras `git pull`.
