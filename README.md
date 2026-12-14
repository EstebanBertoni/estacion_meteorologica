# Estación Meteorológica IoT

Backend FastAPI, dashboard en tiempo real, alertas y registro histórico de una
estación meteorológica de bajo costo. Los sensores envían telemetría por MQTT;
el backend la valida, la enriquece con el modelo de Open-Meteo, la persiste en
SQLite y la difunde a los navegadores por WebSocket.

## Estado actual del proyecto

- `origin/main` ya incluye todo el trabajo de `Pagina_Web` (PR #1, merge
  `a0c17ff`). Lo que se describe en este README es ese código unificado.
- `Pagina_Web` sigue siendo la rama de desarrollo y contiene los últimos
  cambios (al escribir esto, `4b00a20`: agregados diarios y corrección del
  WebSocket).
- La rama histórica V1.0 se renombró a `legacy/Estacion_Meteorologica_V1.0`
  en el remoto (`c72881b`).

## Repositorios relacionados

| Repositorio | Contenido |
|---|---|
| [`estacion_meteorologica`](https://github.com/EstebanBertoni/estacion_meteorologica) | Backend, dashboard, firmware e inventario (este repositorio). |
| [`estacion_meteorologica_datos`](https://github.com/EstebanBertoni/estacion_meteorologica_datos) | Dataset congelado `datos.csv` y su documentación de calidad. |

## Arquitectura general

```mermaid
flowchart LR
    BMP["BMP180 I2C"] --> NANO["Arduino Nano<br/>validación de rangos"]
    DHT["DHT22 GPIO 2"] --> NANO
    BH["BH1750 I2C<br/>lux orientativo"] --> NANO
    NANO -->|"UART 9600 · JSON por línea"| ESP["ESP32<br/>RSSI · NTP · buffer LittleFS<br/>portal cautivo"]
    ESP -->|"MQTT 1883/8883 TLS<br/>estacion/telemetria"| BROKER[("Broker MQTT<br/>en la nube")]
    BROKER --> API["FastAPI<br/>backend/main.py"]
    OM["Open-Meteo<br/>salida de modelo"] -->|"viento, lluvia, fallback"| API
    API --> QUEUE["asyncio.Queue"]
    QUEUE --> DB[("SQLite<br/>estacion_meteo.db")]
    API --> WS["WebSocket /ws/clima"]
    API --> REST["REST /api/v1/*"]
    WS --> UI["Dashboard<br/>frontend/"]
    REST --> UI
    API --> AL["Alertas<br/>log + sonido + campo 'alertas'"]
```

La procedencia es explícita en todo el pipeline: la temperatura, humedad y
presión locales se marcan `fuente_sensores = "estacion"`; el viento y la lluvia
vienen del modelo y viajan con `fuente_viento` / `fuente_lluvia =
"open-meteo (modelo)"`. Ver [docs/ARQUITECTURA.md](docs/ARQUITECTURA.md).

## Requisitos

- Python 3.12 (probado en Windows).
- Broker MQTT accesible desde la estación y desde el backend: puede ser
  Mosquitto local o un broker en la nube (recomendado para mover la
  estación entre redes).
- Dependencias Python: las de [`backend/requirements.txt`](backend/requirements.txt).
- Firmware: Arduino IDE con las librerías detalladas en
  [`firmware/README.md`](firmware/README.md).

## Instalación y ejecución

```powershell
git clone https://github.com/EstebanBertoni/estacion_meteorologica.git
cd estacion_meteorologica\backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### Credenciales (no versionadas)

- Backend: copiar `backend/credentials.py.example` a `backend/credentials.py`
  y completar `MQTT_HOST`, `MQTT_PORT`, `MQTT_TLS`, `MQTT_USER` y
  `MQTT_PASS`. Deben coincidir con la configuración del ESP32.
  Para un broker en la nube con EMQX Serverless, seguir
  [`docs/MQTT_NUBE.md`](docs/MQTT_NUBE.md). El host de este proyecto es
  `f0f06e6f.ala.us-east-1.emqxsl.com`, puerto `8883`, TLS activado y
  usuario `estacion-meteo`. La contraseña se carga solo en el archivo local
  y en el portal del ESP32.

  Si el archivo no existe, el backend usa `127.0.0.1:1883` sin TLS ni
  credenciales. Un broker con `allow_anonymous false` lo rechaza y el log
  lo indica con `AUTENTICACIÓN RECHAZADA`.

- Firmware: **no hace falta `credentials.h`**. Al arrancar, el ESP32 levanta
  el portal cautivo `EstacionMeteo-Config` para cargar Wi-Fi y MQTT. Para
  reabrirlo, enviar `config` por el Monitor Serie (115200 baud). Ver
  [`firmware/README.md`](firmware/README.md).

- Administrador web: en `backend/credentials.py` definir `ADMIN_USUARIO` y
  `ADMIN_PASSWORD_HASH`. La contraseña **no se guarda en claro**: generar el
  hash con
  `python -c "from funciones.auth import hash_password; print(hash_password('TU_CLAVE'))"`
  desde `backend/`. Si faltan esos valores, el login responde `503` y el resto
  del dashboard sigue funcionando.

`credentials.py`, `credentials.h`, `ca_cert.h`, `wifi_redes.h` y `backend/logs/`
están en `.gitignore`.

### Levantar el backend

Ejecutar **desde `backend/`**, porque los archivos estáticos se montan como
`../frontend`:

```powershell
python -m uvicorn main:app --host 127.0.0.1 --port 8000
```

Abrir <http://127.0.0.1:8000>. El dashboard muestra `--` hasta que llega la
primera medición (el estado inicial es `None`, no `0`).

En Windows el servicio `EstacionBackend` (NSSM) corre en el puerto 8000; para
recargarlo hace falta un PowerShell como Administrador:

```powershell
Restart-Service EstacionBackend
```

### Probar sin hardware

```powershell
mosquitto_pub -h HOST_DEL_BROKER -p PUERTO -u USUARIO -P PASSWORD `
  -t "estacion/telemetria" `
  -m '{"t_dht":25.5,"humedad":60,"t_bmp":25.0,"presion":1010,"rssi":-55,"ts_epoch":1795836790}'
```

## Configuración

El broker se configura en `backend/credentials.py` (no versionado). La guía
para usar EMQX Serverless está en [`docs/MQTT_NUBE.md`](docs/MQTT_NUBE.md).
Las demás constantes están al inicio de `backend/main.py`:

| Constante | Valor | Uso |
|---|---|---|
| `MQTT_HOST` / `MQTT_PORT` / `MQTT_TLS` | `credentials.py` | Host, puerto y TLS del broker (local o nube). |
| `MQTT_TOPIC` | `estacion/telemetria` | Tópico suscripto. |
| `ALTURA_M` | `90.0` | Altura de referencia para derivadas. |
| `LATITUD_ESTACION` / `LONGITUD_ESTACION` | `-31.2262` / `-61.4903` | Punto de interpolación de Open-Meteo (Rafaela, Santa Fe). |
| `INTERVALO_REFERENCIA_S` | `900` | Consulta al modelo. |
| `INTERVALO_AGREGADOS_S` | `15` | Recálculo de agregados diarios. |
| `FALLBACK_SENSOR_S` | `60.0` | Tiempo sin telemetría válida antes de activar el respaldo. |
| `FALLBACK_CHEQUEO_S` | `10.0` | Frecuencia con que se chequea el silencio MQTT. |
| `FALLO_CONSULTA_S` | `3600` | Consulta al respaldo (SIGA → Open-Meteo) mientras no hay estación: 1 hora. |
| `RECUPERACION_CHEQUEO_S` | `900` | Control de estabilidad tras reconectar: cada 15 minutos. |
| `RECUPERACION_DURACION_S` | `7200` | Ventana de estabilización antes de volver al tiempo real: 2 horas. |
| `BITACORA_RUTA` | `backend/logs/bitacora_estacion.txt` | Bitácora en texto plano de todo lo que hace la estación. |
| `INTERVALO_RECONEXION_MQTT` | `5` | Reintento de conexión al broker. |
| `INTERVALO_RESPALDO_S` | `21600` | Cada cuánto se copia la base (6 h). |
| `RESPALDOS_A_RETENER` | `8` | Copias que se conservan en `backend/backups/`. |
| `INTERVALO_SISTEMA_S` | `3.0` | Cadencia del WebSocket de recursos (`/ws/sistema`). |
| `SESSION_TTL_S` | `43200` | Duración de la sesión de administrador (12 h, en `credentials.py`). |
| `COOKIE_SECURE` | `False` | Activar solo al publicar el backend por HTTPS. |
| `CORS_ORIGENES` | locales | Orígenes permitidos; el dashboard usa el mismo origen. |

## Contrato MQTT

| Campo | Alias aceptado | Rango válido | Unidad |
|---|---|---|---|
| `t_dht` | `temp_dht` | −50 … 60 | °C |
| `humedad` | `hum` | 0 … 100 | % HR |
| `t_bmp` | `temp_bmp` | −50 … 60 | °C |
| `presion` | `press` | 300 … 1100 | hPa |
| `rssi` | — | entero | dBm |
| `lux` | — | 0 … 65535 | lx |
| `t_chip` | — | −40 … 125 | °C (sensor interno ESP32) |
| `ts_epoch` | — | ≥ 1.700.000.000 | s UTC |

El firmware además publica `ip_esp32`, `red_ssid`, `bmp_ok` y `dht_ok`;
esos metadatos no se persisten. `ts_epoch` se convierte a `ts_adquisicion`
solo si es razonablemente reciente; si no, se guarda `NULL`, nunca una hora
falsa. `t_chip` es la lectura de `temperatureRead()` del propio ESP32: es
orientativa (±5 °C), sube con el Wi-Fi y **no** es temperatura ambiente.

## Procedencia, modelo y fallback

- **Open-Meteo es modelo, no medición instrumental.** Aporta viento
  (`vel_viento`, `raf_viento`, `viento_direccion`), lluvia (`lluvia_mm_h`),
  probabilidad horaria (`prob_lluvia`) y, como último recurso, los valores
  de respaldo.
- Cada valor viaja con `fuente_viento` / `fuente_lluvia` explícita:
  `"open-meteo (modelo)"` para el modelo y `"SIGA-INTA (EEA Rafaela)"` para
  la lluvia cuando el respaldo usa el SIGA. La referencia del modelo se
  guarda en `referencia_openmeteo`, tabla separada de `mediciones`.
- **Jerarquía de respaldo** cuando la estación física no entrega
  telemetría válida durante 60 s:
  1. **Estación física** (MQTT en vivo), siempre primero.
  2. **SIGA-INTA**, estación automática **Rafaela - EEA Rafaela**
     (`A872862`, localidad Rafaela, provincia Santa Fe, latitud
     `-31,1999`, longitud `-61,5001`). Aporta temperatura, humedad y
     precipitación; no publica viento ni presión para esta estación.
  3. **Open-Meteo**, solo si el SIGA no responde o su último registro
     tiene más de 12 h.
- Mientras la estación está caída, la consulta al respaldo se hace **cada
  1 hora** (`FALLO_CONSULTA_S`). El silencio MQTT se chequea cada 10 s
  (`FALLBACK_CHEQUEO_S`) para detectar la caída sin demora.
- Los datos del SIGA se marcan `fuente_sensores = "SIGA-INTA (fallback)"`
  y los de Open-Meteo `fuente_sensores = "open-meteo (fallback)"`. El
  viento del modelo se conserva con su propia procedencia porque el SIGA
  de Rafaela no mide viento.
- **Al volver la estación** se abre una ventana de estabilización:
  controles cada 15 min (`RECUPERACION_CHEQUEO_S`) durante 2 h
  (`RECUPERACION_DURACION_S`). Si no hay interrupciones en ese lapso, se
  vuelve al tiempo real; si se corta, se reinicia la espera y se retoma la
  consulta horaria al respaldo.
- Los registros de respaldo entran al mismo pipeline y se persisten en
  `mediciones`, pero son identificables por su procedencia y no se mezclan
  con los agregados de la estación (`consultar_datos.py` los excluye).

Implementación: `backend/funciones/siga.py` (API pública del SIGA, sin
scraping ni Playwright) y `tarea_fallback_sensores()` en
`backend/main.py`.

### Bitácora en texto plano

Todo lo que hace la estación se registra en:

```
backend/logs/bitacora_estacion.txt
```

El archivo usa UTF-8, una línea por evento y rota a `.1` al superar 2 MB.
La carpeta `logs/` está en `.gitignore`. Se registran, entre otros:

- inicio y detención del backend, y conexión/desconexión con el broker;
- primera telemetría y pérdida de la estación física;
- cada consulta al SIGA y a Open-Meteo, con valores, procedencia y error;
- cada publicación de respaldo en el dashboard y la base;
- reconexión, controles cada 15 min, interrupciones y vuelta al tiempo real.

Ejemplo de línea:

```
2026-12-13 23:15:02 [SIGA] OK · A872862 · temp 20.7 °C · hum 99 % · lluvia 0.0 mm · obs 2026-12-13T22:40:00+00:00
```

## Alertas

Umbrales definidos en `backend/funciones/alerta.py`:

| Magnitud | Umbral |
|---|---|
| Temperatura DHT22 | 42 °C |
| Viento (modelo) | 60 km/h |
| Lluvia (modelo) | 50 mm |

`evaluar_alertas()` es pura y devuelve mensajes; `activar_sonido()` reproduce
la alarma en un hilo aparte con **cooldown de 60 s** (archivo MP3 incluido, con
beep del sistema como respaldo). Los mensajes activos se exponen en el campo
`alertas` del WebSocket y se registran en el log.

El dashboard muestra esos mismos mensajes en un **banner accesible**
(`role="alert"`, `aria-live="assertive"`) sobre las tarjetas. Se puede cerrar
con la ×; si la lista cambia, vuelve a aparecer. Cuando no hay alertas, el
banner se oculta por completo.

## Agregados diarios

`tarea_agregados()` recalcula cada 15 s, sobre el día local (UTC-3):

| Campo | Origen |
|---|---|
| `temp_min`, `temp_max`, `hum_min`, `hum_max`, `Max_viento` | `mediciones` del día. |
| `prom_temp`, `prom_hum` | Media móvil de la última hora. |
| `acum_lluvia` (alias `acum_viento`) | Suma horaria del modelo en `referencia_openmeteo`. |
| `prob_lluvia` | Máxima probabilidad horaria del modelo para hoy. |

Se reinyectan en `latest_data` cada vez que llega MQTT o una referencia nueva,
para que no desaparezcan del dashboard.

## Estado en memoria y magnitudes derivadas

`latest_data` contiene telemetría, derivadas (`altitud`, `punto_rocio`,
`sensacion_termica`, `humedad_absoluta`, `vpd`, `bulbo_humedo`, `base_nubes`,
`presion_mar`, `densidad_aire`), `t_chip` (sensor interno del ESP32),
viento/lluvia del modelo, agregados, `alertas`, los campos del grupo
**Día/Conexión** y los campos de procedencia.

La altura barométrica es una **estimación** con presión de referencia fija,
no una medición: no debe interpretarse como altura real.

## Grupo «Día» y «Conexión»

Estos campos se calculan en el backend y se incluyen en `/api/v1/actual` y en
cada mensaje de `/ws/clima`. No se persisten en SQLite: son estado derivado.

| Campo | Origen | Cálculo |
|---|---|---|
| `dia` | Open-Meteo (modelo) | `daily.sunrise` convertido a hora local (`America/Argentina/Buenos_Aires`). |
| `noche` | Open-Meteo (modelo) | `daily.sunset` convertido a hora local. |
| `lunar` | Cálculo local | Fase aproximada con el ciclo sinódico (29,530588853 días). |
| `h_solar` | Cálculo local | Hora solar aproximada según longitud de la estación y ecuación del tiempo. |
| `med-solar` | Cálculo local | Mediodía solar local aproximado. |
| `servidor` | Backend | Minutos de uptime del proceso (desde su último arranque). |
| `calidad` | Estación | Etiqueta derivada del RSSI (`Excelente`, `Buena`, `Regular`, `Débil`, `Muy débil`); en fallback queda vacía porque no hay RSSI local. |

La salida y la puesta del sol son **modelo**, no una medición instrumental.
`h_solar` y `med-solar` son cálculos astronómicos locales y no deben
interpretarse como una medición de irradiancia.

## Estado de conexión y aviso L.O.S

El dashboard traduce el enlace con el backend a cuatro estados visibles en
la cabecera:

| Estado | Significado |
|---|---|
| `ONLINE` | WebSocket abierto y datos frescos (últimos 30 s). |
| `DATOS DESACTUALIZADOS` | WebSocket abierto, pero sin mediciones nuevas por más de 30 s. |
| `OFFLINE` | WebSocket cerrado; se reintenta la conexión cada 3 s. |
| `ERROR` | Falla del enlace antes de que se cierre. |

Cuando el estado no es `ONLINE`, aparece un aviso flotante **L.O.S** (*Loss
of Signal*): rojo para `OFFLINE`/`ERROR` y ámbar para datos desactualizados.
El aviso no bloquea la interacción y respeta `prefers-reduced-motion` (queda
estático, sin ondas, latido ni parpadeo). Es solo visual: no altera los datos
ni sus etiquetas de procedencia.

## API HTTP y WebSocket

| Endpoint | Descripción |
|---|---|
| `GET /` | Dashboard (`frontend/index.html`). |
| `GET /health` | Estado para el monitor del servicio: MQTT, última medición, alertas, fallback. |
| `GET /api/v1/actual` | Estado completo `latest_data`. |
| `GET /api/v1/historial?limite=100` | Últimas N mediciones (1 … 1000), más recientes primero. |
| `GET /api/v1/referencia` | Última observación de Open-Meteo o `{"estado":"SIN_DATOS"}`. |
| `WS /ws/clima` | Envía el estado al conectarse y una copia actualizada en cada cambio. Público. |
| `GET /api/v1/auth/sesion` | Estado público de la sesión (autenticado sí/no y vencimiento). |
| `POST /api/v1/auth/login` | Valida usuario/contraseña, aplica rate limit y crea la cookie `HttpOnly`. |
| `POST /api/v1/auth/logout` | Cierra la sesión y borra la cookie. |
| `GET /api/v1/admin/sistema` | Snapshot de CPU, RAM, disco, red, uptime, proceso y base. **Solo admin.** |
| `GET /api/v1/admin/respaldos` | Lista las copias disponibles. **Solo admin.** |
| `POST /api/v1/admin/respaldos` | Crea y verifica una copia manual. **Solo admin.** |
| `GET /api/v1/admin/auditoria` | Últimos eventos de login y administración. **Solo admin.** |
| `WS /ws/sistema` | Recursos del equipo cada 3 s, autenticado con la cookie de sesión. |

Ejemplo de `/health`:

```json
{
  "estado": "ok",
  "mqtt": "conectado",
  "ultima_medicion": "2026-11-28T04:19:06+00:00",
  "alertas_activas": 0,
  "fuente_sensores": "estacion",
  "usando_fallback": false,
  "estado_estacion": "en_linea",
  "recuperacion_restante_s": null,
  "respaldo": {
    "cuando": "2026-11-28T07:00:20+00:00",
    "archivo": "estacion_meteo_20261128_070020_123456Z.db",
    "bytes": 3387392,
    "filas": 14502,
    "verificacion": "ok",
    "ok": true,
    "error": null
  }
}
```

## Persistencia

`init_db()` crea/migra dos tablas:

- **`mediciones`**: una fila promediada por minuto y por fuente (no una por
  mensaje). Guarda `ts_adquisicion`, `fecha_hora` (recepción o inicio del
  minuto cerrado), sensores (incluido `lux` y `t_chip`), RSSI, derivadas,
  viento/lluvia del modelo y `fuente_sensores`. Los valores ausentes se
  guardan como `NULL`. Tiene índice por `fecha_hora`.
- **`referencia_openmeteo`**: histórico canónico del modelo, con índice
  único por `fecha_observacion` (reconsultar no duplica filas). Incluye
  `lluvia_mm_h` y `prob_lluvia`.

Las migraciones `ALTER TABLE` son automáticas para bases preexistentes.

### Respaldo automático

`tarea_respaldo()` copia la base cada **6 horas** a `backend/backups/` usando
`sqlite3.Connection.backup`: es una copia transaccional, consistente aunque el
backend siga escribiendo (no se debe copiar el `.db` a mano). Cada copia se
verifica con `PRAGMA integrity_check`; si no pasa, se descarta. Se conservan
las últimas **8** copias (~2 días) y el resultado se expone en `/health` como
`respaldo`.

- Formato: `estacion_meteo_AAAAMMDD_HHMMSS_microZ.db`.
- La carpeta está en `.gitignore`: las copias nunca se suben al repositorio.
- Si falla, el error queda en `/health` (`respaldo.ok = false`) y en el log
  como `[RESPALDO ERROR]`; la tarea se reintenta en el siguiente ciclo.

## Administración remota y seguridad

El dashboard meteorológico (`/ws/clima`, `/api/v1/actual`, `/api/v1/historial`)
sigue siendo público dentro de la red local. La administración se habilita con
el botón **Ingresar** de la cabecera:

- **Contraseña:** PBKDF2-HMAC-SHA256 con sal aleatoria (600.000 iteraciones).
  Solo se guarda el hash en `backend/credentials.py`; la clave original no se
  conserva.
- **Sesión:** token aleatorio en memoria, cookie `estacion_sesion`
  `HttpOnly` + `SameSite=Lax`, duración 12 h. Al reiniciar el backend las
  sesiones se invalidan.
- **Rate limiting:** 5 fallos por usuario/IP o 10 por IP en 5 minutos bloquean
  el login 15 minutos.
- **Auditoría:** cada login, logout, respaldo manual y conexión al WebSocket
  del sistema se registra en `backend/logs/auditoria.log` (gitignoreado) y se
  muestra en el panel.
- **Panel:** CPU, RAM, disco, red, uptime, proceso, tamaño de SQLite, filas y
  respaldos. Se actualiza por `/ws/sistema` cada 3 s y permite crear un respaldo
  manual verificado.
- **CORS:** cerrado a los orígenes locales configurados; el dashboard normal
  usa el mismo origen y no requiere CORS.
- **Alcance:** pensado para **red local por HTTP**. Para publicarlo en
  Internet hace falta HTTPS (reverse proxy o túnel con certificado), poner
  `COOKIE_SECURE = True` y revisar la superficie expuesta. No se expone
  directamente a Internet en esta versión.

## Firmware

Los sketches del Nano y el ESP32, el protocolo serial, el cableado y el
buffer LittleFS están documentados en [`firmware/README.md`](firmware/README.md).

## Hardware

El soporte físico está documentado en [`hardware/README.md`](hardware/README.md):
dos placas THT con zócalos, pinout completo, lista de materiales, cajas
estancas IP65, garita de radiación, domo del BH1750 y verificación previa a
energizar. La lista de compra consolidada está en
[`hardware/COMPRAS.md`](hardware/COMPRAS.md).

- `hardware/kicad/`: fuentes y scripts de las placas, ERC/DRC y Gerbers.
- `hardware/mecanica/`: STL, plantillas de perforación 1:1 y planos.
- `hardware/fabricacion/`: Gerbers, esquemáticos, plantillas y planos listos
  para pedir o imprimir.

El hardware **no** incluye sensores de viento ni de lluvia: esos datos son del
modelo Open-Meteo y así se marcan en todo el pipeline.

## Estructura

```text
estacion_meteorologica/
├── backend/
│   ├── main.py                 # FastAPI: MQTT, WS, REST y tareas
│   ├── requirements.txt
│   ├── credentials.py          # gitignoreado
│   ├── credentials.py.example  # plantilla versionada
│   └── funciones/
│       ├── database.py         # Esquema, inserción, consultas y respaldos
│       ├── openmeteo.py        # Cliente del modelo + prob_lluvia
│       ├── siga.py             # Respaldo SIGA-INTA (Rafaela A872862)
│       ├── consultar_datos.py  # Agregados diarios
│       ├── alerta.py           # Umbrales, cooldown y sonido
│       ├── auth.py             # PBKDF2, sesiones, rate limit y auditoría
│       ├── sistema.py          # Métricas de psutil y estado de SQLite
│       └── sucriber.py         # Suscriptor de depuración
├── docs/
│   ├── ARQUITECTURA.md
│   ├── MQTT_NUBE.md            # guía de broker EMQX Serverless
│   └── PENDIENTES.md           # backlog priorizado
├── firmware/
│   ├── Test_Nano_sensores.ino
│   ├── Test_MQTT_buffer/
│   │   ├── Test_MQTT_buffer.ino
│   │   ├── wifi_redes.h.example # plantilla de varias redes Wi-Fi
│   │   └── wifi_redes.h         # gitignoreado, claves reales
│   ├── Test_I2C_scanner.ino     # diagnóstico del bus I2C
│   ├── credentials.h.example   # legacy; ya no lo usa el ESP32
│   ├── ca_cert.h.example       # plantilla de CA para TLS
│   └── README.md
├── hardware/
│   ├── README.md               # BOM, pinout, cajas, montaje y verificación
│   ├── COMPRAS.md              # lista de materiales a comprar
│   ├── kicad/                  # fuentes y scripts de las dos placas
│   ├── mecanica/               # STL, plantillas 1:1 y planos
│   └── fabricacion/            # Gerbers, esquemáticos, plantillas y planos
├── frontend/
│   ├── index.html
│   ├── app.js
│   └── style.css
└── INVENTARIO.md               # Inventario de archivos del proyecto
```

## Historial de ramas

| Rama | Contenido |
|---|---|
| `main` (`origin/main`) | Código unificado tras el merge de `Pagina_Web` (`a0c17ff`). |
| `Pagina_Web` | Rama de desarrollo; incluye agregados diarios y el fix del WebSocket (`4b00a20`). |
| `legacy/Estacion_Meteorologica_V1.0` | Rama histórica renombrada en el remoto (`c72881b`). |
| `Estacion_Meteorologica_V1.0` | Versión inicial V1.0 (rama local histórica). |

## Datos históricos

El dataset `datos.csv` vive en el
[repo de datos](https://github.com/EstebanBertoni/estacion_meteorologica_datos),
no en este. Proviene del buffer local del ESP32 anterior a MQTT: tiene
timestamps inválidos, tramos congelados y una fila truncada. Antes de usarlo,
leer la [guía de validación](https://github.com/EstebanBertoni/estacion_meteorologica_datos/blob/main/docs/VALIDACION.md).

## Limitaciones

- La administración remota está pensada para la **red local**. No hay HTTPS
  propio: si se publica fuera de la LAN, usar un reverse proxy con certificado
  y activar `COOKIE_SECURE`.
- Las llamadas a SQLite son síncronas dentro del loop de asyncio; las tareas
  pesadas (respaldo, métricas, cierre de minuto) se derivan con
  `asyncio.to_thread`.
- El dashboard depende de que el backend se ejecute desde `backend/` por las
  rutas `../frontend`.
- La procedencia del viento y la lluvia es modelo; nunca debe presentarse como
  medición instrumental de la estación.
- `t_chip` es la temperatura interna del ESP32 (orientativa), no la
  temperatura ambiente ni la del servidor.

## Pendientes

El backlog actualizado está en [`docs/PENDIENTES.md`](docs/PENDIENTES.md).
