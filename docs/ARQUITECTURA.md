# Arquitectura de la estación meteorológica

Documentación técnica del sistema completo: hardware, transporte, backend,
procedencia de los datos y presentación. El código ejecutable de `main` es el
resultado de fusionar `Pagina_Web` (PR #1, merge `a0c17ff`); `Pagina_Web`
sigue como rama de desarrollo con los últimos cambios.

## 1. Contexto y componentes

```mermaid
flowchart TB
    subgraph Campo["Campo (cualquier red con Internet)"]
        BMP["BMP180 I2C"]
        DHT["DHT22 GPIO 2"]
        BH["BH1750 I2C<br/>lux orientativo"]
        NANO["Arduino Nano<br/>lee y valida rangos físicos"]
        ESP["ESP32<br/>puente serial→MQTT,<br/>RSSI, NTP, buffer LittleFS,<br/>portal cautivo"]
        BMP --> NANO
        DHT --> NANO
        BH --> NANO
        NANO -->|"UART 9600 · JSON<br/>por línea"| ESP
    end

    subgraph Nube["Broker MQTT en la nube"]
        BROKER[("MQTT host:port<br/>TLS opcional<br/>autenticado o público")]
    end

    subgraph Servidor["Backend (también puede estar en otra red)"]
        BACKEND["FastAPI · backend/main.py"]
        SIGA["SIGA-INTA<br/>Rafaela A872862"]
        OM["Open-Meteo<br/>modelo numérico"]
        QUEUE["asyncio.Queue"]
        ALERTA["Alertas<br/>log + sonido + 'alertas'"]
        DB[("SQLite<br/>estacion_meteo.db")]
        BROKER --> BACKEND
        SIGA -->|"2.º respaldo: temp, humedad, lluvia"| BACKEND
        OM -->|"viento, lluvia, 3.er respaldo"| BACKEND
        BACKEND --> QUEUE
        BACKEND --> ALERTA
        QUEUE --> DB
    end

    subgraph Cliente["Navegador"]
        DASH["frontend/index.html + app.js<br/>tarjetas + WebSocket"]
    end

    ESP -->|"PUBLISH<br/>estacion/telemetria"| BROKER
    BACKEND -->|"WebSocket /ws/clima"| DASH
    BACKEND -->|"REST /api/v1/*"| DASH
```

El detalle eléctrico y mecánico (dos placas THT, pinout, BOM, cajas IP65,
garita de radiación y domo del BH1750) está en
[`../hardware/README.md`](../hardware/README.md).

### Responsabilidades por archivo

| Archivo | Responsabilidad | Contexto de ejecución |
|---|---|---|
| `backend/main.py` | Configuración, callbacks MQTT, cola asyncio, endpoints, tareas periódicas, derivadas y estado global. | Loop principal de asyncio + un hilo daemon para paho-mqtt. |
| `backend/funciones/database.py` | DDL de `mediciones` y `referencia_openmeteo`, migraciones, inserción y consultas. | Llamado desde el loop y desde `asyncio.to_thread`. |
| `backend/funciones/openmeteo.py` | Cliente del modelo; normaliza estado actual y calcula `prob_lluvia` del día. | Tarea `tarea_referencia()`. |
| `backend/funciones/siga.py` | Cliente de la API pública del SIGA; estación Rafaela `A872862` (temperatura, humedad y lluvia). | Respaldo desde `consultar_respaldo()`, vía `asyncio.to_thread`. |
| `backend/funciones/consultar_datos.py` | Agregados diarios y del último minuto guardado. | Tarea `tarea_agregados()`, vía `asyncio.to_thread`. |
| `backend/funciones/alerta.py` | Umbrales, evaluación pura y sonido con cooldown. | Hilo MQTT y hilo de sonido. |
| `backend/funciones/auth.py` | PBKDF2, sesiones en memoria, rate limiting, cookie y auditoría. | Requests HTTP y handshake de `/ws/sistema`. |
| `backend/funciones/sistema.py` | Snapshot de CPU/RAM/disco/red/uptime, proceso y estado de SQLite con `psutil`. | `asyncio.to_thread` desde endpoints y WebSocket admin. |
| `frontend/app.js` | Conexión WebSocket, reconexión, render de tarjetas, login y panel de administración. | Navegador. |
| `firmware/*.ino` | Adquisición (Nano) y pasarela MQTT con buffer (ESP32). | Dispositivos. |

## 2. Secuencia de una medición

```mermaid
sequenceDiagram
    participant ESP32
    participant Broker as Broker MQTT (nube o local)
    participant Paho as Hilo MQTT (paho)
    participant Queue as asyncio.Queue
    participant App as FastAPI (loop)
    participant Web as Clientes WebSocket
    participant DB as SQLite

    ESP32->>Broker: PUBLISH estacion/telemetria (JSON)
    Broker->>Paho: entrega del mensaje
    Paho->>Paho: decode UTF-8 + json.loads + validación
    Paho->>Paho: construir_datos + derivadas + procedencia
    Paho->>Paho: latest_data.clear()/update() + agregados
    Paho->>Queue: call_soon_threadsafe(put_nowait)
    Queue->>App: await mqtt_queue.get()
    App->>Web: manager.broadcast(dict(latest_data))
    App->>App: acumular_medicion (minuto natural UTC)
    Note over App,DB: al cerrar el minuto: 1 fila promediada<br/>por minuto y fuente
    Web-->>App: cierre de conexión
    App->>App: ConnectionManager.disconnect()
```

Puntos clave:

1. El callback de paho corre en un hilo distinto al loop de asyncio; por eso
   usa `call_soon_threadsafe` para publicar en la cola.
2. La lectura se difunde en tiempo real, pero la persistencia ocurre **al
   cerrar el minuto natural**: se promedian las muestras recibidas y se
   escribe una sola fila por minuto y fuente. En `on_message` se construye el
   estado completo y se conservan los agregados de `tarea_agregados()`.
3. `manager.broadcast()` recibe una **copia** de `latest_data`. Si se enviara
   el payload MQTT crudo, las tarjetas de los agregados volverían a `--` con
   cada mensaje (≈3 s).
4. `ConnectionManager` itera sobre una copia de la lista de conexiones y
   descarta las que fallan. Al conectarse, cada WebSocket recibe el estado
   completo de inmediato.
5. `on_connect()` se suscribe al tópico, así que la suscripción se renueva en
   cada reconexión interna de paho. `on_disconnect()` actualiza `/health`.

## 3. Contrato MQTT

- Broker: **configurable**, local o en la nube. El backend lee `MQTT_HOST`,
  `MQTT_PORT`, `MQTT_TLS`, `MQTT_USER` y `MQTT_PASS` desde
  `backend/credentials.py` (gitignoreado; plantilla en
  `backend/credentials.py.example`). Defaults si falta el archivo:
  `127.0.0.1:1883`, sin TLS ni credenciales.
- Wi-Fi del ESP32: prueba una lista local de redes conocidas con
  `WiFiMulti` (`firmware/Test_MQTT_buffer/wifi_redes.h`, gitignoreado;
  plantilla `wifi_redes.h.example`). Si ninguna está disponible, usa
  WiFiManager y el portal cautivo `EstacionMeteo-Config`. El portal también
  carga host/puerto/usuario/password/TLS MQTT en `Preferences`. Se reabre
  enviando `config` por el Monitor Serie. No hace falta reflashear para
  cambiar de red usando el portal.
- Deployment actual del proyecto: **EMQX Serverless** en
  `f0f06e6f.ala.us-east-1.emqxsl.com:8883`, TLS activado y usuario
  `estacion-meteo`. Guía paso a paso en `docs/MQTT_NUBE.md`.
- Defaults del portal: `broker.hivemq.com:8883` con TLS, sin credenciales.
  Es público: útil para desarrollo, no privado. Para producción, usar un
  broker propio autenticado y cargar el mismo host/puerto/TLS en backend
  y firmware.
- TLS: si `MQTT_TLS` es verdadero (o el puerto es 8883/443), el backend usa
  `tls_set()` con las CA del sistema (o `MQTT_CA_CERTS`) y el ESP32 usa
  `WiFiClientSecure` con `setCACert()` si existe `firmware/ca_cert.h`;
  si no, `setInsecure()` con aviso por serie (solo desarrollo).
- Tópico: `estacion/telemetria`, QoS 0, sin retención. Si por una prueba
  quedara un mensaje retenido, `on_message` lo descarta: solo cuenta la
  telemetría recién publicada.
- Formato: un objeto JSON por mensaje.

| Campo esperado | Alias aceptado | Rango válido | Unidad |
|---|---|---|---|
| `t_dht` | `temp_dht` | −50 … 60 | °C |
| `humedad` | `hum` | 0 … 100 | % HR |
| `t_bmp` | `temp_bmp` | −50 … 60 | °C |
| `presion` | `press` | 300 … 1100 | hPa |
| `rssi` | — | entero | dBm |
| `lux` | — | 0 … 65535 | lx (BH1750) |
| `ts_epoch` | — | ≥ 1.700.000.000 | s UTC |

`a_float_validado()` descarta valores fuera de rango devolviendo `None`; un
`None` nunca se interpreta como `0`. `ts_epoch` se convierte a
`ts_adquisicion` (ISO UTC) solo si es confiable.

El firmware publica además `ip_esp32`, `red_ssid`, `bmp_ok`, `dht_ok` y
`lux_ok`. Esos metadatos se ignoran en la base; los tres indicadores de salud
tampoco alteran el cálculo de la procedencia. `lux` sí se persiste y alimenta
la tarjeta **Luz** del dashboard.

## 4. Procedencia, modelo y respaldo

Open-Meteo es **salida de modelo numérico interpolada** a las coordenadas de
la estación, no una medición instrumental. Se consulta cada 900 s y se guarda
en `referencia_openmeteo`. El estado expone:

| Campo | Valor |
|---|---|
| `fuente_sensores` | `"estacion"`, `"SIGA-INTA (fallback)"` u `"open-meteo (fallback)"`. |
| `fuente_viento` / `fuente_lluvia` | `"open-meteo (modelo)"` o `"SIGA-INTA (EEA Rafaela)"` según la fuente. |
| `vel_viento`, `raf_viento`, `viento_direccion`, `lluvia_mm_h` | Viento del modelo; lluvia del SIGA o del modelo. |
| `prob_lluvia` | Máxima probabilidad horaria del día local, desde `hourly`. |

### Jerarquía de respaldo

Si no llega ninguna medición válida durante 60 s, `tarea_fallback_sensores`
sigue este orden obligatorio:

1. **Estación física** (MQTT en vivo). Es la única fuente que se considera
   medición local.
2. **SIGA-INTA**, estación automática **Rafaela - EEA Rafaela**
   (`idInterno A872862`, Rafaela, Santa Fe, `-31,1999 / -61,5001`). El
   módulo `backend/funciones/siga.py` usa la API pública del SIGA (sin
   Playwright) y aporta temperatura, humedad y precipitación. No publica
   viento ni presión para esta estación.
3. **Open-Meteo** (modelo). Solo se usa si el SIGA falla o si su último
   registro tiene más de 12 h.

Mientras la estación está caída, la consulta al respaldo se repite **cada
1 hora** (`FALLO_CONSULTA_S`). El chequeo del silencio MQTT corre cada 10 s
(`FALLBACK_CHEQUEO_S`), de modo que la caída se detecta sin esperar el ciclo
horario.

Cuando el SIGA responde, el payload se marca
`fuente_sensores = "SIGA-INTA (fallback)"`; el viento se conserva del modelo
con su propia procedencia y la presión queda `NULL` (no se inventa). Si el
SIGA no responde, se refresca Open-Meteo y el payload se marca
`fuente_sensores = "open-meteo (fallback)"`. En ambos casos se inyecta en la
misma cola MQTT→SQLite→WebSocket.

### Ventana de recuperación

Al volver una telemetría real, `on_message` pone
`fuente_sensores = "estacion"`, actualiza `ultimo_mqtt_ms` y abre una
**ventana de estabilización**:

- controles cada **15 minutos** (`RECUPERACION_CHEQUEO_S`);
- duración total de **2 horas** (`RECUPERACION_DURACION_S`);
- si no hay interrupciones en ese lapso, el estado vuelve a `"en_linea"`
  (tiempo real);
- si la estación se corta, se cancela la ventana y se retoma la consulta
  horaria al respaldo.

El estado se expone en `/health` como `estado_estacion` (`en_linea`,
`recuperacion`, `sin_estacion`) y `recuperacion_restante_s`.

### Bitácora

Todos los eventos —caída, consultas al SIGA y a Open-Meteo, valores,
errores, publicaciones de respaldo, reconexión, controles de 15 min y vuelta
al tiempo real— se escriben en `backend/logs/bitacora_estacion.txt`
(UTF-8, rotación a `.1` al superar 2 MB). La carpeta está en `.gitignore`.
Las filas de respaldo quedan en el histórico perfectamente distinguidas y
`consultar_datos()` las excluye de los agregados locales.

## 5. Agregados diarios

`tarea_agregados()` corre cada 15 s (con 5 s de espera inicial) y calcula
sobre el día local de la estación (UTC-3):

| Campo | Cálculo | Tabla |
|---|---|---|
| `temp_min`, `temp_max` | `MIN/MAX(temp_dht)` del día | `mediciones` |
| `hum_min`, `hum_max` | `MIN/MAX(humedad)` del día | `mediciones` |
| `Max_viento` | `MAX(viento_velocidad)` del día | `mediciones` |
| `prom_temp`, `prom_hum` | Última fila local de `mediciones` (ya es el promedio del último minuto natural) | `mediciones` |
| `acum_lluvia` (`acum_viento`) | `SUM(lluvia_mm_h)` del día | `referencia_openmeteo` |
| `prob_lluvia` | `MAX(prob_lluvia)` del día | `referencia_openmeteo` |

Cada lectura cruda (~3 s) se acumula en memoria en una ventana de **minuto
natural UTC** (00–59 s). Al cerrar el minuto, `tarea_cierre_minutos()` escribe
**una sola fila promediada por minuto y fuente** en `mediciones`
(`~1.440 filas/día` en vez de `~28.800`). `prom_temp` / `prom_hum` leen esa
fila; no se calculan en Python ni sobre una hora rodante.

Las filas con `fuente_sensores` de respaldo (`"SIGA-INTA (fallback)"` u
`"open-meteo (fallback)"`) se persisten con su procedencia, pero
`consultar_datos()` las excluye (`fuente_sensores = 'estacion'
OR IS NULL`) de mínimos, máximos y promedios: ni el SIGA ni el modelo se
disfrazan de medición local. Las alertas, en cambio, se evalúan sobre la
lectura instantánea, no sobre el promedio del minuto.

Los agregados se guardan en `agregados_actuales` y se reinyectan en
`latest_data` cuando llega MQTT, una referencia o un fallback. Eso evita que
desaparezcan del WebSocket entre un broadcast y otro.

## 6. Alertas

Umbrales en `backend/funciones/alerta.py`:

| Magnitud | Umbral | Fuente |
|---|---|---|
| Temperatura | 42 °C | DHT22 local (o fallback, marcado). |
| Viento | 60 km/h | Open-Meteo. |
| Lluvia | 50 mm | Open-Meteo. |

`evaluar_alertas()` no tiene efectos secundarios: devuelve una lista de
mensajes que se publica en `latest_data["alertas"]` y se escribe en el log.
`activar_sonido()` se lanza en un hilo aparte, reproduce el MP3 incluido (o un
beep del sistema si falta la librería) y aplica un **cooldown de 60 s** para
que una condición sostenida no dispare la alarma en cada mensaje.

## 7. Enriquecimiento en el backend

| Magnitud | Implementación | Observación |
|---|---|---|
| `altitud` | `44330 * (1 - (p / 1032) ** 0.1903)`, redondeada. | Presión de referencia fija; es ruido barométrico, no altura real. |
| `punto_rocio` | Magnus: `alpha = 17.27*T/(237.7+T) + ln(HR/100)`; `Tr = 237.7*alpha/(17.27-alpha)`. | Devuelve `0.0` si temperatura o humedad son exactamente `0`. |
| `sensacion_termica` | Para `T >= 20 °C`: `0.5*(T + 61 + (T-68)*1.2 + HR*0.094)`. | Heurística que mezcla °F y °C; no es un índice normalizado. |
| `presion_mar` | Presión local reducida usando `ALTURA_M = 90.0`. | Derivada, no medición. |
| `humedad_absoluta`, `vpd`, `bulbo_humedo`, `base_nubes`, `densidad_aire` | Fórmulas sobre T/HR/presión. | Se envían al dashboard; no todas tienen columna en SQLite. |

### Grupo «Día» y «Conexión»

`campos_dia_para_estado()` completa estos campos en `latest_data` y en
`campos_referencia_para_estado()`, por lo que llegan al dashboard por
`/api/v1/actual` y `/ws/clima`. Son estado derivado: no tienen columnas en
SQLite.

| Campo | Origen | Cálculo |
|---|---|---|
| `dia` | Open-Meteo (`daily.sunrise`) | Se convierte de ISO UTC a hora local de la estación. |
| `noche` | Open-Meteo (`daily.sunset`) | Se convierte de ISO UTC a hora local de la estación. |
| `lunar` | Cálculo local | Fase lunar aproximada con ciclo sinódico de 29,530588853 días. |
| `h_solar` | Cálculo local | Hora solar aproximada con longitud de la estación y ecuación del tiempo. |
| `med-solar` | Cálculo local | Mediodía solar local aproximado. |
| `servidor` | Backend | Minutos de uptime del proceso (`time.monotonic()` desde el arranque). |
| `calidad` | Estación | Etiqueta de RSSI: `Excelente` (≥ −50 dBm), `Buena` (≥ −60), `Regular` (≥ −70), `Débil` (≥ −80), `Muy débil` (< −80). En fallback se deja vacía porque no hay RSSI local. |

`obtener_openmeteo()` solicita `daily=sunrise,sunset` y elige la entrada cuyo
día local (UTC-3) coincide con el día actual; así el dashboard no muestra la
salida del sol del día siguiente. La salida y la puesta del sol son **modelo**,
no medición instrumental. `h_solar` y `med-solar` son cálculos astronómicos
locales, no irradiancia medida.

## 8. Modelo de datos persistido

```mermaid
erDiagram
    mediciones {
        INTEGER id PK "AUTOINCREMENT"
        TEXT ts_adquisicion "reloj del ESP32 (puede ser NULL)"
        TEXT fecha_hora "recepción en el servidor, UTC"
        REAL temp_dht "DHT22"
        REAL humedad "DHT22"
        REAL temp_bmp "sensor barométrico"
        REAL presion "hPa"
        REAL altitud "derivada"
        REAL punto_rocio "derivada"
        REAL sensacion_termica "derivada"
        INTEGER rssi "Wi-Fi"
        REAL lux "BH1750, iluminancia en lux"
        REAL t_chip "sensor interno del ESP32 (orientativo)"
        REAL viento_velocidad "modelo"
        REAL viento_rafaga "modelo"
        TEXT viento_direccion "modelo"
        TEXT fuente_viento "procedencia"
        REAL lluvia_mm_h "modelo"
        TEXT fuente_lluvia "procedencia"
        TEXT fuente_sensores "estacion / open-meteo (fallback)"
    }
    referencia_openmeteo {
        INTEGER id PK
        TEXT fecha_observacion UK "hora del modelo"
        TEXT fecha_recepcion
        TEXT fuente
        REAL latitud
        REAL longitud
        REAL temp_c
        REAL humedad
        REAL presion_msl_hpa
        REAL presion_superficie_hpa
        REAL viento_kmh
        INTEGER viento_dir
        REAL rafagas_kmh
        REAL lluvia_mm_h
        REAL prob_lluvia
    }
```

- `init_db()` usa `CREATE TABLE IF NOT EXISTS` y migraciones `ALTER TABLE`
  automáticas para columnas nuevas.
- `insertar_medicion()` acepta un `fecha_hora` explícito (el inicio del minuto
  cerrado) y guarda `NULL` para sensores sin dato, nunca `0`. Ya no escribe una
  fila por mensaje: escribe la fila promediada que entrega el cierre de minuto.
- `insertar_referencia()` usa `INSERT OR IGNORE` con índice único por
  `fecha_observacion`: reconsultar el mismo estado del modelo no duplica filas.
- Hay índice explícito por `mediciones.fecha_hora` y único por
  `referencia_openmeteo.fecha_observacion`.
- `DB_PATH` es absoluto (`backend/estacion_meteo.db`), calculado desde
  `__file__`. Ya no puede haber dos bases según el directorio de trabajo.
- `respaldar_base_datos()` copia a `backend/backups/` con
  `sqlite3.Connection.backup` (consistente con la base abierta), verifica con
  `PRAGMA integrity_check` y conserva las últimas 8 copias.

## 9. Tareas y concurrencia

| Tarea | Tipo | Ciclo | Detalle |
|---|---|---|---|
| `start_mqtt_loop()` | Hilo daemon | `connect` + `subscribe` + `loop_forever()` | Reintenta cada 5 s; suscripción en `on_connect`. |
| `on_message()` | Hilo paho | Por mensaje | Valida, deriva, actualiza `latest_data`, gestiona la reconexión y encola. |
| `process_mqtt_queue()` | asyncio task | `await queue.get()` | Hace broadcast de `dict(latest_data)` y acumula la lectura en su minuto. |
| `tarea_cierre_minutos()` | asyncio task | 2 s iniciales, luego 2 s | Cierra minutos naturales y escribe 1 fila promediada por minuto y fuente. |
| `tarea_referencia()` | asyncio task | 5 s iniciales, luego 900 s | Consulta Open-Meteo, inserta referencia, actualiza viento/lluvia y alertas. |
| `tarea_agregados()` | asyncio task | 5 s iniciales, luego 15 s | Recalcula agregados con `asyncio.to_thread` y hace broadcast. |
| `tarea_fallback_sensores()` | asyncio task | Chequeo cada 10 s; respaldo cada 1 h; recuperación cada 15 min | Jerarquía estación → SIGA (A872862) → Open-Meteo, con bitácora y ventana de 2 h. |
| `tarea_respaldo()` | asyncio task | 20 s iniciales, luego 6 h | Copia consistente de SQLite con `to_thread`, verifica integridad y rota las copias. |
| `/ws/sistema` | WebSocket admin | Cada 3 s por cliente conectado | Snapshot de `psutil` y estado de SQLite; valida la cookie de sesión antes de enviar. |
| WebSocket del navegador | JS en el cliente | Reconexión con `setTimeout` de 3 s | Indicador "Desconectado / Conectando / En vivo / Reconectando". |

Las consultas a SQLite y el cierre de minutos se hacen con `asyncio.to_thread`
en las tareas periódicas, así no se bloquea el event loop ni el broadcast.

## 10. Datos históricos vs. telemetría actual

| Aspecto | `datos.csv` (repo de datos) | `estacion_meteo.db` |
|---|---|---|
| Origen | Buffer local del ESP32 (firmware anterior). | Mensajes MQTT + reloj del servidor. |
| Frecuencia | ~1 Hz, 4643 filas, ~88 min. | ~1 cada 3 s. |
| Timestamp | Contador sin sincronizar (epoch inválido de ~1996). | `ts_adquisicion` del ESP32 + `fecha_hora` UTC del servidor. |
| Columnas | `timestamp, t_bmp, presion_hpa, altitud, t_dht, humedad`. | 20 columnas en `mediciones` (incluye `lux` y `t_chip`) + referencia separada. |
| Uso | Desarrollo y pruebas de calidad de datos. | Histórico operativo del dashboard. |

No se mezclan en consultas: cada fuente tiene su propio esquema y repositorio.
Ver la [guía de validación](https://github.com/EstebanBertoni/estacion_meteorologica_datos/blob/main/docs/VALIDACION.md).

## 11. Modos de falla y decisiones

| Riesgo | Situación actual | Estado |
|---|---|---|
| Rutas relativas | `DB_PATH` es absoluto; los estáticos siguen dependiendo de ejecutar desde `backend/`. | Parcialmente resuelto. |
| Estado inicial | `None`, no ceros: el dashboard muestra `--`. | Resuelto. |
| Suscripción MQTT | Se (re)suscribe en `on_connect`. | Resuelto. |
| Persistencia | Se guarda 1 fila promediada por minuto natural y fuente, con `ts_adquisicion` = inicio del minuto. | Resuelto. |
| Doble backend | Dos instancias escribiendo generan filas duplicadas (887 grupos / 2716 filas el 28/11). | Resuelto: una sola instancia en 8000; 502 duplicados exactos eliminados y 2214 lecturas válidas restauradas desde backup. |
| Agregados que desaparecen | El WebSocket difundía el payload MQTT crudo. | Resuelto: se difunde `dict(latest_data)`. |
| Sin telemetría | Respaldo jerárquico: SIGA-INTA Rafaela → Open-Meteo, marcado por procedencia y registrado en la bitácora `.txt`. | Implementado y probado con la estación ausente (SIGA real desactualizado → Open-Meteo); falta prueba de campo de la reconexión real. |
| SQLite en asyncio | Consultas, cierre de minutos e inserción usan `to_thread`. | Aceptable para el volumen actual. |
| Sin respaldo | La base era un único archivo sin copias propias. | Resuelto: copia cada 6 h con API de SQLite, `integrity_check` y retención de 8 copias; estado en `/health`. |
| Alertas invisibles | El backend calculaba y sonaba las alertas, pero el dashboard no las mostraba. | Resuelto: banner accesible con `datos.alertas`, cierre manual y reapertura al cambiar la lista. |
| Buffer LittleFS | Un límite fijo de 900 KB superaba los 896 KB reales de `huge_app` y las escrituras no se verificaban. | Resuelto: límite dinámico a la mitad del espacio útil, reserva de 64 KB, escritura verificada y recuperación de `buffer.tmp` tras un corte. |
| Seguridad | MQTT autenticado; HTTP/WS públicos y CORS `*`. | Resuelto para LAN: login PBKDF2, cookie `HttpOnly`/`SameSite`, rate limit, auditoría, CORS cerrado y `/ws/sistema` autenticado. HTTPS queda documentado para publicación externa. |

**Lección sobre la limpieza de duplicados:** `fecha_hora` tiene resolución de
1 segundo y el buffer del ESP32 puede reenviar varias lecturas distintas en el
mismo segundo. Agrupar solo por esa columna borró 2716 filas, de las cuales
502 eran duplicados exactos y 2214 lecturas válidas; estas últimas se
recuperaron desde el backup de las 01:13 del 28/11/2026. Cualquier limpieza
futura debe agrupar por `fecha_hora` **y todos los sensores**, conservando el
menor `id`. El histórico actual no tiene duplicados exactos bajo ese criterio.

## 12. Evolución por ramas

| Rama | Incorpora |
|---|---|
| `main` (`origin/main`) | Código unificado tras el merge de `Pagina_Web` (`a0c17ff`). |
| `Pagina_Web` | Rama de desarrollo: agregados diarios, procedencia explícita, alertas, fallback y fix del WebSocket (`4b00a20`). |
| `legacy/Estacion_Meteorologica_V1.0` | Rama histórica renombrada en el remoto (`c72881b`). |
| `Estacion_Meteorologica_V1.0` | Versión inicial V1.0 (rama local histórica). |

## 13. Administración remota, recursos y `t_chip` (2026-12-03)

### Autenticación

- La contraseña se guarda como `pbkdf2_sha256$iteraciones$sal$hash` en
  `backend/credentials.py`, fuera de Git. Se usa `hmac.compare_digest` para
  comparar usuario, hash y tokens.
- La sesión es un token aleatorio en un diccionario en memoria con TTL de
  12 h. La cookie `estacion_sesion` es `HttpOnly`, `SameSite=Lax`, `path=/` y
  `Secure` configurable. Un reinicio invalida todas las sesiones.
- Rate limiting en dos cubetas (IP y usuario/IP): 5 y 10 fallos en 5 minutos
  bloquean 15 minutos. El login responde `429` con `Retry-After`.
- Cada evento relevante se agrega a un anillo de 300 entradas, se imprime y se
  anexa a `backend/logs/auditoria.log`.

### Endpoints y WebSocket

- Públicos: dashboard, `/health`, `/api/v1/actual`, `/api/v1/historial`,
  `/api/v1/referencia`, `/ws/clima`.
- Autenticados: `/api/v1/admin/*` y `/ws/sistema`. El WebSocket acepta la
  conexión y la cierra con código `1008` si la cookie no corresponde a una
  sesión admin; el cliente vuelve a verificar la sesión.
- CORS se limita a `CORS_ORIGENES` (por defecto localhost/127.0.0.1). El
  dashboard normal es mismo origen, así que no depende de CORS.

### Recursos del sistema

`funciones/sistema.py` usa `psutil` para CPU, RAM/swap, disco, I/O, red,
uptime del equipo y del proceso. `funciones/database.py` aporta tamaño, filas
y copias. El conteo de filas se cachea 15 s para no repetir `COUNT(*)` cada 3 s
desde cada cliente. La temperatura del servidor no se expone: la única
temperatura de chip es `t_chip` del ESP32.

### Temperatura del chip

- El sketch del ESP32 agrega `doc["t_chip"] = temperatureRead()` antes de
  serializar el JSON.
- El backend valida `-40 … 125 °C`, promedia por minuto e inserta en
  `mediciones.t_chip`. El fallback de Open-Meteo deja `t_chip = NULL`.
- El dashboard agrega la tarjeta **Temperatura del chip ESP32** con histórico
  y una nota que aclara que es orientativa y no ambiente.

### Prueba de compactación

Para no esperar a llenar 208 KB, el sketch admite el define de compilación
`BUFFER_COMPACTAR_BYTES_PRUEBA`. Con un umbral de 8 KB se observa
`[BUFFER] Compactado: tramo confirmado eliminado` en el monitor serie. La
compilación de producción no define ese símbolo y vuelve al umbral
`bufferMaxBytes / 2`.
