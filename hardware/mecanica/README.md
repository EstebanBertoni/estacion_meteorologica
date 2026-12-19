# Mecánica — piezas imprimibles, plantillas y planos

Piezas para impresión 3D (ASA/PETG), plantillas 1:1 para perforar las cajas
IP65 y planos de conjunto. Todas las medidas están en milímetros.

## 1. Requisitos

- Python 3.12 con `trimesh`, `manifold3d`, `shapely`, `matplotlib` y
  `reportlab`. Instalación:

  ```powershell
  py -3 -m pip install trimesh manifold3d shapely matplotlib reportlab
  ```

- No hace falta KiCad para esta parte.

## 2. Scripts

| Archivo | Salida |
|---|---|
| `mecanica_lib.py` | Parámetros `P`, glándulas y utilidades de geometría |
| `gen_piezas.py` | `stl/*.stl` y `parametros.json` |
| `gen_plantillas.py` | `../fabricacion/plantillas/*.pdf` (1:1) |
| `gen_planos.py` | `../fabricacion/planos/*.pdf` (conjunto) |

```powershell
cd hardware\mecanica
py -3 gen_piezas.py
py -3 gen_plantillas.py
py -3 gen_planos.py
```

`gen_piezas.py` verifica cada STL releyendo el archivo y comprobando que sea
**watertight**. Si una pieza sale “NO CERRADA”, el script lo marca: no imprimir
esa pieza hasta corregir la geometría.

## 3. Parámetros

Todo se edita en `P` (`mecanica_lib.py`) y en `GLANDS`. Las medidas usadas
quedan registradas en `parametros.json` después de cada ejecución.

| Grupo | Medidas principales |
|---|---|
| `caja_gateway` | 200 × 120 × 75 mm, pared 5 mm |
| `caja_garita` | 150 × 100 × 70 mm, pared 5 mm |
| `pcb_gateway` | 160 × 100 mm, agujeros M3 en (6,6)…(154,94) |
| `pcb_garita` | 120 × 80 mm, agujeros M3 en (6,6)…(114,74) |
| `garita` | plato Ø160, tapa Ø170, 7 platos, paso 12, cámara Ø38, varillas M3 r=65 |
| `domo` | base Ø76×26, ventana Ø60, aro 6 mm, PG7 |
| `torre` | tubo 20×20×100, placas 60×60×12, M4 a 40 mm |
| `bandeja_gateway` | 180 × 100 × 17 mm |
| `bandeja_garita` | 136 × 86 × 17 mm |
| `mastil` | Ø40 × 2000 mm, garita a 1500 mm, 2 abrazaderas U M8 (no impreso) |

> Si la caja comprada no coincide, **medirla** y actualizar `caja_gateway` /
> `caja_garita` y `GLANDS`. Después regenerar plantillas y planos: las
> plantillas no sirven si las medidas no se verificaron contra la caja real.

## 4. Piezas (`stl/`)

| Pieza | Cant. | Tamaño aproximado | Función |
|---|---|---|---|
| `bandeja_gateway` | 1 | 180 × 100 × 17 | Bandeja del PCB del gateway |
| `bandeja_garita` | 1 | 136 × 86 × 17 | Bandeja del PCB de la garita |
| `garita_base` | 1 | Ø160 × 3 | Base de la garita |
| `garita_camara` | 1 | Ø60 × 80 | Cámara de sensores Ø38 |
| `garita_plato` | 7 | Ø160 × 20 | Platos de radiación |
| `garita_separador_12` | 4 | Ø8 × 12 | Primer tramo (base → plato 1) |
| `garita_separador_9` | 28 | Ø8 × 9 | 6 niveles entre platos + tapa |
| `garita_tapa` | 1 | Ø170 × 10 | Tapa superior |
| `soporte_dht22` | 1 | Ø37 × 2 | Disco con alojamiento del DHT22 |
| `soporte_bmp180` | 1 | Ø37 × 2 | Disco con alojamiento del BMP180 |
| `placa_adaptador_mastil` | 1 | 140 × 90 × 6 | Interfaz con abrazaderas de mástil |
| `torre_base` | 1 | 60 × 60 × 12 | Base de la torre (a la tapa) |
| `torre_tubo` | 1 | 20 × 20 × 100 | Columna hueca |
| `torre_tapa` | 1 | 60 × 60 × 12 | Tapa de la torre (recibe el domo) |
| `domo_base` | 1 | Ø76 × 26 | Base del domo con PG7 y desecante |
| `domo_aro` | 1 | Ø76 × 6 | Aro que aprieta la ventana |

