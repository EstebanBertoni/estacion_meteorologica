# Inventario de archivos del proyecto

Actualizado: 2026-12-04. Se listan las rutas absolutas trabajadas, excluyendo el
contenido interno de `.git`. Los artefactos repetidos (copias `.db`, `.pyc`,
logs) se agrupan por carpeta para que el inventario no quede obsoleto en cada
ejecución.

> `[git]` = versionado o destinado a versionarse. `hardware/` todavía está sin
> commitear. `tests/` es un banco de pruebas local excluido con
> `.git/info/exclude`: no se versiona y no se cuenta en este inventario.

## 1. Repo de código y hardware — `C:\Users\esteb\Desktop\estacion_meteo`

**142 archivos en disco · 104 en Git (32 ya versionados + 72 nuevos de
`hardware/`) · 38 ignorados/generados**

```
estacion_meteo/
├─ .gitignore                              [git]
├─ README.md                               [git]
├─ INVENTARIO.md                           [git]
├─ .vscode/
│  └─ settings.json                        [local / ignorado]
├─ backend/
│  ├─ credentials.py                       [local / ignorado — secreto]
│  ├─ credentials.py.example               [git]
│  ├─ estacion_meteo.db                    [local / ignorado — base de datos]
│  ├─ main.py                              [git]
│  ├─ main.spec                            [git]
│  ├─ requirements.txt                     [git]
│  ├─ test_ingesta.py                      [git]
│  ├─ backups/                             [local / ignorado] 8 copias .db
│  ├─ logs/                                [local / ignorado] backend.log + auditoria.log + bitacora_estacion.txt
│  ├─ __pycache__/                         [generado] 3 .pyc
│  └─ funciones/
│     ├─ __init__.py                       [git]
│     ├─ alerta.py                         [git]
│     ├─ auth.py                           [git]
│     ├─ consultar_datos.py                [git]
│     ├─ database.py                       [git]
│     ├─ openmeteo.py                      [git]
│     ├─ siga.py                           [git]
│     ├─ sistema.py                        [git]
│     ├─ sucriber.py                       [git]
│     ├─ test.py                           [git]
│     ├─ sounds/
│     │  └─ freesound_community-eas-alarm-81032.mp3  [git]
│     └─ __pycache__/                      [generado] 9 .pyc
├─ docs/
│  ├─ ARQUITECTURA.md                      [git]
│  ├─ MQTT_NUBE.md                         [git]
│  └─ PENDIENTES.md                        [git]
├─ firmware/
│  ├─ README.md                            [git]
│  ├─ ca_cert.h.example                    [git]
│  ├─ credentials.h.example                [git] (legacy)
│  ├─ Test_I2C_scanner.ino                 [git]
│  ├─ Test_Nano_sensores.ino               [git]
│  └─ Test_MQTT_buffer/
│     ├─ Test_MQTT_buffer.ino              [git]
│     ├─ wifi_redes.h.example              [git]
│     └─ wifi_redes.h                      [local / ignorado — claves Wi-Fi]
├─ frontend/
│  ├─ app.js                               [git]
│  ├─ index.html                           [git]
│  ├─ style.css                            [git]
│  └─ assets/
│     └─ cloud-sun.svg                     [git]
├─ hardware/
│  ├─ README.md                            [git]
│  ├─ COMPRAS.md                           [git]
│  ├─ kicad/
│  │  ├─ README.md                         [git]
│  │  ├─ gen_fp.py                         [git]
│  │  ├─ gen_sch.py                        [git]
│  │  ├─ gen_pcb.py                        [git]
│  │  ├─ verificar_netlist.py              [git]
│  │  ├─ estacion.kicad_sym                [git]
│  │  ├─ estacion.pretty/
│  │  │  └─ ESP32_DevKit_38pin.kicad_mod   [git]
│  │  ├─ __pycache__/                      [generado] 1 .pyc
│  │  ├─ gateway/
│  │  │  ├─ gateway.kicad_pro              [git]
│  │  │  ├─ gateway.kicad_sch              [git]
│  │  │  ├─ gateway.kicad_pcb              [git]
│  │  │  ├─ fp-lib-table                   [git]
│  │  │  ├─ sym-lib-table                  [git]
│  │  │  ├─ gateway.net                    [generado]
│  │  │  ├─ erc.rpt                        [generado]
│  │  │  ├─ drc.rpt                        [generado]
│  │  │  ├─ gateway.kicad_prl              [local / ignorado]
│  │  │  └─ ~gateway.kicad_pro.lck         [local / ignorado]
│  │  └─ garita/
│  │     ├─ garita.kicad_pro               [git]
│  │     ├─ garita.kicad_sch               [git]
│  │     ├─ garita.kicad_pcb               [git]
│  │     ├─ fp-lib-table                   [git]
│  │     ├─ sym-lib-table                  [git]
│  │     ├─ garita.net                     [generado]
│  │     ├─ erc.rpt                        [generado]
│  │     ├─ drc.rpt                        [generado]
│  │     ├─ garita.kicad_prl               [local / ignorado]
│  │     └─ ~garita.kicad_pro.lck          [local / ignorado]
│  ├─ mecanica/
│  │  ├─ README.md                         [git]
│  │  ├─ mecanica_lib.py                   [git]
│  │  ├─ gen_piezas.py                     [git]
│  │  ├─ gen_plantillas.py                 [git]
│  │  ├─ gen_planos.py                     [git]
│  │  ├─ parametros.json                   [git]
│  │  ├─ __pycache__/                      [generado] 2 .pyc
│  │  └─ stl/
│  │     ├─ bandeja_gateway.stl            [git]
│  │     ├─ bandeja_garita.stl             [git]
│  │     ├─ domo_base.stl                  [git]
│  │     ├─ domo_aro.stl                   [git]
│  │     ├─ garita_base.stl                [git]
│  │     ├─ garita_camara.stl              [git]
│  │     ├─ garita_plato.stl               [git]
│  │     ├─ garita_separador_12.stl        [git]
│  │     ├─ garita_separador_9.stl         [git]
│  │     ├─ garita_tapa.stl                [git]
│  │     ├─ placa_adaptador_mastil.stl     [git]
│  │     ├─ soporte_dht22.stl              [git]
│  │     ├─ soporte_bmp180.stl             [git]
│  │     ├─ torre_base.stl                 [git]
│  │     ├─ torre_tubo.stl                 [git]
│  │     └─ torre_tapa.stl                 [git]
│  └─ fabricacion/
│     ├─ esquematicos/
│     │  ├─ gateway.pdf                    [git]
│     │  └─ garita.pdf                     [git]
│     ├─ plantillas/
│     │  ├─ plantilla_caja_gateway.pdf     [git]
│     │  ├─ plantilla_caja_garita.pdf      [git]
│     │  ├─ plantilla_pcb_gateway.pdf      [git]
│     │  └─ plantilla_pcb_garita.pdf       [git]
│     ├─ planos/
│     │  ├─ plano_garita.pdf               [git]
│     │  ├─ plano_domo.pdf                 [git]
│     │  └─ plano_cajas.pdf                [git]
│     ├─ gateway/
│     │  ├─ gateway_gerbers.zip            [git]
│     │  └─ gerbers/                       [git] 10 archivos + job
│     └─ garita/
│        ├─ garita_gerbers.zip             [git]
│        └─ gerbers/                       [git] 10 archivos + job
```

Los archivos de `gerbers/` son: `-F_Cu`, `-B_Cu`, `-F_Silkscreen`,
`-B_Silkscreen`, `-F_Mask`, `-B_Mask`, `-Edge_Cuts`, `.drl`, `-drl_map.pdf` y
`-job.gbrjob`.

Los archivos **no versionados** son: `backend/credentials.py`,
`backend/estacion_meteo.db`, `backend/backups/*.db`, `backend/logs/*.log`,
`backend/**/__pycache__/*.pyc`,
`firmware/Test_MQTT_buffer/wifi_redes.h`, `.vscode/settings.json`, y los
`__pycache__`, `.kicad_prl`, `.lck`, `.rpt` y `.net` de `hardware/`.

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
| `Desktop\estacion_meteo` (código + hardware) | 142 | 32 versionados + 72 nuevos + 38 ignorados/generados |
| `Desktop\meteo\estacion_meteorologica_datos` | 3 | 3 versionados |
| `Desktop\meteo\Test_ArduinoNano_MQTT` | 1 | No es repo |
| `Desktop\meteo\Test_MQTT` | 2 | No es repo |
| **Total** | **148** | — |
