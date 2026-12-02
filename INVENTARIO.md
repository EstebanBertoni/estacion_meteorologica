# Inventario de archivos del proyecto

Actualizado: 2026-12-02. Se listan las rutas absolutas trabajadas, excluyendo el contenido interno de `.git`.

## 1. Repo de código — `C:\Users\esteb\Desktop\estacion_meteo`

**47 archivos en disco · 29 versionados por Git · 18 ignorados/generados**

```
estacion_meteo/
├─ .gitignore                              [git]
├─ README.md                               [git]
├─ .vscode/
│  └─ settings.json                        [local / ignorado]
├─ backend/
│  ├─ credentials.py                       [local / ignorado — secreto]
│  ├─ estacion_meteo.db                    [local / ignorado — base de datos]
│  ├─ main.py                              [git]
│  ├─ credentials.py.example               [git]
│  ├─ main.spec                            [git]
│  ├─ requirements.txt                     [git]
│  ├─ test_ingesta.py                      [git]
│  ├─ logs/
│  │  └─ backend.log                       [local / ignorado]
│  ├─ __pycache__/                         [generado]
│  │  ├─ credentials.cpython-312.pyc
│  │  └─ main.cpython-312.pyc
│  └─ funciones/
│     ├─ __init__.py                       [git]
│     ├─ alerta.py                         [git]
│     ├─ consultar_datos.py                [git] ← agregados diarios pendientes
│     ├─ database.py                       [git]
│     ├─ openmeteo.py                      [git]
│     ├─ sucriber.py                       [git]
│     ├─ test.py                           [git]
│     ├─ sounds/
│     │  └─ freesound_community-eas-alarm-81032.mp3  [git]
│     └─ __pycache__/                      [generado]
│        ├─ __init__.cpython-312.pyc
│        ├─ alerta.cpython-312.pyc
│        ├─ database.cpython-312.pyc
│        ├─ metar.cpython-312.pyc
│        ├─ openmeteo.cpython-312.pyc
│        └─ sucriber.cpython-312.pyc
├─ docs/
│  ├─ ARQUITECTURA.md                      [git]
│  └─ MQTT_NUBE.md                         [git]
├─ firmware/
│  ├─ README.md                            [git]
│  ├─ credentials.h.example                [git]  # legacy
│  ├─ ca_cert.h.example                    [git]
│  ├─ Test_MQTT_buffer/
│  │  ├─ Test_MQTT_buffer.ino              [git]
│  │  ├─ wifi_redes.h.example              [git]
│  │  └─ wifi_redes.h                      [local / ignorado — claves Wi-Fi]
│  ├─ Test_Nano_sensores.ino               [git]
│  └─ Test_I2C_scanner.ino                 [git]
└─ frontend/
   ├─ app.js                               [git]
   ├─ index.html                           [git]
   ├─ style.css                            [git]
   └─ assets/
      └─ cloud-sun.svg                     [git]
```

Los archivos **no versionados** incluyen `backend/credentials.py`, `backend/estacion_meteo.db`, `backend/logs/backend.log`, `firmware/Test_MQTT_buffer/wifi_redes.h`, `.vscode/settings.json` y los `.pyc` de `__pycache__`.

## 2. Repo de datos — `C:\Users\esteb\Desktop\meteo\estacion_meteorologica_datos`

**3 archivos, los 3 versionados**

```
estacion_meteorologica_datos/
├─ README.md
├─ datos.csv
└─ docs/
   └─ VALIDACION.md
```

## 3. Desarrollo Arduino Nano — `C:\Users\esteb\Desktop\meteo\Test_ArduinoNano_MQTT`

**1 archivo. No es repositorio Git.**

```
Test_ArduinoNano_MQTT/
└─ Test_ArduinoNano_MQTT.ino
```

## 4. Desarrollo ESP32 — `C:\Users\esteb\Desktop\meteo\Test_MQTT`

**2 archivos. No es repositorio Git.**

```
Test_MQTT/
├─ credentials.h        ← secreto local (WiFi/MQTT); no subir al repo
└─ Test_MQTT.ino
```

## Totales

| Ubicación | Archivos | Estado Git |
|---|---:|---|
| `Desktop\estacion_meteo` (código) | 47 | 29 versionados + 18 ignorados/generados |
| `Desktop\meteo\estacion_meteorologica_datos` | 3 | 3 versionados |
| `Desktop\meteo\Test_ArduinoNano_MQTT` | 1 | No es repo |
| `Desktop\meteo\Test_MQTT` | 2 | No es repo |
| **Total** | **53** | — |
