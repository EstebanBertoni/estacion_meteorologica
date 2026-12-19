# Hardware — Estación Meteorológica IoT

Documentación del hardware físico: dos placas THT, las cajas estancas IP65, la
garita de radiación y el domo del BH1750. Todo el diseño es **through-hole con
zócalos**: el Arduino Nano y el ESP32 se enchufan, no se sueldan.

> El firmware y el contrato de datos viven en
> [`../firmware/README.md`](../firmware/README.md) y
> [`../docs/ARQUITECTURA.md`](../docs/ARQUITECTURA.md). Este documento describe
> el soporte físico, no el software.

## 1. Conjunto

```mermaid
flowchart LR
    subgraph GARITA["Caja garita IP65 (Nano)"]
        NANO["Arduino Nano<br/>zócalo 2x15"]
        DHT["DHT22<br/>cámara Ø38"]
        BMP["BMP180 GY-68<br/>cámara Ø38"]
    end
    subgraph GW["Caja gateway IP65 (ESP32)"]
        ESP["ESP32 DevKit 38p<br/>zócalo 2x19"]
        PSU["Fuente 5 V<br/>borna + fusible"]
    end
    BH["BH1750 GY-302<br/>domo estanco"]
    PSU -->|"5 V"| ESP
    PSU -->|"5 V por enlace"| NANO
    NANO -->|"UART 9600, 5 cables"| ESP
    BH -->|"I2C (4 hilos)"| NANO
    DHT --> NANO
    BMP --> NANO
```

- **Placa `garita` (120 × 80 mm)**: Nano, DHT22, BMP180, conector del BH1750 y
  selector de tensión del BH1750. Va dentro de una caja IP65 de **150 × 100 ×
  70 mm**. La bandeja impresa (136 × 86 mm) deja **2 mm por lado** dentro del
  interior de 140 × 90 mm: entra justa y el cableado pasa por arriba y por
  abajo, no a los costados.
- **Placa `gateway` (160 × 100 mm)**: ESP32, protecciones de alimentación,
  borna de 5 V y enlace UART. Va dentro de una caja IP65 de **200 × 120 ×
  75 mm**; la bandeja de 180 × 100 mm deja **5 mm por lado** en el interior de
  190 × 110 mm.
- **Garita de radiación**: 7 platos Ø160 mm, base, tapa Ø170 mm y cámara central
  Ø38 mm. Protege DHT22 y BMP180 del sol y la lluvia sin encerrar el aire.
- **Domo del BH1750**: base Ø76 mm con ventana acrílica Ø60 mm, junta tórica,
  difusor de PTFE y prensaestopas PG7. Se monta sobre una torre de 20 × 20 mm
  en la tapa de la garita, para que el sensor no quede a la sombra de los platos.
