# KiCad — placas de la estación

Fuentes, scripts y verificación de las dos placas. El diseño se genera por
script para que sea reproducible: no se edita el `.kicad_pcb` a mano salvo
para mirarlo.

## 1. Requisitos

- **KiCad 10.0.8** (probado con 10.0.8 en Windows).
- El **Python que trae KiCad** (3.11, incluye `pcbnew`):
  `C:\Program Files\KiCad\10.0\bin\python.exe`.
- No hace falta instalar nada más para las placas. Para la mecánica se usa el
  Python del sistema (ver [`../mecanica/README.md`](../mecanica/README.md)).

Los scripts usan la ruta de huellas de KiCad
(`C:\Program Files\KiCad\10.0\share\kicad\footprints`). Si KiCad está en otra
ruta, definir la variable de entorno `KICAD_FOOTPRINTS` antes de ejecutar
`gen_pcb.py`.

## 2. Archivos

| Archivo | Función |
|---|---|
| `gen_fp.py` | Genera `estacion.pretty/ESP32_DevKit_38pin.kicad_mod` |
| `gen_sch.py` | Símbolos, nets, esquemáticos y proyectos de las dos placas |
| `gen_pcb.py` | Colocación, contorno, planos de GND y ruteo A* |
| `verificar_netlist.py` | Compara el netlist exportado con las nets del PCB |
| `estacion.kicad_sym` | Biblioteca de símbolos propia (generada) |
| `estacion.pretty/` | Huellas propias (ESP32) |
| `gateway/` | `gateway.kicad_pro`, `.kicad_sch`, `.kicad_pcb`, reportes |
| `garita/` | `garita.kicad_pro`, `.kicad_sch`, `.kicad_pcb`, reportes |

## 3. Regenerar

```powershell
cd hardware\kicad
& "C:\Program Files\KiCad\10.0\bin\python.exe" gen_fp.py
& "C:\Program Files\KiCad\10.0\bin\python.exe" gen_sch.py
& "C:\Program Files\KiCad\10.0\bin\python.exe" gen_pcb.py
```

`gen_pcb.py` imprime el ruteo net por net y falla si el A* no encuentra salida.
Si se cambia una posición, un net o el contorno, hay que regenerar **las dos**
placas y volver a correr ERC, DRC y el chequeo de netlist.

## 4. Verificación

### ERC (esquemático)

```powershell
& "C:\Program Files\KiCad\10.0\bin\kicad-cli.exe" sch erc `
    --severity-all --format report -o gateway\erc.rpt gateway\gateway.kicad_sch
& "C:\Program Files\KiCad\10.0\bin\kicad-cli.exe" sch erc `
    --severity-all --format report -o garita\erc.rpt garita\garita.kicad_sch
```

Resultado esperado: **0 errores, 0 avisos**. Los chequeos ignorados
(etiqueta global única, cuatro puntos unidos, etc.) están declarados en los
reportes y son intencionales.

### DRC (PCB)

```powershell
& "C:\Program Files\KiCad\10.0\bin\kicad-cli.exe" pcb drc `
    --severity-all --format report -o gateway\drc.rpt gateway\gateway.kicad_pcb
& "C:\Program Files\KiCad\10.0\bin\kicad-cli.exe" pcb drc `
    --severity-all --format report -o garita\drc.rpt garita\garita.kicad_pcb
```

Resultado esperado: **0 violaciones y 0 objetos no conectados**.

### Netlist vs PCB

```powershell
& "C:\Program Files\KiCad\10.0\bin\kicad-cli.exe" sch export netlist `
    --format kicadsexpr -o gateway\gateway.net gateway\gateway.kicad_sch
& "C:\Program Files\KiCad\10.0\bin\kicad-cli.exe" sch export netlist `
    --format kicadsexpr -o garita\garita.net garita\garita.kicad_sch
& "C:\Program Files\KiCad\10.0\bin\python.exe" verificar_netlist.py
```

Resultado esperado: **40 nodos / 0 discrepancias** en gateway y **42 nodos /
0 discrepancias** en garita.

## 5. Fabricación