El mástil, las abrazaderas U de M8 y los tornillos no se imprimen: están en la
lista de compras [`../COMPRAS.md`](../COMPRAS.md).

## 5. Impresión

- **Material**: ASA blanco para intemperie (mejor UV) o PETG blanco como
  alternativa. Evitar PLA: se deforma al sol. Evitar negro: acumula calor y
  descalibra los sensores.
- **Altura de capa**: 0.2 mm. **Perímetros**: 4. **Relleno**: 25–35 % (giroide).
- **Soportes**: solo donde haga falta. La brida de la cámara y el asiento de
  la ventana del domo pueden necesitar soportes locales; retirarlos bien.
- **Brim** en piezas altas y delgadas (`garita_camara`, `torre_tubo`) para que
  no se despeguen.
- **Orientación**:
  - Platos, tapa, base, soportes y placas: planos sobre la cama.
  - `garita_camara`: brida hacia abajo, tubo vertical.
  - `torre_tubo`: vertical, con brim.
  - `domo_base`: piso sobre la cama, abertura hacia arriba.
  - `domo_aro`: plano.
  - Bandejas: **invertir Z** (cara lisa sobre la cama, patas y separadores
    hacia arriba) para no necesitar soportes bajo toda la bandeja.
- **Tolerancias**: los agujeros de varilla son Ø3.4 mm; los de M4, Ø4.5 mm;
  los pilotos M3 del domo, Ø2.7 mm. Si la impresora cierra los agujeros,
  taladrar con la broca nominal (3.4 / 4.5 / 2.5 mm) antes de montar.
- Las piezas se pueden lijar y pintar con pintura blanca para exteriores; la
  ventana del domo no se pinta.

### 5.1 Estimación de volumen y tiempo de impresión

Estimación calculada desde los STL (volumen de malla sólida) con las
cantidades del punto 4. El tiempo real depende de la impresora, velocidad,
altura de capa, relleno y soportes.

| Pieza | Cant. | Volumen unit. (cm³) | Volumen total (cm³) |
|---|---:|---:|---:|
| `bandeja_gateway` | 1 | 75.9 | 75.9 |
| `bandeja_garita` | 1 | 49.8 | 49.8 |
| `domo_base` | 1 | 57.2 | 57.2 |
| `domo_aro` | 1 | 12.1 | 12.1 |
| `garita_base` | 1 | 55.8 | 55.8 |
| `garita_camara` | 1 | 21.5 | 21.5 |
| `garita_plato` | 7 | 78.0 | 546.2 |
| `garita_separador_12` | 4 | 0.5 | 1.9 |
| `garita_separador_9` | 28 | 0.4 | 10.0 |
| `garita_tapa` | 1 | 99.7 | 99.7 |
| `placa_adaptador_mastil` | 1 | 59.5 | 59.5 |
| `soporte_dht22` | 1 | 1.1 | 1.1 |
| `soporte_bmp180` | 1 | 1.3 | 1.3 |
| `torre_base` | 1 | 42.2 | 42.2 |
| `torre_tapa` | 1 | 42.2 | 42.2 |
| `torre_tubo` | 1 | 20.4 | 20.4 |
| **Total** | **52** | | **1096.8** |

Tiempo total estimado (0,2 mm, 4 perímetros, 25–35 % relleno, PETG/ASA):

| Ritmo efectivo | Tiempo total aprox. |
|---:|---:|
| 8 cm³/h (conservador) | 137 h (≈ 5,7 días) |
| 10 cm³/h (típico) | 110 h (≈ 4,6 días) |
| 12 cm³/h (rápido) | 91 h (≈ 3,8 días) |

> Es una estimación. Conviene confirmarla en el slicer (Cura/PrusaSlicer/Orca)
> con el perfil real de la impresora. Los 7 platos y la tapa son las piezas
> que más tiempo consumen.

## 6. Montaje de la garita

Alturas desde la base (z = 0 en la cara superior de la base):