- **Alimentación**: 5 V CC por USB o fuente de pared/DIN. **No hay solar ni PoE.**
- **Mástil**: caño de **Ø40 mm (1½") × 2 m** de acero galvanizado o inox,
  sujeto con **2 abrazaderas tipo U de M8**. La garita se centra a **1.5 m**;
  si el mástil va a piso, agregar 0.5 m bajo tierra.

La altura total de la garita con torre y domo es de unos **259 mm** sobre la base.

## 2. Estructura del directorio

```
hardware/
  README.md                  este documento
  COMPRAS.md                 lista de materiales a comprar
  kicad/                     fuentes y scripts de las dos placas
    gen_fp.py                huella del ESP32 (filas a 22.86 mm)
    gen_sch.py               símbolos, nets y esquemáticos
    gen_pcb.py               colocación, contorno, planos y ruteo
    verificar_netlist.py     netlist vs PCB
    estacion.kicad_sym       biblioteca de símbolos
    estacion.pretty/         huellas propias
    gateway/  garita/        proyectos KiCad y reportes ERC/DRC
  mecanica/                  fuentes y scripts de las piezas imprimibles
    mecanica_lib.py          parámetros y geometría común
    gen_piezas.py            exporta los STL
    gen_plantillas.py        plantillas 1:1 de cajas y PCB
    gen_planos.py            planos de conjunto
    parametros.json          medidas usadas (trazabilidad)
    stl/                     piezas listas para laminar
  fabricacion/
    esquematicos/            PDF de los esquemáticos
    gateway/gerbers/         Gerbers + drill del gateway
    garita/gerbers/          Gerbers + drill de la garita
    gateway/gateway_gerbers.zip
    garita/garita_gerbers.zip
    plantillas/              PDF 1:1 para perforar y verificar
    planos/                  planos de conjunto
```

## 3. Placas

### 3.1 Gateway

| Bloque | Componentes | Nota |
|---|---|---|
| Entrada 5 V | J1 borna 5.08 mm, F1 portafusible 5×20 + fusible 1 A | `VIN_F` antes del fusible |
| Protecciones | D1 1N5822 (cátodo a +5V, ánodo a GND), D2 SA5.0A (DO-15) | D1 es crowbar contra inversión; D2 recorta transitorios. Ambos THT |
| Filtrado | C1 1000 µF/16 V, C2 100 nF | |
| Indicador | R3 1 kΩ + D3 LED verde | |
| Enlace | J2 JST XH 5p, R1 10 kΩ, R2 20 kΩ, R4 330 Ω | divisor 5 V→3.3 V y serie del TX del ESP32 |
| I2C auxiliar | J3 JST XH 4p (+3V3) | opcional, para un sensor extra |
| Módulo | U1 ESP32 DevKit 38 pines, zócalo 2×19 | filas a **22.86 mm** |
| Montaje | H1–H4 M3 | sobre bandeja impresa |

### 3.2 Garita

| Bloque | Componentes | Nota |
|---|---|---|
| Enlace | J1 JST XH 5p | mismo pinout que J2 del gateway |
| DHT22 | J2 JST XH 3p, R1 10 kΩ | pull-up a +5 V; si el módulo ya trae, dejar una sola |
| BMP180 | J3 JST XH 4p (+5 V) | GY-68 con regulador y level shifter |
| BH1750 | J4 JST XH 4p, JP1 1×3 | JP1 elige 5 V (1-2) o 3.3 V (2-3) |
| I2C | R2, R3 4.7 kΩ a +3V3 | pull-ups de la placa |
| Filtrado | C1 10 µF, C2 100 nF | |
| Indicador | R4 1 kΩ + D1 LED verde | |
| Módulo | U1 Arduino Nano, zócalo 2×15 | |
| Montaje | H1–H4 M3 | sobre bandeja impresa |

## 4. Pinout

### 4.1 Enlace UART (cable de 5 hilos, 1:1)

| Hilo | Gateway J2 | Garita J1 | Función |
|---|---|---|---|
| 1 | +5V | +5V | Alimentación del Nano |
| 2 | GND | GND | Referencia común |
| 3 | NANO_TX | NANO_TX | Nano TX (pin 1, D1) → R1/R2 → ESP32 GPIO16 (RX2) |
| 4 | NANO_RX | NANO_RX | ESP32 GPIO17 (TX2) → R4 330 Ω → Nano RX (pin 2, D0) |
| 5 | GND | GND | Segundo retorno de masa |

- El TX del Nano es de 5 V: el divisor 10 kΩ/20 kΩ lo baja a **3.33 V**.
- El TX del ESP32 es de 3.3 V y va directo (con 330 Ω) al RX del Nano; el
  ATmega328P a 5 V reconoce como alto desde ~3.0 V.
- El cable debe ser corto (≤ 2 m) y con los dos GND conectados.

> **Al programar el Nano con USB**, desconectar J1 o apagar la fuente del
> gateway. Así se evita realimentar el puerto USB a través del pin 5V del Nano
> en clones que no traen diodo de bloqueo.

### 4.2 Arduino Nano (numeración oficial del módulo)

| Pin | Nombre | Uso |
|---|---|---|
| 1 | D1 / TX | NANO_TX |
| 2 | D0 / RX | NANO_RX |
| 4 | GND | GND |
| 5 | D2 | DHT_DATA |
| 17 | 3V3 | Pull-ups I2C y JP1 (3.3 V) |
| 23 | A4 / SDA | SDA |
| 24 | A5 / SCL | SCL |
| 27 | 5V | +5V del enlace |
| 29 | GND | GND |

### 4.3 ESP32 DevKit 38 pines

| Pin | Nombre | Uso |
|---|---|---|
| 1 | 3V3 | +3V3 (solo pull-ups / J3) |
| 14, 32, 38 | GND | GND |
| 19 | VIN / 5V | +5V |
| 27 | GPIO16 / RX2 | ESP_RX (desde el Nano) |
| 28 | GPIO17 / TX2 | NANO_RX_ESP (hacia el Nano) |
| 33 | GPIO21 | I2C_SDA |
| 36 | GPIO22 | I2C_SCL |

La fila derecha del módulo, de arriba (pin 38) a abajo (pin 20), es:
`GND, GPIO23, GPIO22, GPIO1/TX0, GPIO3/RX0, GPIO21, GND, GPIO19, GPIO18,
GPIO5, GPIO17/TX2, GPIO16/RX2, GPIO4, GPIO0, GPIO2, GPIO15, GPIO8, GPIO7,
GPIO6`. **Verificar la serigrafía del módulo real antes de enchufarlo.**

### 4.4 Conectores de sensores

| Placa | Conector | Pin 1 | Pin 2 | Pin 3 | Pin 4 | Pin 5 |
|---|---|---|---|---|---|---|
| Gateway | J2 enlace | +5V | GND | NANO_TX | NANO_RX | GND |
| Gateway | J3 I2C aux | +3V3 | GND | SDA | SCL | — |
| Garita | J1 enlace | +5V | GND | NANO_TX | NANO_RX | GND |
| Garita | J2 DHT22 | +5V | DATA | GND | — | — |
| Garita | J3 BMP180 | +5V | GND | SDA | SCL | — |
| Garita | J4 BH1750 | BH_VCC | GND | SDA | SCL | — |

> En esta placa, **pin 3 = SDA y pin 4 = SCL** en los conectores I2C. Muchos
> módulos GY-68/GY-302 tienen el orden VCC, GND, SCL, SDA. No usar un cable
> Dupont recto: armar el cable según la serigrafía del módulo.

`JP1`: **1-2 = 5 V**, **2-3 = 3.3 V** para el BH1750. Dejar el jumper puesto,
nunca flotante.

## 5. Alimentación, protecciones e I2C

- Entrada: **5 V CC regulados** (USB o fuente). No conectar 12 V.
- F1 (1 A) protege la pista y el conector; D1 (1N5822) deriva una inversión
  de polaridad y hace saltar el fusible; D2 (SA5.0A) recorta picos; C1
  sostiene la tensión.
- D1 y D2 son **through-hole**: 1N5822 en DO-201AD y SA5.0A en DO-15. No usar
  SS34 ni SMAJ5.0A (son SMA/DO-214AC, SMD) en estas huellas.
- El ESP32 se alimenta por su pin VIN/5V. Su regulador interno genera 3.3 V.
- El Nano se alimenta por el pin 5V del enlace; su regulador genera 3.3 V para
  las pull-ups.
- La masa es común en todo el conjunto. **No** hay aislación galvánica.
- I2C corto y a 100 kHz. La placa de la **garita** ya trae pull-ups de 4.7 kΩ
  a 3.3 V; el conector I2C auxiliar del gateway **no** las lleva (usar un
  módulo que traiga las suyas o agregarlas en el cable).
  - GY-68 (BMP180): suele traer regulador y level shifter; tolera 5 V.
  - GY-302 (BH1750): verificar el módulo. Si es solo 3.3 V, poner JP1 en 2-3
    y **retirar las pull-ups del módulo** para que el bus no suba a 5 V.
  - No dejar el pin ADDR del BH1750 flotante: a GND = `0x23`, a VCC = `0x5C`.
    El firmware autodetecta ambas direcciones.
- `t_chip` del ESP32 es la temperatura interna del SoC: **orientativa**, no es
  temperatura ambiente.

## 6. Lista de materiales

### 6.1 Componentes de las placas

| Ref | Valor | Huella / nota | Gateway | Garita |
|---|---|---|---|---|
| U1 | ESP32 DevKit 38p | zócalo hembra 2×19 + tira macho | 1 | — |
| U1 | Arduino Nano | zócalo hembra 2×15 + tira macho | — | 1 |
| J1 | Borna 5.08 mm 2p | Phoenix MKDS 1.5/2-5.08 | 1 | — |
| J1 | JST XH 5p vertical | enlace | — | 1 |
| J2 | JST XH 5p / 3p | enlace / DHT22 | 1 | 1 |
| J3 | JST XH 4p vertical | I2C aux / BMP180 | 1 | 1 |
| J4 | JST XH 4p vertical | BH1750 | — | 1 |
| JP1 | Tira 1×3 2.54 mm + jumper | selector VCC BH | — | 1 |
| F1 | Portafusible 5×20 + fusible 1 A | clip Littelfuse 111 | 1 | — |
| D1 | 1N5822 (Schottky 3 A/40 V) | DO-201AD | 1 | — |
| D1 | LED verde 5 mm | indicador | — | 1 |
| D2 | SA5.0A (TVS 500 W/5 V) | DO-15 | 1 | — |
| D3 | LED verde 5 mm | indicador | 1 | — |
| C1 | 1000 µF / 16 V | radial D8 P3.5 | 1 | — |
| C1 | 10 µF / 16 V | radial D8 P3.5 | — | 1 |
| C2 | 100 nF | disco P5 | 1 | 1 |
| R1 | 10 kΩ | axial 0207 | 1 (divisor) | 1 (DHT) |
| R2 | 20 kΩ | axial 0207 | 1 (divisor) | — |
| R2, R3 | 4.7 kΩ | axial 0207 | — | 2 (I2C) |
| R3 | 1 kΩ | axial 0207 | 1 (LED) | — |
| R4 | 330 Ω / 1 kΩ | axial 0207 | 1 (serie RX, 330 Ω) | 1 (LED, 1 kΩ) |
| H1–H4 | Tornillo M3×8 a inserto | agujero Ø3.2 | 4 | 4 |

### 6.2 Módulos y accesorios

| Ítem | Cant. | Nota |
|---|---|---|
| DHT22 (AM2302) | 1 | **módulo de 3 pines** con pull-up; si no trae, R1 de la placa |
| BMP180 GY-68 | 1 | módulo con regulador y level shifter (tolera 5 V) |
| BH1750 GY-302 | 1 | módulo de 4 pines; verificar tensión y dejar ADDR definido |
| Cajas IP65 | 2 | **gateway 200×120×75**, **garita 150×100×70**; verificar la unidad real |
| Mástil | 1 | **Ø40 mm (1½") × 2 m**, galvanizado o inox |
| Abrazaderas de mástil | 2 | tipo U de M8 para Ø40 mm |
| Prensaestopas PG7 | 6 | 2 gateway + 3 garita + 1 domo |
| Prensaestopas PG9 | 2 | 1 gateway + 1 garita |
| Cable 5 hilos | 1 | enlace, ≤ 2 m, con dos GND |
| Cable 4 hilos apantallado | 1 | I2C al domo |
| Cable 3/4 hilos | 2 | DHT22 y BMP180 |
| Desecante | 3 sobres | una caja + otra + domo |
| Silicona neutra | 1 | sellado de prensaestopas |
| Tornillería inox A2/A4 | — | M3, M4, tuercas y arandelas |

La lista de compra consolidada, con cantidades y alternativa por ítem, está en
[`COMPRAS.md`](COMPRAS.md).

### 6.3 Piezas impresas

Ver [`mecanica/README.md`](mecanica/README.md) para cantidades, orientación y
parámetros de impresión.

## 7. Mecánica, IP65 y montaje

### 7.1 Cajas estancas

- Medidas elegidas: **gateway 200 × 120 × 75 mm** y **garita 150 × 100 × 70
  mm**, ambas IP65 con tapa y junta. Son medidas estándar de cajas de
  derivación; antes de perforar, medir la unidad real y comparar con
  `mecanica/parametros.json`. Si cambia el modelo, actualizar `P` y regenerar
  plantillas y planos.
- **Perforar solo la cara inferior** (la que queda hacia abajo). **No perforar
  la tapa**: por ahí entra agua.
- Usar las plantillas 1:1 de `fabricacion/plantillas/`, imprimiendo al 100 %
  y verificando la regla de 100 mm antes de taladrar.
- Brocas: **PG7 = Ø12.5 mm**, **PG9 = Ø15.2 mm**. Broca escalonada, desbarbar
  y probar el prensaestopas en un retazo.
- Todos los cables con **gota de goteo** hacia abajo antes de entrar.
- Sellado: junta del prensaestopas + silicona neutra si hace falta. No usar
  silicona ácida sobre electrónica.
- Desecante dentro de cada caja; renovarlo en cada mantenimiento.

### 7.2 Garita de radiación

- 7 platos Ø160 mm con paso de 12 mm (9 mm libres entre platos); la cámara
  central Ø38 mm sobresale 80 mm.
- La base lleva la placa adaptadora de mástil (140×90 mm) con 4 M4 y **dos
  abrazaderas tipo U de M8** para un mástil de **Ø40 mm (1½") × 2 m**.
- Altura de montaje: garita centrada a **1.5 m**; el domo queda a ~1.76 m. Si
  el mástil se ancla al piso, enterrar 0.5 m adicionales (2.5 m en total).
- La caja de la garita va **debajo de la garita**, sobre el mismo mástil y con
  los prensaestopas hacia abajo. El gateway va cerca de la fuente de 5 V; el
  cable de enlace no debe superar 2 m.
- La tapa Ø170 mm no se perfora; sobre ella va la torre del domo.
- Las ranuras de la cámara se orientan al **norte** y el conjunto se monta
  vertical, sin sombras sobre el domo.
- Los soportes de DHT22 y BMP180 entran a presión dentro de la cámara; si
  quedan flojos, una gota de silicona neutra.
- Varillas M3 inox de 110 mm; tuercas y arandelas inox. Ajustar en cruz.

### 7.3 Domo del BH1750

- Base Ø76×26 mm, ventana acrílica UV Ø60×3 mm, aro de apriete, junta tórica
  Ø58×2 mm y difusor de PTFE Ø40×2 mm.
- El aro aprieta la ventana contra la junta; no pegar si se quiere poder
  limpiar la ventana.
- El cable sale por un PG7 lateral con gota de goteo.
- El domo se fija a la torre con 4 M4 desde el interior, con tuercas por
  debajo de la tapa de la torre.
- Mantener la ventana limpia y horizontal. El PTFE difunde la luz; la lectura
  es **lux orientativo**, no irradiancia calibrada.

### 7.4 Seguridad eléctrica y climática

- **Rayos/sobretensiones:** no instalar el mástil como punto alto aislado.
  Un mástil de estación meteo no reemplaza un pararrayos. La protección
  (puesta a tierra del mástil, equipotencialidad y protector de sobretensión
  en la alimentación) debe evaluarla un electricista matriculado.
- **Alimentación exterior:** línea dedicada, canalización/cable apto para
  exterior, protección térmica/disyuntor y caja estanca. No usar zapatillas
  ni alargues improvisados.
- **UPS:** ubicarla en lugar ventilado (no en gabinete estanco); el calor
  degrada la batería. Conectar a la UPS solo los equipos críticos
  (router/modem, backend, fuente del ESP32). Conmutación típica:
  line-interactive 2–6 ms / online 0 ms.
- **Mantenimiento ante tormenta:** si hay tormentas eléctricas fuertes,
  evitar intervenir la instalación en el techo/mástil.

## 8. Fabricación paso a paso

1. **Medir la caja comprada** y compararla con la plantilla antes de perforar
   (ver §11).
2. **Pedir los PCB** con `fabricacion/gateway/gateway_gerbers.zip` y
   `fabricacion/garita/garita_gerbers.zip` (2 capas, 1.6 mm, HASL, sin SMD).
3. **Imprimir las piezas** de `mecanica/stl/` (ASA/PETG blanco).
4. **Imprimir las plantillas 1:1** y verificar la regla de 100 mm.
5. **Perforar las cajas** solo en la cara inferior y montar los prensaestopas.
6. **Armar y probar las placas** fuera de la caja (§9).
7. **Montar la garita**: base, cámara, platos, tapa, torre y domo.
8. **Fijar las cajas** al mástil, con los prensaestopas hacia abajo.
9. **Cablear** el enlace y los sensores, con gota de goteo y holgura.
10. **Sellar y poner desecante**; cerrar las tapas.
11. **Poner en marcha** y verificar telemetría (§10).

## 9. Verificación antes de energizar

1. Revisar polaridad de C1, D1, D2, LEDs y del conector de alimentación.
   En las huellas usadas, **pad 1 = cátodo** (marcado `K` en la serigrafía):
   D1 (1N5822) y D2 (SA5.0A) van con el cátodo a **+5V**; los LEDs, con el
   cátodo a **GND**.
2. Medir con el multímetro: **no debe haber continuidad entre +5V y GND**.
3. Confirmar el divisor R1/R2 (10 kΩ/20 kΩ) y R4 (**330 Ω** en el gateway,
   **1 kΩ** en la garita).
4. Confirmar JP1 en la posición correcta para el módulo BH1750.
5. Revisar soldaduras con lupa; sin puentes ni pines flojos.
6. Alimentar con una fuente limitada a **5 V / 300 mA** para la primera
   prueba (sin Wi-Fi). Si el ESP32 reinicia por el pico de corriente, subir
   el límite a 1 A:
   - +5V estable en la entrada y en el Nano;
   - 3.3 V en el ESP32 y en las pull-ups;
   - LED verde encendido.
7. Sin módulos, medir 3.3 V en SDA/SCL (pull-ups) y comprobar que no hay
   cortos.
8. Con los módulos puestos, correr el escáner I2C del firmware
   (`firmware/Test_I2C_scanner.ino`) y verificar `0x77` (BMP180),
   `0x23`/`0x5C` (BH1750).
9. Probar DHT22 y el enlace UART a 9600 baud antes de cerrar la caja.

## 10. Puesta en marcha

- Nano: JSON por línea cada 3 s con `t_dht`, `humedad`, `t_bmp`, `presion`,
  `lux` y los indicadores `bmp_ok`, `dht_ok`, `lux_ok`.
- ESP32: portal `EstacionMeteo-Config`, buffer LittleFS y publicación MQTT.
- Backend: `GET /health` debe mostrar MQTT conectado y la última medición.
- Comparar unos días de `t_dht` con un termómetro de referencia y anotar el
  desvío; el DHT22 no viene calibrado.
- `lux` es una lectura del BH1750 en lux, **no** una medida de irradiancia
  calibrada ni un dato para modelos agronómicos.
- Viento y lluvia **no** son sensores locales: provienen de Open-Meteo y se
  marcan como modelo en todo el pipeline.

## 11. Decisiones tomadas y verificaciones al recibir

- [x] Cajas IP65: **gateway 200×120×75 mm** y **garita 150×100×70 mm**.
- [x] ESP32 DevKit de 38 pines con **filas a 22.86 mm (0.9")**.
- [x] Módulos: **DHT22 de 3 pines**, **BMP180 GY-68** y **BH1750 GY-302**.
- [x] Mástil **Ø40 mm (1½") × 2 m**, garita a **1.5 m**, **2 abrazaderas U
      de M8**.
- [x] Diodos through-hole: **D1 1N5822** (DO-201AD) y **D2 SA5.0A** (DO-15).
- [ ] Verificar las medidas interiores reales de la caja comprada (pared,
      fondo, postes). Si difieren, editar `P` en `mecanica/mecanica_lib.py` y
      regenerar plantillas y planos.
- [ ] Verificar el orden de pines y las pull-ups propias de los módulos
      GY-68/GY-302; dejar el ADDR del BH1750 definido.
- [ ] Confirmar la longitud final del enlace (≤2 m) y del cable I2C al domo.
- [ ] ¿Membrana de compensación de presión (Gore) en las cajas? Es opcional,
      pero ayuda a evitar condensación.

## 12. Regeneración

### Placas

```powershell
cd hardware\kicad
& "C:\Program Files\KiCad\10.0\bin\python.exe" gen_fp.py
& "C:\Program Files\KiCad\10.0\bin\python.exe" gen_sch.py
& "C:\Program Files\KiCad\10.0\bin\python.exe" gen_pcb.py
```

Ver [`kicad/README.md`](kicad/README.md) para ERC, DRC, netlist, Gerbers y
las advertencias de la huella del ESP32.

### Mecánica

```powershell
cd hardware\mecanica
py -3 gen_piezas.py       # STL y parametros.json
py -3 gen_plantillas.py   # PDF 1:1 de cajas y PCB
py -3 gen_planos.py       # planos de conjunto
```

Ver [`mecanica/README.md`](mecanica/README.md) para parámetros, materiales y
orientación de impresión.

## 13. Estado y límites

- Placas: **ERC y DRC sin violaciones**, netlist vs PCB sin discrepancias en
  ambas placas (40 nodos gateway, 42 garita).
- Gerbers y drills generados y empaquetados; esquemáticos en PDF.
- Piezas mecánicas: STL watertight verificados.
- Este hardware **no** incluye sensor de viento ni de lluvia: esos datos son
  del modelo Open-Meteo y así deben mostrarse.
- No hay calibración de fábrica: DHT22, BMP180 y BH1750 son sensores de bajo
  costo. Anotar desvíos y no presentar las lecturas como patrones.
