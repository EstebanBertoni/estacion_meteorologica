#include <Wire.h>

// ============================================================
// ESCÁNER I2C — Arduino Nano
//
// Sketch de diagnóstico. No forma parte del firmware de la
// estación: sirve para confirmar qué dispositivos responden en el
// bus antes de culpar a la librería o al código.
//
// Conexión Nano:
//   SDA = A4
//   SCL = A5
//   GND común con todos los módulos
//
// Abrir el Monitor Serie a 9600 baud. Direcciones esperadas:
//   0x23  BH1750 con ADDR a GND
//   0x5C  BH1750 con ADDR a VCC
//   0x77  BMP180
//
// Si no aparece el BH1750: revisar alimentación, GND, SDA/SCL y
// el pin ADDR (no dejarlo flotante).
// ============================================================

void setup() {
    Serial.begin(9600);
    Wire.begin();
    delay(100);

    Serial.println();
    Serial.println("[I2C] Escáner iniciado");
}

void loop() {
    byte encontrados = 0;

    Serial.println("[I2C] Buscando dispositivos...");
    for (byte dir = 1; dir < 127; dir++) {
        Wire.beginTransmission(dir);
        if (Wire.endTransmission() == 0) {
            Serial.print("[I2C] Encontrado en 0x");
            if (dir < 16) Serial.print("0");
            Serial.println(dir, HEX);
            encontrados++;
        }
    }

    if (encontrados == 0) {
        Serial.println("[I2C] Ningún dispositivo responde");
    } else {
        Serial.print("[I2C] Total: ");
        Serial.println(encontrados);
    }

    delay(3000);
}
