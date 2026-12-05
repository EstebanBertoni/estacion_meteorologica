# Firmware — Estación Meteorológica IoT

Firmware de los dos nodos de adquisición. Ambos sketches comparten el
protocolo de intercambio: JSON de una línea por serial, delimitado por
`\n`.

## Arquitectura de hardware

```
BMP180 (I2C) ──┐
BH1750 (I2C) ──┼→ Arduino Nano ──UART 9600──→ ESP32 ──Wi-Fi/MQTT──→ Broker
DHT22 (GPIO 2) ┘
```

- El **Nano** es el nodo de adquisición: mide y valida. No tiene red.
- El **ESP32** es la pasarela: enriquece (RSSI, IP, `ts_epoch` por NTP),
  bufferiza en flash interna y publica por MQTT a un **broker en la nube**.
  La estación se puede mover entre redes sin reflashear.

## Sketches

| Archivo | Placa | Función |
|---|---|---|
| `Test_Nano_sensores.ino` | Arduino Nano | Lectura BMP180 + DHT22 + BH1750, validación de rangos físicos, reporte de salud (`bmp_ok`, `dht_ok`, `lux_ok`). Envía `lux` en lux. Autodetecta BH1750 en `0x23`/`0x5C`. Cadencia: 3 s (mínimo del DHT22: 2 s) |
| `Test_MQTT_buffer/Test_MQTT_buffer.ino` | ESP32 | Pasarela serial→MQTT con **buffer local en LittleFS** (log + cursor), portal cautivo, lista de varias Wi-Fi (`WiFiMulti`), NTP, TLS opcional y reconexiones no bloqueantes |
| `Test_I2C_scanner.ino` | Arduino Nano | Diagnóstico: escanea el bus I2C y lista las direcciones que responden. No es parte del firmware de producción |

## Configuración (sin reflashear)

`Test_MQTT_buffer/Test_MQTT_buffer.ino` **no usa `credentials.h`**. Al arrancar:

1. Intenta las redes de `wifi_redes.h` (si existe) con `WiFiMulti`, eligiendo
   la de mejor señal entre las que estén disponibles.
2. Si ninguna aparece, intenta la Wi-Fi guardada por WiFiManager.
3. Si tampoco puede, levanta el AP **`EstacionMeteo-Config`** (portal cautivo).
4. En el portal se cargan: SSID/contraseña Wi-Fi y los parámetros MQTT
   (`host`, `puerto`, `usuario`, `password`, `TLS 1/0`).
5. Al guardar, los parámetros MQTT se escriben en `Preferences` (NVS) y
   sobreviven reinicios y flasheos. Las credenciales Wi-Fi las guarda
   WiFiManager.

Valores iniciales del portal: `broker.hivemq.com`, puerto `8883`, TLS `1`,
usuario y password vacíos. Es un broker público: sirve para desarrollo,
pero **cualquiera puede suscribirse**. Para un despliegue privado, cargar
un broker propio con autenticación.

Para volver a abrir el portal sin reiniciar, enviar `config` por el Monitor
Serie del ESP32 (115200 baud). El portal se cierra solo a los 180 s.

### Comandos por Monitor Serie

El Monitor Serie (115200 baud, con fin de línea) acepta:

| Comando | Efecto |
|---|---|
| `config` | Abre el portal `EstacionMeteo-Config`, incluso si el ESP32 ya está conectado a Wi-Fi. Incluye los campos MQTT. |
| `estado` | Muestra Wi-Fi, broker, TLS, tópico y bytes pendientes del buffer. No muestra la clave. |
| `mqtt <host> <puerto> <usuario> <clave> <tls>` | Guarda y aplica la configuración MQTT sin abrir el portal. `tls` es `1` o `0`. |
| `ayuda` | Recuerda los comandos disponibles. |

Ejemplo para pasar de un broker local a EMQX:

```text
mqtt f0f06e6f.ala.us-east-1.emqxsl.com 8883 estacion-meteo MI_CLAVE 1
```

La clave no se imprime en el log. No debe contener espacios: en ese caso,
usar el portal.

### Varias redes Wi-Fi (`wifi_redes.h`)

`WiFiManager` recuerda **una** red. Para que el ESP32 pruebe varias redes
conocidas automáticamente se usa `WiFiMulti` con una lista local:

1. Copiar `wifi_redes.h.example` como `wifi_redes.h` en la **misma carpeta
   del sketch** (`firmware/Test_MQTT_buffer/`).
2. Completar la lista:

```cpp
static const RedWiFi REDES_WIFI[] = {
    {"Casa", "clave_de_casa"},
    {"Trabajo", "clave_de_trabajo"},
    {"Celular", "clave_del_hotspot"},
};
```

