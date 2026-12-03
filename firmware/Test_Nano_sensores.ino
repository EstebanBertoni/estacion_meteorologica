#include <Wire.h>
#include <Adafruit_BMP085.h>   // Driver correcto: el chip es un BMP180 (confirmado)
#include <BH1750.h>            // BH1750: iluminancia en lux (I2C)
#include <DHT.h>
#include <ArduinoJson.h>

// ============================================================
// NODO DE ADQUISICIÓN — Arduino Nano
// Mide y transmite JSON por serie al ESP32 (9600 baud).
// Validación en el origen: un valor imposible se reporta como
// null, nunca como número falso.
// ============================================================

#define DHTPIN 2
#define DHTTYPE DHT22

DHT dht(DHTPIN, DHTTYPE);
Adafruit_BMP085 bmp;
BH1750 lightMeter;

// Cadencia de muestreo. El DHT22 exige >= 2000 ms entre lecturas.
const unsigned long INTERVALO_MUESTREO_MS = 3000;

// Rangos físicos plausibles en la ubicación de la estación.
// No son calibración: descartan lo imposible, no corrigen sesgo.
const float T_MIN = -10.0,  T_MAX = 50.0;    // °C
const float P_MIN = 900.0,  P_MAX = 1100.0;  // hPa a nivel de la estación
const float H_MIN = 5.0,    H_MAX = 100.0;   // %HR (el DHT22 no es fiable < 5 %)
const float L_MIN = 0.0,    L_MAX = 65535.0; // lux (resolución del BH1750)

bool bmp_ok = false;
bool lux_ok = false;
uint8_t bh1750_addr = 0x23;

unsigned long ultimaMedicionMs = 0;

// Escaneo del bus I2C para diagnóstico. Se imprime como texto
// (no JSON) para que el ESP32 no lo confunda con telemetría.
void escanearI2C() {
    Serial.println("[I2C] Escaneando bus...");
    byte encontrados = 0;

    for (byte dir = 1; dir < 127; dir++) {
        Wire.beginTransmission(dir);
        if (Wire.endTransmission() == 0) {
            Serial.print("[I2C] Dispositivo en 0x");
            if (dir < 16) Serial.print("0");
            Serial.println(dir, HEX);
            encontrados++;
        }
    }

    if (encontrados == 0) {
        Serial.println("[I2C] Ningun dispositivo responde");
    }
}

// El BH1750 puede estar en 0x23 (ADDR a GND) o 0x5C (ADDR a VCC).
// Probar ambas evita recompilar solo por el jumper del módulo.
bool iniciarBH1750() {
    if (lightMeter.begin(BH1750::CONTINUOUS_HIGH_RES_MODE, 0x23)) {
        bh1750_addr = 0x23;
        return true;
    }
    if (lightMeter.begin(BH1750::CONTINUOUS_HIGH_RES_MODE, 0x5C)) {
        bh1750_addr = 0x5C;
        return true;
    }
    return false;
}

// Agrega la clave solo si la lectura existe y es plausible;
// en caso contrario reporta null explícito ("sin dato válido").
void agregarSiValido(JsonDocument& doc, const char* clave,
                     float valor, float minimo, float maximo) {
    if (!isnan(valor) && valor >= minimo && valor <= maximo) {
        doc[clave] = valor;
    } else {
        doc[clave] = nullptr;
    }
}

void setup() {
    Serial.begin(9600);          // Hacia el ESP32
    Wire.begin();
    delay(100);                  // estabilización de los módulos I2C
    dht.begin();

    bmp_ok = bmp.begin();        // false si el BMP no responde en el I2C
    if (!bmp_ok) {
        // Texto plano: no es telemetría, no debe encolarse en el ESP32.
        Serial.println("[BMP180] ERROR: no detectado en I2C");
    }

    // Modo continuo de alta resolución (~1 lux, conversión ~120 ms).
    // Compartir el bus I2C con el BMP180 es seguro: direcciones 0x23/0x5C/0x77.
    lux_ok = iniciarBH1750();
    if (lux_ok) {
        Serial.print("[BH1750] OK en 0x");
        Serial.println(bh1750_addr, HEX);
    } else {
        Serial.println("[BH1750] ERROR: no responde en 0x23 ni 0x5C");
        escanearI2C();
    }
}

void loop() {
    unsigned long ahora = millis();

    // Comparación segura frente al desbordamiento de millis()
    if (ahora - ultimaMedicionMs < INTERVALO_MUESTREO_MS) return;
    ultimaMedicionMs = ahora;

    float t_bmp   = bmp_ok ? bmp.readTemperature()       : NAN;
    float presion = bmp_ok ? bmp.readPressure() / 100.0F : NAN;   // Pa → hPa
    float t_dht   = dht.readTemperature();
    float humedad = dht.readHumidity();
    float lux     = lux_ok ? lightMeter.readLightLevel() : NAN;

    JsonDocument doc;   // ArduinoJson 7: tamaño autogestionado

    agregarSiValido(doc, "t_bmp",   t_bmp,   T_MIN, T_MAX);
    agregarSiValido(doc, "presion", presion, P_MIN, P_MAX);
    agregarSiValido(doc, "t_dht",   t_dht,   T_MIN, T_MAX);
    agregarSiValido(doc, "humedad", humedad, H_MIN, H_MAX);
    agregarSiValido(doc, "lux",     lux,     L_MIN, L_MAX);

    // Salud de los sensores: el backend puede alarmar con esto
    doc["bmp_ok"] = bmp_ok;
    doc["dht_ok"] = !isnan(t_dht) && !isnan(humedad);
    doc["lux_ok"] = lux_ok;

    serializeJson(doc, Serial);
    Serial.println();            // '\n' delimita cada mensaje
}