```powershell
$env:KICAD = "C:\Program Files\KiCad\10.0\bin\kicad-cli.exe"
& $env:KICAD pcb export gerbers -o ..\fabricacion\gateway\gerbers `
    -l F.Cu,B.Cu,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts `
    gateway\gateway.kicad_pcb
& $env:KICAD pcb export drill -o ..\fabricacion\gateway\gerbers `
    --format excellon --excellon-units mm --generate-map --map-format pdf `
    gateway\gateway.kicad_pcb
& $env:KICAD pcb export gerbers -o ..\fabricacion\garita\gerbers `
    -l F.Cu,B.Cu,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts `
    garita\garita.kicad_pcb
& $env:KICAD pcb export drill -o ..\fabricacion\garita\gerbers `
    --format excellon --excellon-units mm --generate-map --map-format pdf `
    garita\garita.kicad_pcb
```

Los ZIP de pedido ya están generados en
`fabricacion/gateway/gateway_gerbers.zip` y
`fabricacion/garita/garita_gerbers.zip`.

Parámetros para el fabricante:

- 2 capas, FR-4, **1.6 mm**, acabado HASL, máscara y serigrafía.
- Solo through-hole (sin SMD, sin pads de prueba).
- Pistas de 0.3 mm, clearance 0.25 mm, vías 0.8/0.4 mm.
- Plano de masa **sólido** en ambas caras; el GND no se rutea con pistas.
- Gateway 160 × 100 mm; garita 120 × 80 mm.
- Agujeros de montaje M3 en (6,6), (154,6), (6,94), (154,94) / (6,6),
  (114,6), (6,74), (114,74).

## 6. Decisiones de diseño

- **Todo THT y con zócalos** para poder reemplazar el Nano o el ESP32.
- **Dos placas separadas**: el Nano y los sensores de la garita quedan cerca
  del aire; el ESP32 y la fuente quedan en la caja del gateway.
- **Enlace UART de 5 hilos** con dos GND. El TX del Nano baja con un divisor
  10 kΩ/20 kΩ; el TX del ESP32 va con 330 Ω al RX del Nano.
- **I2C con pull-ups a 3.3 V** en la placa de la garita. `JP1` permite
  alimentar el BH1750 a 5 V o 3.3 V.
- **Protección de entrada**: fusible + 1N5822 en crowbar + TVS SA5.0A +
  filtrado. Es una entrada de 5 V, no un cargador. Ambos diodos son THT.
- **GND por planos sólidos** en las dos caras, sin islas.
- Se descartó alimentación solar y PoE: la estación se alimenta con 5 V.

## 7. Advertencias

- **Filas del ESP32 a 22.86 mm (0.9")**. Es la medida confirmada del módulo
  DevKitC/NodeMCU-32S. Si el módulo real tiene filas a 25.4 mm, cambiar
  `ROW_SPACING` en `gen_fp.py`, regenerar y volver a rutear. **No forzar el
  módulo en la huella**: se rompen los pines.
- Verificar la **serigrafía** del módulo antes de enchufarlo: la fila derecha
  de los clones no siempre coincide.
- D1 es un **1N5822** en DO-201AD y D2 un **SA5.0A** en DO-15, ambos THT.
  No sustituirlos por SS34/SMAJ5.0A (SMA/DO-214AC, SMD): no entran en las
  huellas y rompen la regla de “solo through-hole”.
- El portafusibles es de clip lateral (Littelfuse 111). Verificar el paso y el
  diámetro del fusible de 5×20 mm.
- Los módulos GY-68/GY-302 pueden traer pull-ups propias. Revisar antes de
  conectar para no llevar el bus I2C a 5 V.
- El `Arduino_Nano` de la biblioteca estándar asume el pinout oficial. Los
  clones con otro orden de pines no son compatibles sin adaptar.
- Los reportes `.rpt`, el netlist `.net` y los archivos `.kicad_prl` se
  regeneran y están en `.gitignore`; los `.kicad_pro`, `.kicad_sch`,
  `.kicad_pcb`, las tablas de librerías y la biblioteca sí se versionan.
- No hay commit automático: el usuario decide cuándo subir `hardware/`.