3. Compilar y flashear. El firmware prueba esas redes al arrancar y al
   reconectar; si ninguna está disponible, usa el portal como respaldo.

`wifi_redes.h` está en `.gitignore`: **no se sube al repositorio**. La
plantilla `wifi_redes.h.example` sí se versiona, sin claves reales.

En Arduino IDE, para el ESP32: Partition Scheme = **"Default 4MB with
spiffs"** (necesario: ahí vive el buffer LittleFS). Para el Nano: si el
flasheo falla con error de sincronización, probar la variante de placa
**"Arduino Nano (Old Bootloader)"** (común en clones).

### TLS

- Con puerto `8883` o `443`, el firmware usa `WiFiClientSecure`.
- Si hay `firmware/ca_cert.h` (copiado de `ca_cert.h.example` con el PEM de
  la CA), se usa `setCACert()`.
- Si no hay CA, se usa `setInsecure()` con un aviso por serie: **cifra pero
  no verifica identidad**. Apto solo para desarrollo.
- El backend debe usar el **mismo** host/puerto/TLS en
  `backend/credentials.py`.

Los archivos `credentials.h`, `ca_cert.h`, `wifi_redes.h` y
`backend/credentials.py` están en `.gitignore`: **nunca subirlos al
repositorio**.

## Cableado

| Nano | ESP32 | Nota |
|---|---|---|
| TX (D1, pin físico 1) | RX2 = GPIO 16 | Cruzado: TX de uno → RX del otro |
| RX (D0, pin físico 2) | TX2 = GPIO 17 | |
| GND | GND | **Obligatorio**: referencia común |

En las placas de `hardware/` el enlace va por un cable JST de 5 hilos que
además lleva +5 V y un segundo GND; el cruce TX/RX y el divisor 10 kΩ/20 kΩ
son los mismos. Ver [`../hardware/README.md`](../hardware/README.md) §4.1.

> Al programar el Nano por USB con el enlace puesto, **desconectar J1 o apagar
> la fuente del gateway**: varios clones no tienen diodo de bloqueo en el pin
> 5V y el USB puede realimentar la fuente.

- BMP180: I2C (SDA/SCL a A4/A5 del Nano), alimentación 3.3/5 V según módulo
- BH1750: comparte I2C (A4/A5), dirección `0x23` con ADDR a GND y `0x5C`
  con ADDR a VCC. **No dejar ADDR flotante.** Alimentación según el módulo
  (muchos GY-302 aceptan 3.3–5 V; otros son solo 3.3 V). Modo continuo de
  alta resolución, ~1 lux de resolución
- DHT22: datos al GPIO 2 del Nano, resistencia pull-up de 10 kΩ entre
  datos y VCC (muchos módulos la traen integrada)

### Diagnóstico: BH1750 no detectado

El sketch actual prueba automáticamente `0x23` y `0x5C`. Si falla, imprime
el error y escanea el bus I2C. Para aislar el problema:

1. Flashear `Test_I2C_scanner.ino` en el Nano y abrir el Monitor Serie a
   9600 baud.
2. Interpretar el resultado:

   | Resultado | Causa probable |
   |---|---|
   | Aparece `0x77` pero no `0x23`/`0x5C` | El bus funciona; revisar alimentación, GND o el pin ADDR del BH1750. |
   | No aparece nada | SDA/SCL invertidos, falta GND común, módulos sin alimentación o bus trabado. |
   | Aparece `0x5C` | El firmware ya lo autodetecta; si usás otro sketch, declarar `BH1750 lightMeter(0x5C);`. |
   | Aparece `0x23` y aun así falla | Probar otro módulo/cable; revisar que el BMP180 y el BH1750 no compartan una protoboard defectuosa. |

3. Revisar el cableado: en el Nano, **SDA = A4** y **SCL = A5** (también
   están en el header junto a AREF). GND del BH1750, BMP180, DHT22 y Nano
   debe ser común.
4. Confirmar la tensión del módulo BH1750. Si es solo 3.3 V, no alimentarlo
   con 5 V. Las líneas I2C del Nano son de 5 V: usar un módulo con level
   shifter/regulador o un adaptador lógico.
5. Evitar cables largos o protoboard con contactos flojos; probar el BH1750
   solo, sin el BMP180, para descartar una rama del bus.

## Buffer del ESP32 (LittleFS)

Log apend-only (`/buffer.log`) + cursor (`/cursor.txt`) con la posición
del próximo mensaje sin confirmar. Flujo:

```
medición → encolar en flash → publish() → si OK: avanzar cursor
                                └→ si falla: el mensaje queda en el buffer
```