| Elemento | z (mm) |
|---|---|
| Base | −3 … 0 |
| Brida de la cámara | 0 … 3 |
| Tubo de la cámara | 3 … 80 |
| Separador de 12 mm | 0 … 12 |
| Platos 1 a 7 | 12, 24, 36, 48, 60, 72, 84 (cada uno de 3 mm) |
| Separadores de 9 mm | 6 niveles entre platos + 1 antes de la tapa |
| Tapa | 96 … 100 |
| Torre (base + tubo + tapa) | 100 … 224 |
| Domo (base + aro) | 224 … 256 |

Secuencia:

1. Atornillar la placa adaptadora de mástil a la base con 4 M4 y tuercas;
   fijarla al mástil de Ø40 mm con 2 abrazaderas U de M8.
2. Colocar la malla antiinsectos en la brida y atornillar la cámara a la base.
3. Pasar las 4 varillas M3 por la base.
4. Ensartar: separador de 12 mm, plato, y 6 veces (separador de 9 mm, plato).
5. Antes de cerrar, montar los soportes de DHT22 y BMP180 dentro de la cámara,
   pasar los cables y dejarlos con holgura.
6. Colocar la tapa, el último separador de 9 mm y las tuercas. Ajustar en
   cruz, sin deformar los platos.
7. Atornillar `torre_base` a la tapa (4 M4), encolar el tubo y atornillar
   `torre_tapa`.
8. Fijar el domo a la torre con 4 M4 desde el interior y tuercas por debajo.
9. Orientar las ranuras de la cámara al norte y verificar que el domo no
   reciba sombra de los platos ni de la torre.

## 7. Montaje del domo

1. Colocar la junta tórica Ø58×2 mm en la ranura del asiento.
2. Apoyar la ventana acrílica Ø60×3 mm.
3. Colocar el aro y atornillar con 4 M3 (autorroscantes o inserts; no
   apretar de más, el acrílico se raya y se fisura).
4. Apoyar el GY-302 en el bolsillo de la plataforma y pasar el cable por la
   muesca.
5. Apoyar el difusor de PTFE Ø40×2 mm sobre los postes.
6. Poner desecante en el compartimento.
7. Pasar el cable por el PG7 y sellar con la junta del prensaestopas.

## 8. Plantillas 1:1

`fabricacion/plantillas/`:

| Archivo | Uso |
|---|---|
| `plantilla_caja_gateway.pdf` | Cara inferior 200 × 75 mm, 3 perforaciones |
| `plantilla_caja_garita.pdf` | Cara inferior 150 × 70 mm, 4 perforaciones |
| `plantilla_pcb_gateway.pdf` | Control dimensional del PCB y del ESP32 |
| `plantilla_pcb_garita.pdf` | Control dimensional del PCB y del Nano |

- Imprimir **al 100 %**, sin “ajustar a página”.
- Verificar la **regla de 100 mm** y el cuadrado de 20 mm antes de perforar.
- Apoyar la plantilla en la cara exterior de la caja y centrar por el contorno.
- Perforar solo la cara inferior. La tapa no se perfora.

## 9. Planos de conjunto

`fabricacion/planos/`:

| Archivo | Contenido | Escala |
|---|---|---|
| `plano_garita.pdf` | Vistas, cotas y lista de piezas (2 páginas) | 1:3 |
| `plano_domo.pdf` | Sección, vista superior y materiales | 1:1 |
| `plano_cajas.pdf` | Cajas IP65 y perforaciones | 1:3 |

Los planos son de referencia; las plantillas 1:1 son las que se usan para
perforar.

## 10. Advertencias

- Las medidas de las cajas (200×120×75 y 150×100×70 mm) son las elegidas,
  pero **hay que medir la unidad comprada** antes de imprimir las plantillas o
  perforar; si cambia el modelo, actualizar `P` y regenerar.
- La garita no es un escudo aspirado: no garantiza exactitud psicrométrica.
  Es un abrigo solar y de lluvia para sensores de bajo costo.
- El domo del BH1750 no mide irradiancia calibrada: la lectura en lux es
  orientativa.
- No bloquear las ranuras de la cámara ni el paso de aire inferior.
- Revisar que ninguna pieza quede con hilos o rebabas que obstruyan los
  agujeros de las varillas.
- Los STL se exportan con `trimesh`; no editar los STL a mano: editar el
  script y regenerar.
