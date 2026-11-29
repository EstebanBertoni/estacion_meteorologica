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
| `Test_Nano_sensores.ino` | Arduino Nano | Lectura BMP180 + DHT22 + BH1750, validación de rangos físicos, reporte de salud (`bmp_ok`, `dht_ok`, `lux_ok`). Envía `lux` en lux. Cadencia: 3 s (mínimo del DHT22: 2 s) |
| `Test_MQTT_buffer.ino` | ESP32 | Pasarela serial→MQTT con **buffer local en LittleFS** (log + cursor), portal cautivo, NTP, TLS opcional y reconexiones no bloqueantes |

## Configuración (sin reflashear)

`Test_MQTT_buffer.ino` **no usa `credentials.h`**. Al arrancar:

1. Intenta conectarse a la Wi-Fi guardada.
2. Si no puede, levanta el AP **`EstacionMeteo-Config`** (portal cautivo).
3. En el portal se cargan: SSID/contraseña Wi-Fi y los parámetros MQTT
   (`host`, `puerto`, `usuario`, `password`, `TLS 1/0`).
4. Al guardar, los parámetros MQTT se escriben en `Preferences` (NVS) y
   sobreviven reinicios y flasheos. Las credenciales Wi-Fi las guarda
   WiFiManager.

Valores iniciales del portal: `broker.hivemq.com`, puerto `8883`, TLS `1`,
usuario y password vacíos. Es un broker público: sirve para desarrollo,
pero **cualquiera puede suscribirse**. Para un despliegue privado, cargar
un broker propio con autenticación.

Para volver a abrir el portal sin reiniciar, enviar `config` por el Monitor
Serie del ESP32 (115200 baud). El portal se cierra solo a los 180 s.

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

Los archivos `credentials.h`, `ca_cert.h` y `backend/credentials.py` están
en `.gitignore`: **nunca subirlos al repositorio**.

## Cableado

| Nano | ESP32 | Nota |
|---|---|---|
| TX (pin 1) | RX2 = GPIO 16 | Cruzado: TX de uno → RX del otro |
| RX (pin 0) | TX2 = GPIO 17 | |
| GND | GND | **Obligatorio**: referencia común |

- BMP180: I2C (SDA/SCL a A4/A5 del Nano), alimentación 3.3/5 V según módulo
- BH1750: comparte I2C (A4/A5), dirección `0x23` con ADDR a GND (si ADDR
  queda a 3.3 V usa `0x5C`). Alimentación 3.3 V del módulo; modo continuo
  de alta resolución, ~1 lux de resolución
- DHT22: datos al GPIO 2 del Nano, resistencia pull-up de 10 kΩ entre
  datos y VCC (muchos módulos la traen integrada)

## Buffer del ESP32 (LittleFS)

Log apend-only (`/buffer.log`) + cursor (`/cursor.txt`) con la posición
del próximo mensaje sin confirmar. Flujo:

```
medición → encolar en flash → publish() → si OK: avanzar cursor
                                └→ si falla: el mensaje queda en el buffer
```

- **Capacidad:** ~900 KB ≈ 4.500 mediciones ≈ 3,75 h sin conexión (a 3 s)
- **Política de buffer lleno:** se descarta la medición NUEVA (FIFO — la
  continuidad del histórico tiene prioridad sobre la frescura)
- **Compactación:** al superar 256 KB de tramo confirmado, se reescribe
  el archivo sin el tramo ya enviado
- **Timestamp:** `ts_epoch` en UTC solo si NTP sincronizó (`horaValida()`
  verifica el año); si no, `null` explícito — nunca una hora falsa
- El buffer **sobrevive** reinicios y flasheos (partición LittleFS
  independiente del firmware)

## Dependencias (versiones usadas)

| Librería | Versión | Uso |
|---|---|---|
| ArduinoJson | 7.4.3 | Ambos sketches (API `JsonDocument`) |
| WiFiManager (tzapu/tablatronix) | 2.x | ESP32 (portal cautivo y Wi-Fi) |
| PubSubClient | 2.8 | ESP32 (MQTT) |
| Adafruit BMP085 | 1.x | Nano (driver del BMP180) |
| DHT sensor library | 1.4.x | Nano (DHT22) |
| BH1750 (claws/BH1750) | 1.x | Nano (BH1750, `readLightLevel()` en lux) |

## Verificación post-flasheo

1. Monitor serie del Nano (9600): un JSON por línea cada 3 s con
   `bmp_ok`/`dht_ok`/`lux_ok` y la clave `lux` (null si el sensor falló)
2. Monitor serie del ESP32 (115200): `[CFG] Wi-Fi ...`, `[MQTT] Broker: ...`,
   `[MQTT] Conectado`, encolados y publicaciones
3. Suscribirse al **mismo broker** configurado en el portal, p. ej.:
   `mosquitto_sub -h broker.hivemq.com -p 8883 --capath /etc/ssl/certs -t "estacion/telemetria" -v`
   (en Windows, con `-p 1883` contra un broker propio sin TLS). Verificar
   JSON con `ts_epoch` razonable (~1.79e9).
4. Confirmar en `http://127.0.0.1:8000/health` que `broker` coincide con el
   del portal y `mqtt` dice `conectado`
5. Prueba de resiliencia: desconectar el broker o la Wi-Fi, verificar
   acumulación en el buffer, reactivar y confirmar el reenvío con
   `ts_adquisicion` original en la base de datos