- **Capacidad:** se calcula al montar LittleFS: mitad del espacio útil menos
  64 KB de reserva para metadatos y compactación. Con la partición
  `huge_app` (~896 KB) son ~416 KB ≈ 2.000 mediciones ≈ 1,7 h sin conexión
  a cadencia de 3 s. El límite nunca llega al 100% del filesystem.
- **Política de buffer lleno:** se descarta la medición NUEVA (FIFO — la
  continuidad del histórico tiene prioridad sobre la frescura)
- **Escrituras verificadas:** si `print()` no escribe la línea completa, se
  registra `[BUFFER] ERROR escritura incompleta` en lugar de dar por válido
  un JSON truncado.
- **Compactación:** cuando el tramo confirmado supera la mitad del máximo,
  se copia el tramo pendiente a `buffer.tmp`, se verifica el tamaño copiado
  y recién entonces se reemplaza el original. Si no hay espacio, se omite y
  se reintenta; un `buffer.tmp` dejado por un corte se recupera al arrancar.
- **Diagnóstico:** el comando `estado` muestra KB usados, máximo, libres y
  bytes pendientes.
- **Timestamp:** `ts_epoch` en UTC solo si NTP sincronizó (`horaValida()`
  verifica el año); si no, `null` explícito — nunca una hora falsa
- El buffer **sobrevive** reinicios y flasheos (partición LittleFS
  independiente del firmware)

### Prueba real de compactación (modo de verificación)

Para ejercitar la compactación sin esperar a llenar 208 KB, el sketch admite
un define de compilación que baja el umbral:

```powershell
arduino-cli compile `
  --fqbn "esp32:esp32:esp32:PartitionScheme=huge_app" `
  --build-path "$env:TEMP\fw_prueba" `
  --build-property "compiler.cpp.extra_flags=-DBUFFER_COMPACTAR_BYTES_PRUEBA=8192" `
  firmware\Test_MQTT_buffer

arduino-cli upload `
  -p COM7 `
  --fqbn "esp32:esp32:esp32:PartitionScheme=huge_app,UploadSpeed=115200" `
  --input-dir "$env:TEMP\fw_prueba" `
  firmware\Test_MQTT_buffer
```

Con `8192` (8 KB) el umbral se alcanza en minutos. Verificar por Monitor Serie
(115200):

- Aparece `[FS] MODO PRUEBA: umbral de compactación forzado`.
- Al superar el tramo confirmado: `[BUFFER] Compactado: tramo confirmado eliminado`.
- `estado` muestra `Pendiente` acotado y el archivo no crece sin límite.
- Tras reconectar Wi-Fi/broker, las mediciones pendientes se reenvían y el
  backend las guarda con su `ts_adquisicion` original (no se duplican).
- Prueba de corte: reiniciar el ESP32 durante una compactación; al arrancar
  debe aparecer `[BUFFER] Recuperado buffer.tmp tras corte` o el buffer debe
  seguir consistente.

**Importante:** después de la prueba, volver a flashear el build de producción
sin `-DBUFFER_COMPACTAR_BYTES_PRUEBA`, para restaurar el umbral real.

## Dependencias (versiones usadas)

| Librería | Versión | Uso |
|---|---|---|
| ArduinoJson | 7.4.3 | Ambos sketches (API `JsonDocument`) |
| WiFiManager (tzapu/tablatronix) | 2.x | ESP32 (portal cautivo y Wi-Fi) |
| PubSubClient | 2.8 | ESP32 (MQTT) |
| Adafruit BMP085 | 1.x | Nano (driver del BMP180) |
| DHT sensor library | 1.4.x | Nano (DHT22) |
| BH1750 (claws/BH1750) | 1.x | Nano (BH1750, `readLightLevel()` en lux) |

### Error: `WiFiManager.h: No such file or directory`

Falta instalar la librería **WiFiManager de tzapu**. No alcanza con el
paquete ESP32 ni con la librería `WiFi` que viene incluida.

En Arduino IDE:

1. **Herramientas → Administrar bibliotecas**.
2. Buscar `WiFiManager`.
3. Instalar **WiFiManager by tzapu** (no un fork con otro nombre).
4. Verificar que también estén `PubSubClient` y `ArduinoJson`.
5. Reiniciar Arduino IDE si el error persiste.
6. Seleccionar la placa **ESP32 Dev Module** antes de compilar.

Con `arduino-cli`:

```powershell
arduino-cli core install esp32:esp32
arduino-cli lib install WiFiManager
arduino-cli lib install PubSubClient
arduino-cli lib install ArduinoJson
arduino-cli compile --fqbn esp32:esp32:esp32 firmware\Test_MQTT_buffer
```

