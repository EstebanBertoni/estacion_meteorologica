# Lista de materiales a comprar

Lista consolidada para **una** estación: gateway, garita, domo, cajas, mástil y
consumibles. Las cantidades incluyen repuestos donde el componente es barato o
frágil. No incluye precios: dependen del proveedor y del país.

> El hardware **no** lleva anemómetro ni pluviómetro. El viento y la lluvia son
> del modelo Open-Meteo y se marcan como tales en todo el pipeline.

## 1. Módulos

| Ítem | Cant. | Especificación / nota |
|---|---:|---|
| ESP32 DevKit | 1 | 38 pines, **filas a 22.86 mm (0.9")**; verificar serigrafía |
| Arduino Nano | 1 | ATmega328P, 5 V / 16 MHz; clon aceptable |
| DHT22 / AM2302 | 1 | **módulo de 3 pines** con pull-up incorporada |
| BMP180 GY-68 | 1 | módulo con regulador y level shifter (tolera 5 V) |
| BH1750 GY-302 | 1 | módulo de 4 pines; verificar tensión y dejar ADDR definido (no flotante) |

## 2. Semiconductores y pasivos

| Ítem | Cant. | Especificación / nota |
|---|---:|---|
| 1N5822 | 2 | DO-201AD, Schottky 3 A / 40 V (D1 + repuesto) |
| SA5.0A | 2 | DO-15, TVS 500 W / 5 V (D2 + repuesto) |
| LED verde 5 mm | 4 | 2 en uso + 2 de repuesto |
| Capacitor 1000 µF / 16 V | 2 | radial, D8, paso 3.5 mm |
| Capacitor 10 µF / 16 V | 2 | radial |
| Capacitor 100 nF | 4 | disco, paso 5 mm |
| Resistor 10 kΩ 1/4 W | 4 | 2 en uso + repuesto |
| Resistor 20 kΩ 1/4 W | 2 | 1 en uso + repuesto |
| Resistor 1 kΩ 1/4 W | 4 | 2 en uso + repuesto |
| Resistor 330 Ω 1/4 W | 2 | 1 en uso + repuesto |
| Resistor 4.7 kΩ 1/4 W | 4 | 2 en uso + repuesto |
| Fusible 5×20 mm, 1 A | 3 | 1 en uso + 2 de repuesto |
| Portafusible de clip 5×20 mm | 2 | tipo Littelfuse 111 (1 + repuesto) |
| Borna 5.08 mm, 2 pines | 1 | Phoenix MKDS 1.5/2-5.08 o equivalente |
| Tira de pines 1×3 + jumper | 1 | `JP1`, selector de tensión del BH1750 |

## 3. Zócalos, conectores y cables

| Ítem | Cant. | Especificación / nota |
|---|---:|---|
| Zócalo hembra 2×19 | 1 | para el ESP32; o 2 tiras de 19 |
| Tira macho 2×19 | 1 | si el DevKit no la trae |
| Zócalo hembra 2×15 | 1 | para el Nano; o 2 tiras de 15 |
| Tira macho 2×15 | 1 | si el Nano no la trae |
| Conector JST XH 5 pines (PCB) | 2 | gateway J2 y garita J1 |
| Conector JST XH 4 pines (PCB) | 3 | gateway J3 y garita J3/J4 |
| Conector JST XH 3 pines (PCB) | 1 | garita J2 |
| Pigtail JST XH 5 pines | 2 | cable ya crimpeado, 20–30 cm |
| Pigtail JST XH 4 pines | 3 | cable ya crimpeado |
| Pigtail JST XH 3 pines | 1 | cable ya crimpeado |
| Cable 5 hilos, 22 AWG | 3 m | enlace gateway–garita; usar ≤ 2 m |
| Cable 4 hilos apantallado | 2 m | I2C al domo |
| Cable 3 hilos | 1 m | DHT22 |
| Cable 4 hilos | 1 m | BMP180 |
| Termocontraíble surtido | 1 kit | 2–8 mm |
| Terminales de puntera | 1 kit | para la borna de 5 V |
| Bridas plásticas | 1 paquete | fijar cables dentro de las cajas |

> Los módulos GY-68 y GY-302 suelen traer el orden **VCC, GND, SCL, SDA**,
> mientras que la placa usa **VCC, GND, SDA, SCL** en J3/J4. Armar el cable
> según la serigrafía del módulo; **no** usar un cable Dupont recto.

## 4. Alimentación

| Ítem | Cant. | Especificación / nota |
|---|---:|---|
| Fuente 5 V CC / 2 A | 1 | pared o DIN; el fusible de la placa limita a 1 A. No solar, no PoE |
| Cable 2 hilos, 0.75 mm² | 1 m | entrada al gateway |
| Ficha o bornera de conexión | 1 | según la fuente elegida |

## 5. Cajas, estanqueidad y montaje

| Ítem | Cant. | Especificación / nota |
|---|---:|---|
| Caja IP65 200×120×75 mm | 1 | gateway; con tapa y junta |
| Caja IP65 150×100×70 mm | 1 | garita; con tapa y junta |
| Prensaestopas PG7 | 6 | 2 gateway + 3 garita + 1 domo |
| Prensaestopas PG9 | 2 | 1 gateway + 1 garita |
| Silicona neutra | 1 tubo | sellado de prensaestopas; no ácida |
| Desecante en sobre | 6 | 3 en uso + 3 de repuesto |
| Membrana Gore M12 | 2 | **opcional**, compensación de presión |
| Cinta VHB de 20 mm | 1 rollo | fijar las bandejas impresas al fondo |
| Mástil Ø40 mm (1½") | 1 | 2 m útiles; 2.5 m si se entierra a piso |
| Abrazadera U M8 para Ø40 | 2 | con tuercas y arandelas |
| Anclaje de mástil | 1 set | tarugos/tornillos según pared o techo |

## 6. Tornillería (inox A2/A4)

| Ítem | Cant. | Especificación / nota |
|---|---:|---|
| Varilla roscada M3 | 1 m | cortar 4 tramos de 110 mm |
| Tuerca M3 | 16 | 8 en uso (varillas) + 8 de repuesto |
| Arandela M3 | 24 | 16 en uso + 8 de repuesto |
| Tornillo M3×8 | 12 | fijar los PCB a las bandejas + repuesto |
| Inserto roscado M3 (4×6 mm) | 12 | 8 en uso + repuesto; se colocan con soldador |
| Tornillo M3×10 autorroscante | 8 | aro del domo + repuesto |
| Tornillo M4×16 | 12 | 8 en uso (base de torre + placa de mástil) + 4 de repuesto |
| Tornillo M4×25 | 6 | 4 en uso (domo a la torre) + 2 de repuesto |
| Tuerca M4 | 16 | 12 en uso + 4 de repuesto |
| Arandela M4 | 32 | 24 en uso + 8 de repuesto |
| Tuerca M8 | 8 | 4 en uso (2 abrazaderas U) + repuesto |
| Arandela M8 | 16 | 8 en uso + repuesto |

## 7. Óptica del domo y garita

| Ítem | Cant. | Especificación / nota |
|---|---:|---|
| Ventana acrílica UV Ø60×3 mm | 2 | 1 en uso + repuesto; alternativa: vidrio |
| Junta tórica Ø58×2 mm | 3 | NBR; 1 en uso + repuestos |
| Difusor de PTFE Ø40×2 mm | 2 | 1 en uso + repuesto; alternativa HDPE |
| Malla antiinsectos inox | 1 hoja 150×150 mm | base de la cámara |
| Pintura blanca para exterior | 1 | opcional; no pintar la ventana |

## 8. Impresión 3D

| Ítem | Cant. | Especificación / nota |
|---|---:|---|
| Filamento ASA blanco | 1.75–2 kg | o PETG blanco; evitar PLA y colores oscuros |
| Adhesivo para ASA/ABS | 1 | opcional, para encolar el tubo de la torre |

Las piezas a imprimir y su orientación están en
[`mecanica/README.md`](mecanica/README.md). Los STL se pueden mandar a imprimir
si no se tiene impresora.

## 9. Consumibles de taller

| Ítem | Cant. | Nota |
|---|---:|---|
| Estaño para soldar 0.8 mm | 1 | con flux |
| Flux / resina | 1 | |
| Alcohol isopropílico | 1 | limpieza de PCB |
| Cinta de papel o Kapton | 1 | enmascarar al soldar |
| Guantes y anteojos | 1 | taladrado y limpieza |

## 10. Herramientas necesarias (reutilizables)

No hace falta comprarlas si ya las tenés:

- Multímetro con continuidad y voltaje CC.
- Soldador de 30–60 W y puntas.
- Crimpadora para JST/Dupont.
- Taladro con **broca escalonada 4–20 mm** (PG7 = Ø12.5 mm, PG9 = Ø15.2 mm).
- Pistola de calor o encendedor para termocontraíble.
- Llaves o dados de M3, M4 y M8.
- Calibre o regla metálica.
- Sierra para cortar la varilla M3 y lima para rebabas.
- Impresora 3D o servicio de impresión.

## 11. No comprar

- Anemómetro, veleta o pluviómetro: **no** forman parte de esta estación.
- Panel solar, batería o PoE: la alimentación es 5 V por fuente o USB.
- Módulo RTC: la hora la da NTP en el ESP32.
- Sensores de calidad de aire, suelo o radiación calibrada: fuera de alcance.

## 12. Energ?a y continuidad (opcional, recomendado para 24/7)

| Item | Cant. | Especificaci?n / nota |
|---|---:|---|
| UPS monof?sica 220 V | 1 | 1500 VA / 900 W aprox. (l?nea hogare?a, no industrial/trif?sica). Para router/modem + backend + fuente del ESP32. Verificar autonom?a real seg?n carga. |
| Zapatilla/tomacorriente protegido | 1 | Para conectar solo los equipos cr?ticos a la salida de la UPS. |
| UPS/router 4G o m?dem de respaldo | 1 | Opcional: failover de Internet si la conexi?n principal cae. |

Notas:
- Ubicar la UPS en lugar **ventilado** (no en gabinete estanco); las bater?as
  sufren con el calor.
- Tiempo de conmutación típico: offline 5–10 ms, line-interactive 2–6 ms, online 0 ms.
- Preferible LiFePO4 si el presupuesto lo permite; plomo-?cido es m?s barato.
- La instalaci?n el?ctrica exterior/techo debe hacerla un electricista
  matriculado (l?nea dedicada, canalizaci?n apta para exterior, protecci?n).

## 13. Orden sugerido de compra

1. **PCB y componentes**: pedir los Gerbers y comprar los semiconductores,
   resistores y conectores.
2. **Módulos**: ESP32, Nano, DHT22, GY-68 y GY-302.
3. **Cajas y prensaestopas**: confirmar medidas interiores antes de perforar.
4. **Mástil y tornillería**: definir el anclaje según pared, techo o piso.
5. **Óptica y consumibles**: ventana, O-ring, PTFE, desecante y silicona.
6. **Filamento**: imprimir las piezas mientras llegan los componentes.
7. **Energ?a/continuidad** (si se instala fijo): UPS y respaldo de Internet.

La verificación eléctrica y el montaje están en
[`README.md`](README.md) §9 y §8.