## Flasheo por CLI (ESP32)

El ESP32 se puede subir sin abrir el IDE. En esta placa conviene usar el
esquema `huge_app` y **115200 baudios**:

```powershell
arduino-cli compile `
  --fqbn "esp32:esp32:esp32:PartitionScheme=huge_app" `
  firmware\Test_MQTT_buffer

arduino-cli upload `
  -p COM7 `
  --fqbn "esp32:esp32:esp32:PartitionScheme=huge_app,UploadSpeed=115200" `
  firmware\Test_MQTT_buffer
```

Cambiar `COM7` por el puerto real (Administrador de dispositivos →
Puertos COM). El esquema `huge_app` es obligatorio: el firmware con TLS,
Wi-FiManager y ArduinoJson no entra en el esquema por defecto.

### Problemas frecuentes al flashear

| Mensaje | Causa y solución |
|---|---|
| `Wrong boot mode detected (0x13)` / `The chip needs to be in download mode` | La placa arrancó la aplicación en vez del bootloader. Mantener **BOOT** apretado **durante toda la subida** (no alcanza con la secuencia BOOT+EN si se suelta antes de que esptool conecte). Al terminar, soltar BOOT y pulsar EN/RST. |
| `Unable to verify flash chip connection` al cambiar de velocidad | El adaptador CP210x de esta placa no es estable a 921600. Usar `UploadSpeed=115200` en el FQBN. |
| El puerto se reinicia al abrirlo y vuelve al modo normal | Ocurre al abrir el monitor serie antes de subir. Cerrar el monitor serie y mantener BOOT durante la subida. |
| `A fatal error occurred: Could not open COMx` | Puerto ocupado por el Monitor Serie o por otra terminal. Cerrarlo y reintentar. |
| Después de subir queda en `DOWNLOAD_BOOT` | BOOT quedó apretado. Soltarlo y pulsar EN/RST una vez. |

Verificar el arranque por serie (115200) antes de dar el flasheo por bueno:
debe aparecer `[FS] LittleFS OK`, `[MQTT] Conectado` y, con `estado`,
`Buffer max` con el límite calculado.

## Payload MQTT

El ESP32 publica en `estacion/telemetria` un JSON por línea. Campos relevantes:

| Campo | Origen | Nota |
|---|---|---|
| `t_dht`, `humedad` | Nano / DHT22 | `null` si el sensor falla |
| `t_bmp`, `presion` | Nano / BMP180 | `null` si el sensor falla |
| `lux` | Nano / BH1750 | `null` si el sensor falla |
| `bmp_ok`, `dht_ok`, `lux_ok` | Nano | Salud del sensor (no se persiste) |
| `rssi` | ESP32 | Intensidad Wi-Fi en dBm |
| `ip_esp32`, `red_ssid` | ESP32 | Metadatos (no se persisten) |
| `ts_epoch` | ESP32 / NTP | UTC en segundos; `null` si no hubo NTP válido |
| `t_chip` | ESP32 | `temperatureRead()` del SoC, en °C. **Orientativo** (±5 °C), sube con Wi-Fi: no es temperatura ambiente |

## Verificación post-flasheo

1. Monitor serie del Nano (9600): un JSON por línea cada 3 s con
   `bmp_ok`/`dht_ok`/`lux_ok` y la clave `lux` (null si el sensor falló).
2. Monitor serie del ESP32 (115200): `[CFG] Wi-Fi ...`, `[MQTT] Broker: ...`,
   `[MQTT] Conectado`, encolados y publicaciones. Con el build de prueba de
   compactación también debe aparecer `[FS] MODO PRUEBA...`.
3. Suscribirse al **mismo broker** configurado en el portal, p. ej.:
   `mosquitto_sub -h broker.hivemq.com -p 8883 --capath /etc/ssl/certs -t "estacion/telemetria" -v`
   (en Windows, con `-p 1883` contra un broker propio sin TLS). Verificar
   JSON con `ts_epoch` razonable (~1.79e9) y clave `t_chip`.
4. Confirmar en `http://127.0.0.1:8000/health` que `broker` coincide con el
   del portal y `mqtt` dice `conectado`.
5. Confirmar que la medición viva trae `t_chip` y que aparece en el dashboard
   (tarjeta “Temperatura del chip ESP32”) y en SQLite (`mediciones.t_chip`).
6. Prueba de resiliencia: desconectar el broker o la Wi-Fi, verificar
   acumulación en el buffer, reactivar y confirmar el reenvío con
   `ts_adquisicion` original en la base de datos.
