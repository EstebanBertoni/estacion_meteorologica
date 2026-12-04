#include <WiFi.h>
#include <WiFiMulti.h>
#include <WiFiManager.h>
#include <PubSubClient.h>
#include <WiFiClientSecure.h>
#include <ArduinoJson.h>
#include <LittleFS.h>
#include <Preferences.h>
#include <time.h>
#include <cstring>
#include <cstdlib>

// Lista de redes conocidas (opcional). Copiar wifi_redes.h.example
// como wifi_redes.h en esta misma carpeta y completar SSID/clave.
// El archivo real está en .gitignore: nunca se sube al repositorio.
#if __has_include("wifi_redes.h")
#include "wifi_redes.h"
#else
struct RedWiFi {
    const char* ssid;
    const char* pass;
};
static const RedWiFi REDES_WIFI[] = {{"", ""}};
#endif

// CA opcional para TLS con certificado propio. Si no existe el archivo
// o no define MQTT_ROOT_CA, se usa setInsecure() (SOLO desarrollo).
#if __has_include("ca_cert.h")
#include "ca_cert.h"
#endif

// ============================================================
// ESTACIÓN METEOROLÓGICA — ESP32 con BUFFER LOCAL + BROKER EN NUBE
//
// Principio de resiliencia:
//   medición → ALMACENAR en flash → transmitir → confirmar
//   → avanzar cursor.
//
// El mensaje NUNCA se borra antes de que publish() confirme.
// Si el broker o el Wi-Fi caen, las mediciones quedan en el
// buffer y se reenvían (en orden, con su ts_epoch original)
// cuando todo vuelve.
//
// Wi-Fi: lista local de redes conocidas (wifi_redes.h) con WiFiMulti
// y, como respaldo, portal cautivo. La configuración MQTT se guarda
// en Preferences (NVS) y sobrevive reinicios y flasheos.
// ============================================================

// Defaults de la primera ejecución. El portal permite cambiarlos.
// broker.hivemq.com es un broker público: útil para desarrollo,
// pero los datos son visibles para cualquiera. Para un despliegue
// privado, cargar host/usuario/clave propios en el portal.
#define MQTT_HOST_DEFAULT "broker.hivemq.com"
#define MQTT_PORT_DEFAULT "8883"
#define MQTT_USER_DEFAULT ""
#define MQTT_PASS_DEFAULT ""
#define MQTT_TLS_DEFAULT  "1"

const char* MQTT_TOPIC = "estacion/telemetria";
const char* AP_NAME    = "EstacionMeteo-Config";

// NTP (epoch UTC: la hora local la calcula el backend)
const char* NTP_SERVER_1 = "pool.ntp.org";
const char* NTP_SERVER_2 = "time.nist.gov";

// ------------------------------------------------------------
// CONFIGURACIÓN PERSISTIDA (Preferences)
// ------------------------------------------------------------

char mqtt_host[128] = MQTT_HOST_DEFAULT;
char mqtt_port[8]   = MQTT_PORT_DEFAULT;
char mqtt_user[64]  = MQTT_USER_DEFAULT;
char mqtt_pass[64]  = MQTT_PASS_DEFAULT;
char mqtt_tls[4]    = MQTT_TLS_DEFAULT;

WiFiManager wm;
WiFiMulti wifiMulti;
WiFiManagerParameter* paramHost = nullptr;
WiFiManagerParameter* paramPort = nullptr;
WiFiManagerParameter* paramUser = nullptr;
WiFiManagerParameter* paramPass = nullptr;
WiFiManagerParameter* paramTls  = nullptr;

WiFiClient espClient;
WiFiClientSecure espSecureClient;
PubSubClient mqttPlain(espClient);
PubSubClient mqttSecure(espSecureClient);
PubSubClient* mqttClient = &mqttPlain;

unsigned long ultimoIntentoWiFi  = 0;
unsigned long ultimoIntentoMQTT  = 0;

void cargarConfigMQTT();
void aplicarConfigMQTT();
void guardarParametrosCallback();
void guardarConfigMQTTEnPrefs();
void prepararPortalMQTT();
void configurarPortal();
void iniciarWiFi();
void registrarRedActualWiFiMulti();
void procesarComandoMQTT(String comando);
void imprimirEstado();
void recuperarBufferTemporal();
uint32_t lecturaCursorPendiente();

// ------------------------------------------------------------
// BUFFER (LittleFS): log apend-only + cursor
//   /buffer.log  : los JSON encolados, uno por línea
//   /cursor.txt  : offset del próximo mensaje SIN confirmar
//   /buffer.tmp  : temporal para la compactación
// ------------------------------------------------------------

const char* RUTA_BUFFER = "/buffer.log";
const char* RUTA_CURSOR = "/cursor.txt";
const char* RUTA_TEMP   = "/buffer.tmp";

// Política de tamaño: se calcula al montar LittleFS. El buffer usa como
// máximo la mitad del espacio útil, descontando una reserva para metadatos,
// cursor y el temporal de compactación. Así la compactación siempre tiene
// espacio para copiar el tramo pendiente antes de borrar el original.
const size_t BUFFER_RESERVA_BYTES  = 64 * 1024;
size_t bufferMaxBytes              = 0;  // se calcula en setup()
size_t bufferCompactarBytes        = 0;  // se calcula en setup()
// Máximo de publicaciones por vuelta de loop (evita monopolizarlo).
const uint8_t MAX_POR_LOOP         = 5;

// ------------------------------------------------------------
// HORA (NTP)
// ------------------------------------------------------------

void iniciarRelojNTP() {
    configTime(0, 0, NTP_SERVER_1, NTP_SERVER_2);
}

// No stampar con hora falsa: verificar el año antes de usar time().
bool horaValida() {
    time_t ahora = time(nullptr);
    struct tm info;
    gmtime_r(&ahora, &info);
    return (info.tm_year + 1900) >= 2024;
}

// ------------------------------------------------------------
// CONFIGURACIÓN MQTT / PORTAL CAUTIVO
// ------------------------------------------------------------

bool usaTLS() {
    int puerto = atoi(mqtt_port);
    return (strcmp(mqtt_tls, "1") == 0) || puerto == 8883 || puerto == 443;
}

void cargarConfigMQTT() {
    strlcpy(mqtt_host, MQTT_HOST_DEFAULT, sizeof(mqtt_host));
    strlcpy(mqtt_port, MQTT_PORT_DEFAULT, sizeof(mqtt_port));
    strlcpy(mqtt_user, MQTT_USER_DEFAULT, sizeof(mqtt_user));
    strlcpy(mqtt_pass, MQTT_PASS_DEFAULT, sizeof(mqtt_pass));
    strlcpy(mqtt_tls,  MQTT_TLS_DEFAULT,  sizeof(mqtt_tls));

    Preferences prefs;
    if (!prefs.begin("estacion", true)) return;

    String valor;

    valor = prefs.getString("mqtt_host", "");
    if (valor.length()) strlcpy(mqtt_host, valor.c_str(), sizeof(mqtt_host));

    valor = prefs.getString("mqtt_port", "");
    if (valor.length()) strlcpy(mqtt_port, valor.c_str(), sizeof(mqtt_port));

    valor = prefs.getString("mqtt_user", "");
    if (valor.length()) strlcpy(mqtt_user, valor.c_str(), sizeof(mqtt_user));

    valor = prefs.getString("mqtt_pass", "");
    if (valor.length()) strlcpy(mqtt_pass, valor.c_str(), sizeof(mqtt_pass));

    valor = prefs.getString("mqtt_tls", "");
    if (valor.length()) strlcpy(mqtt_tls, valor.c_str(), sizeof(mqtt_tls));

    prefs.end();

    int puerto = atoi(mqtt_port);
    if (puerto <= 0 || puerto > 65535) {
        strlcpy(mqtt_port, MQTT_PORT_DEFAULT, sizeof(mqtt_port));
    }
    if (strcmp(mqtt_tls, "1") != 0) strlcpy(mqtt_tls, "0", sizeof(mqtt_tls));
}

void aplicarConfigMQTT() {
    // Si cambió el host/puerto/TLS, cerrar la conexión anterior antes
    // de apuntar al otro cliente (plain vs. secure).
    mqttPlain.disconnect();
    mqttSecure.disconnect();

    if (usaTLS()) {
        #ifdef MQTT_ROOT_CA
        espSecureClient.setCACert(MQTT_ROOT_CA);
        #else
        // Permite arrancar con brokers públicos sin tener el CA a mano.
        // NO verifica identidad: reemplazar por ca_cert.h en producción.
        espSecureClient.setInsecure();
        Serial.println("[TLS] AVISO: CA no definida - setInsecure() (solo desarrollo)");
        #endif
        mqttClient = &mqttSecure;
    } else {
        mqttClient = &mqttPlain;
    }

    mqttClient->setServer(mqtt_host, (uint16_t)atoi(mqtt_port));
    mqttClient->setBufferSize(512);

    Serial.printf("[MQTT] Broker: %s:%s (TLS=%s)\n",
                  mqtt_host, mqtt_port, usaTLS() ? "si" : "no");
}

void guardarParametrosCallback() {
    if (paramHost) strlcpy(mqtt_host, paramHost->getValue(), sizeof(mqtt_host));
    if (paramPort) strlcpy(mqtt_port, paramPort->getValue(), sizeof(mqtt_port));
    if (paramUser) strlcpy(mqtt_user, paramUser->getValue(), sizeof(mqtt_user));
    if (paramPass) strlcpy(mqtt_pass, paramPass->getValue(), sizeof(mqtt_pass));
    if (paramTls)  strlcpy(mqtt_tls,  paramTls->getValue(),  sizeof(mqtt_tls));

    int puerto = atoi(mqtt_port);
    if (puerto <= 0 || puerto > 65535) {
        strlcpy(mqtt_port, MQTT_PORT_DEFAULT, sizeof(mqtt_port));
    }
    if (strcmp(mqtt_tls, "1") != 0) strlcpy(mqtt_tls, "0", sizeof(mqtt_tls));

    guardarConfigMQTTEnPrefs();
}

// Escribe la configuración MQTT actual en Preferences y la aplica.
// Se usa desde el portal y desde el comando serie "mqtt ...".
void guardarConfigMQTTEnPrefs() {
    Preferences prefs;
    if (prefs.begin("estacion", false)) {
        prefs.putString("mqtt_host", mqtt_host);
        prefs.putString("mqtt_port", mqtt_port);
        prefs.putString("mqtt_user", mqtt_user);
        prefs.putString("mqtt_pass", mqtt_pass);
        prefs.putString("mqtt_tls",  mqtt_tls);
        prefs.end();
    }

    Serial.println("[CFG] Parámetros MQTT guardados en Preferences");
    aplicarConfigMQTT();
    ultimoIntentoMQTT = 0;  // reintentar ya, sin esperar 5 s
}

// Crea (una sola vez) los campos MQTT del portal y refresca sus valores.
// Separado de autoConnect para poder abrir el portal a demanda con "config"
// aunque el ESP32 ya esté conectado por WiFiMulti.
void prepararPortalMQTT() {
    cargarConfigMQTT();

    if (paramHost == nullptr) {
        paramHost = new WiFiManagerParameter(
            "mqtt_host", "MQTT host", mqtt_host, sizeof(mqtt_host));
        paramPort = new WiFiManagerParameter(
            "mqtt_port", "MQTT puerto", mqtt_port, sizeof(mqtt_port));
        paramUser = new WiFiManagerParameter(
            "mqtt_user", "MQTT usuario", mqtt_user, sizeof(mqtt_user));
        // 'custom' inyecta el atributo type="password" en el input.
        paramPass = new WiFiManagerParameter(
            "mqtt_pass", "MQTT password", mqtt_pass, sizeof(mqtt_pass),
            "type=\"password\"");
        paramTls = new WiFiManagerParameter(
            "mqtt_tls", "TLS (1=si, 0=no)", mqtt_tls, sizeof(mqtt_tls));

        wm.addParameter(paramHost);
        wm.addParameter(paramPort);
        wm.addParameter(paramUser);
        wm.addParameter(paramPass);
        wm.addParameter(paramTls);

        wm.setSaveParamsCallback(guardarParametrosCallback);
        wm.setConnectTimeout(30);
        wm.setConfigPortalTimeout(180);
    } else {
        // Refrescar por si la configuración cambió por el comando serie.
        paramHost->setValue(mqtt_host, sizeof(mqtt_host));
        paramPort->setValue(mqtt_port, sizeof(mqtt_port));
        paramUser->setValue(mqtt_user, sizeof(mqtt_user));
        paramPass->setValue(mqtt_pass, sizeof(mqtt_pass));
        paramTls->setValue(mqtt_tls, sizeof(mqtt_tls));
    }
}

void configurarPortal() {
    prepararPortalMQTT();

    Serial.printf("[CFG] Portal cautivo: '%s'\n", AP_NAME);
    if (!wm.autoConnect(AP_NAME)) {
        Serial.println("[CFG] Sin Wi-Fi: se reintentará en el loop");
    } else {
        Serial.printf("[CFG] Wi-Fi '%s' - IP %s\n",
                      WiFi.SSID().c_str(), WiFi.localIP().toString().c_str());
        registrarRedActualWiFiMulti();
    }

    // Si el usuario guardó en el portal, el callback ya escribió
    // Preferences. Recargar cubre también el caso de arranque sin portal.
    cargarConfigMQTT();
    aplicarConfigMQTT();
}

// Comando serie: mqtt <host> <puerto> <usuario> <clave> <tls>
// Permite configurar la nube sin abrir el portal. La clave no se imprime.
void procesarComandoMQTT(String comando) {
    char host[128];
    char port[8];
    char user[64];
    char pass[64];
    char tls[4];

    int leidos = sscanf(
        comando.c_str() + 5, "%127s %7s %63s %63s %3s",
        host, port, user, pass, tls);

    if (leidos != 5) {
        Serial.println("[CMD] Uso: mqtt <host> <puerto> <usuario> <clave> <tls>");
        return;
    }

    int puerto = atoi(port);
    if (puerto <= 0 || puerto > 65535) {
        Serial.println("[CMD] Puerto inválido");
        return;
    }

    if (strcmp(tls, "1") != 0) strlcpy(tls, "0", sizeof(tls));

    strlcpy(mqtt_host, host, sizeof(mqtt_host));
    strlcpy(mqtt_port, port, sizeof(mqtt_port));
    strlcpy(mqtt_user, user, sizeof(mqtt_user));
    strlcpy(mqtt_pass, pass, sizeof(mqtt_pass));
    strlcpy(mqtt_tls, tls, sizeof(mqtt_tls));

    Serial.printf("[CMD] Configurando MQTT %s:%s (TLS=%s, usuario=%s)\n",
                  mqtt_host, mqtt_port, mqtt_tls, mqtt_user);
    guardarConfigMQTTEnPrefs();
}

// Comando serie "estado": resume Wi-Fi, MQTT y buffer sin mostrar la clave.
void imprimirEstado() {
    Serial.printf(
        "[ESTADO] WiFi: %s | SSID='%s' | IP=%s | RSSI=%d dBm\n",
        WiFi.status() == WL_CONNECTED ? "conectado" : "desconectado",
        WiFi.SSID().c_str(), WiFi.localIP().toString().c_str(), WiFi.RSSI());

    Serial.printf(
        "[ESTADO] MQTT: %s | broker=%s:%s | TLS=%s | usuario='%s'\n",
        mqttClient->connected() ? "conectado" : "desconectado",
        mqtt_host, mqtt_port, usaTLS() ? "si" : "no", mqtt_user);

    Serial.printf("[ESTADO] Tópico: %s\n", MQTT_TOPIC);
    size_t total = LittleFS.totalBytes();
    size_t usado = LittleFS.usedBytes();
    size_t libre = (total > usado) ? total - usado : 0;
    Serial.printf(
        "[ESTADO] Buffer: %u/%u KB usados | max %u KB | libre %u KB | pendiente %u bytes\n",
        (unsigned)(usado / 1024), (unsigned)(total / 1024),
        (unsigned)(bufferMaxBytes / 1024), (unsigned)(libre / 1024),
        lecturaCursorPendiente());
}

// Agrega la red conectada actualmente a la lista en memoria de WiFiMulti.
// Así una red cargada por el portal también se usa en esta sesión.
void registrarRedActualWiFiMulti() {
    if (WiFi.status() != WL_CONNECTED) return;

    String ssid = WiFi.SSID();
    String pass = WiFi.psk();
    if (ssid.length() == 0) return;

    if (wifiMulti.addAP(ssid.c_str(), pass.c_str())) {
        Serial.printf("[WIFI] Red actual en WiFiMulti: '%s'\n", ssid.c_str());
    }
}

// Intenta primero las redes de wifi_redes.h. Si ninguna responde,
// abre el portal cautivo para cargar/actualizar una red.
void iniciarWiFi() {
    WiFi.mode(WIFI_STA);
    WiFi.setAutoReconnect(true);

    for (const RedWiFi& red : REDES_WIFI) {
        if (red.ssid == nullptr || strlen(red.ssid) == 0) continue;

        if (wifiMulti.addAP(red.ssid, red.pass)) {
            Serial.printf("[WIFI] Red conocida: '%s'\n", red.ssid);
        } else {
            Serial.printf("[WIFI] ERROR al agregar red: '%s'\n", red.ssid);
        }
    }

    // No expulsar una red cargada por el portal solo porque no está
    // en la lista estática.
    wifiMulti.setStrictMode(false);

    Serial.println("[WIFI] Buscando redes conocidas...");
    if (wifiMulti.run(10000) == WL_CONNECTED) {
        Serial.printf("[WIFI] Conectado a '%s' - IP %s\n",
                      WiFi.SSID().c_str(), WiFi.localIP().toString().c_str());
        registrarRedActualWiFiMulti();
        cargarConfigMQTT();
        aplicarConfigMQTT();
        return;
    }

    Serial.println("[WIFI] Sin red conocida: abriendo portal...");
    configurarPortal();
}

// ------------------------------------------------------------
// BUFFER: cursor, encolado, publicación, compactación
// ------------------------------------------------------------

uint32_t leerCursor() {
    File f = LittleFS.open(RUTA_CURSOR, "r");
    if (!f) return 0;
    uint32_t cursor = (uint32_t) f.parseInt();
    f.close();
    return cursor;
}

void guardarCursor(uint32_t offset) {
    File f = LittleFS.open(RUTA_CURSOR, "w");
    if (!f) {
        Serial.println("[BUFFER] ERROR: no se pudo guardar el cursor");
        return;
    }
    f.print(offset);
    f.close();
}

// Agrega una medición al final del log. Si el buffer está lleno,
// se descarta la medición NUEVA (política FIFO: el histórico vale
// más que lo último — para una serie temporal la continuidad manda).
bool encolar(const String& json) {
    File f = LittleFS.open(RUTA_BUFFER, "r");
    size_t tamano = f ? f.size() : 0;
    if (f) f.close();

    const size_t necesarios = json.length() + 1;  // JSON + '\n'

    if (bufferMaxBytes == 0) {
        Serial.println("[BUFFER] ERROR: buffer sin capacidad (LittleFS no montó)");
        return false;
    }

    if (tamano + necesarios > bufferMaxBytes) {
        Serial.printf("[BUFFER] LLENO (%u/%u KB) — medición descartada\n",
                      (unsigned)(tamano / 1024),
                      (unsigned)(bufferMaxBytes / 1024));
        return false;
    }

    // La reserva evita llegar al 100% del filesystem y deja espacio para
    // la compactación aunque el buffer esté en su tamaño máximo.
    size_t total = LittleFS.totalBytes();
    size_t usado = LittleFS.usedBytes();
    size_t libre = (total > usado) ? total - usado : 0;
    if (libre < necesarios + BUFFER_RESERVA_BYTES) {
        Serial.printf("[BUFFER] SIN ESPACIO (%u KB libres) — medición descartada\n",
                      (unsigned)(libre / 1024));
        return false;
    }

    f = LittleFS.open(RUTA_BUFFER, "a");
    if (!f) {
        Serial.println("[BUFFER] ERROR: no se pudo abrir para escribir");
        return false;
    }

    size_t escritos = f.print(json);
    escritos += f.print('\n');
    f.flush();
    size_t tamanoFinal = f.size();
    f.close();

    // Verificar que la línea quedó completa: una escritura corta dejaría
    // un JSON truncado y el siguiente registro pegado en la misma línea.
    if (escritos != necesarios || tamanoFinal != tamano + necesarios) {
        Serial.printf(
            "[BUFFER] ERROR escritura incompleta (%u/%u bytes, tamaño %u)\n",
            (unsigned)escritos, (unsigned)necesarios, (unsigned)tamanoFinal);
        return false;
    }

    return true;
}

// Publica el próximo mensaje sin confirmar. Solo avanza el cursor
// si publish() devolvió true. Devuelve false si no hay más (vacío)
// o si la publicación falló (el mensaje queda para el próximo intento).
bool publicarSiguienteDelBuffer() {
    uint32_t cursor = leerCursor();

    File f = LittleFS.open(RUTA_BUFFER, "r");
    if (!f) return false;

    if (cursor >= f.size()) {
        f.close();
        return false;   // buffer al día
    }

    f.seek(cursor);
    String linea = f.readStringUntil('\n');
    uint32_t nuevoCursor = f.position();   // justo después del '\n'
    f.close();

    linea.trim();
    if (linea.length() == 0) {
        guardarCursor(nuevoCursor);
        return true;
    }

    // Longitud explícita: evita truncamientos por bytes nulos.
    if (mqttClient->publish(MQTT_TOPIC, linea.c_str(), linea.length())) {
        guardarCursor(nuevoCursor);
        return true;
    }

    Serial.println("[MQTT] publish() falló — el mensaje queda en el buffer");
    return false;
}

// Reescribe el archivo dejando solo lo pendiente y resetea el cursor.
// Se ejecuta cuando el tramo confirmado supera el umbral.
void compactarBuffer() {
    uint32_t cursor = leerCursor();

    File origen = LittleFS.open(RUTA_BUFFER, "r");
    if (!origen) return;

    size_t tamano = origen.size();

    if (cursor >= tamano) {
        // Nada pendiente: vaciar el log directamente.
        origen.close();
        LittleFS.remove(RUTA_BUFFER);
        guardarCursor(0);
        Serial.println("[BUFFER] Compactado (vacío)");
        return;
    }

    size_t pendiente = tamano - cursor;

    // Nunca intentar compactar sin espacio para el temporal: si falta,
    // se deja el buffer como está y se reintenta en la próxima vuelta.
    size_t total = LittleFS.totalBytes();
    size_t usado = LittleFS.usedBytes();
    size_t libre = (total > usado) ? total - usado : 0;
    if (libre < pendiente + BUFFER_RESERVA_BYTES) {
        origen.close();
        Serial.printf(
            "[BUFFER] Compactación omitida: %u KB pendientes, %u KB libres\n",
            (unsigned)(pendiente / 1024), (unsigned)(libre / 1024));
        return;
    }

    origen.seek(cursor);
    File destino = LittleFS.open(RUTA_TEMP, "w");
    if (!destino) {
        origen.close();
        Serial.println("[BUFFER] ERROR: no se pudo crear buffer.tmp");
        return;
    }

    // Copia por bloques (mucho más rápido que byte a byte)
    uint8_t bloque[512];
    while (origen.available()) {
        size_t leidos = origen.read(bloque, sizeof(bloque));
        if (leidos == 0) break;
        destino.write(bloque, leidos);
    }
    size_t copiado = destino.size();
    origen.close();
    destino.close();

    if (copiado != pendiente) {
        LittleFS.remove(RUTA_TEMP);
        Serial.printf("[BUFFER] ERROR compactación: %u/%u bytes copiados\n",
                      (unsigned)copiado, (unsigned)pendiente);
        return;
    }

    if (!LittleFS.remove(RUTA_BUFFER)) {
        LittleFS.remove(RUTA_TEMP);
        Serial.println("[BUFFER] ERROR: no se pudo borrar el buffer original");
        return;
    }

    if (!LittleFS.rename(RUTA_TEMP, RUTA_BUFFER)) {
        // El temporal queda completo; recuperarBufferTemporal() lo restaura
        // en el próximo arranque y el cursor 0 lo vuelve a publicar.
        Serial.println("[BUFFER] ERROR: no se pudo renombrar buffer.tmp");
        return;
    }

    guardarCursor(0);

    Serial.println("[BUFFER] Compactado: tramo confirmado eliminado");
}

// Recupera un buffer.tmp dejado por un corte durante la compactación.
// - Si el original desapareció (corte entre remove y rename), el temporal
//   tiene el tramo pendiente completo: se restaura y se publica desde 0.
// - Si el original existe, el temporal es una copia incompleta: se descarta.
void recuperarBufferTemporal() {
    if (!LittleFS.exists(RUTA_TEMP)) return;

    if (!LittleFS.exists(RUTA_BUFFER)) {
        if (LittleFS.rename(RUTA_TEMP, RUTA_BUFFER)) {
            guardarCursor(0);
            Serial.println("[BUFFER] Recuperado buffer.tmp tras corte");
        } else {
            Serial.println("[BUFFER] ERROR: no se pudo recuperar buffer.tmp");
        }
        return;
    }

    LittleFS.remove(RUTA_TEMP);
    Serial.println("[BUFFER] buffer.tmp incompleto eliminado");
}

// Cantidad de bytes pendientes de confirmación (para el log)
uint32_t lecturaCursorPendiente() {
    uint32_t cursor = leerCursor();
    File f = LittleFS.open(RUTA_BUFFER, "r");
    if (!f) return 0;
    uint32_t pendiente = (f.size() > cursor) ? (f.size() - cursor) : 0;
    f.close();
    return pendiente;
}

// ------------------------------------------------------------
// SETUP / LOOP
// ------------------------------------------------------------

void setup() {
    Serial.begin(115200);
    Serial.setTimeout(50);

    // RX2 = GPIO 16, TX2 = GPIO 17 (Arduino Nano a 9600 baud)
    Serial2.begin(9600, SERIAL_8N1, 16, 17);
    Serial2.setTimeout(50);

    // begin(true): formatea la partición si el montaje falla.
    // Ojo: eso borra el buffer — es el caso de flash corrupta.
    if (!LittleFS.begin(true)) {
        Serial.println("[FS] ERROR CRÍTICO: no hay buffer disponible");
    } else {
        size_t total = LittleFS.totalBytes();
        size_t usado = LittleFS.usedBytes();

        // Mitad del espacio útil menos la reserva: garantiza que el
        // temporal de compactación siempre quepa junto al original.
        bufferMaxBytes = (total > 2 * BUFFER_RESERVA_BYTES)
            ? (total - BUFFER_RESERVA_BYTES) / 2
            : total / 4;

#ifdef BUFFER_COMPACTAR_BYTES_PRUEBA
        // Compilación de prueba: fuerza un umbral bajo para ejercitar la
        // compactación en hardware sin esperar a llenar 208 KB.
        bufferCompactarBytes = BUFFER_COMPACTAR_BYTES_PRUEBA;
        Serial.println("[FS] MODO PRUEBA: umbral de compactación forzado");
#else
        bufferCompactarBytes = bufferMaxBytes / 2;
#endif

        Serial.printf(
            "[FS] LittleFS OK. Total: %u KB, usado: %u KB, libre: %u KB\n",
            (unsigned)(total / 1024), (unsigned)(usado / 1024),
            (unsigned)((total > usado ? total - usado : 0) / 1024));
        Serial.printf(
            "[FS] Buffer max: %u KB (compacta desde %u KB)\n",
            (unsigned)(bufferMaxBytes / 1024),
            (unsigned)(bufferCompactarBytes / 1024));

        // Si quedó un temporal de una compactación interrumpida, resolverlo
        // antes de leer el cursor.
        recuperarBufferTemporal();
    }

    // Configura Wi-Fi (lista conocida o portal cautivo) y MQTT
    // antes de arrancar NTP.
    iniciarWiFi();
    iniciarRelojNTP();
}

void loop() {
    unsigned long ahora = millis();

    // Comando por monitor serie: "config" abre el portal para
    // cambiar de red sin reflashear ni esperar un reinicio.
    if (Serial.available() > 0) {
        String cmd = Serial.readStringUntil('\n');
        cmd.trim();
        if (cmd.equalsIgnoreCase("config")) {
            Serial.println("[CFG] Abriendo portal...");
            prepararPortalMQTT();
            wm.startConfigPortal(AP_NAME);
            registrarRedActualWiFiMulti();
            cargarConfigMQTT();
            aplicarConfigMQTT();
        } else if (cmd.equalsIgnoreCase("estado")) {
            imprimirEstado();
        } else if (cmd.length() > 5 &&
                   cmd.substring(0, 5).equalsIgnoreCase("mqtt ")) {
            procesarComandoMQTT(cmd);
        } else if (cmd.equalsIgnoreCase("ayuda") ||
                   cmd.equalsIgnoreCase("help")) {
            Serial.println(
                "[CMD] config | estado | "
                "mqtt <host> <puerto> <usuario> <clave> <tls>");
        }
    }

    // Reconexión: prueba la lista conocida y, si no hay match,
    // deja que el stack reutilice la última red guardada. El buffer
    // sigue acumulando mientras tanto.
    if (WiFi.status() != WL_CONNECTED && ahora - ultimoIntentoWiFi > 5000) {
        ultimoIntentoWiFi = ahora;
        Serial.println("[WIFI] Buscando red...");
        if (wifiMulti.run(5000) != WL_CONNECTED) {
            WiFi.reconnect();
        }
    }

    if (!mqttClient->connected() && ahora - ultimoIntentoMQTT > 5000) {
        ultimoIntentoMQTT = ahora;
        String clientId = "ESP32_Estacion_";
        clientId += String((uint32_t)ESP.getEfuseMac(), HEX);

        bool conectado = strlen(mqtt_user) > 0
            ? mqttClient->connect(clientId.c_str(), mqtt_user, mqtt_pass)
            : mqttClient->connect(clientId.c_str());

        if (conectado) {
            Serial.println("[MQTT] Conectado");
        } else {
            Serial.printf("[MQTT] Fallo, rc=%d (4/5=credenciales, -2=no alcanza)\n",
                          mqttClient->state());
        }
    }

    mqttClient->loop();

    // --------------------------------------------------------
    // 1. Recibir del Nano, enriquecer y ENCOLAR (siempre se
    //    almacena primero; publicar es un paso aparte)
    // --------------------------------------------------------

    if (Serial2.available() > 0) {
        String payload = Serial2.readStringUntil('\n');
        payload.trim();

        if (payload.length() > 0) {
            JsonDocument doc;
            DeserializationError error = deserializeJson(doc, payload);

            if (!error) {
                doc["rssi"]     = WiFi.RSSI();
                doc["ip_esp32"] = WiFi.localIP().toString();
                doc["red_ssid"] = WiFi.SSID();

                // Sensor interno del ESP32: orientativo, no ambiente.
                // Se publica como t_chip y el backend lo promedia por minuto.
                doc["t_chip"] = temperatureRead();

                if (horaValida()) {
                    doc["ts_epoch"] = (long long)time(nullptr);
                } else {
                    doc["ts_epoch"] = nullptr;
                }

                String json;
                serializeJson(doc, json);

                if (encolar(json)) {
                    Serial.print("[BUFFER] Encolado (");
                    Serial.print(lecturaCursorPendiente());
                    Serial.print(" pendientes): ");
                    Serial.println(json);
                }
            } else {
                Serial.print("Error al parsear JSON del Nano: ");
                Serial.println(error.c_str());
            }
        }
    }

    // --------------------------------------------------------
    // 2. Publicar desde el buffer (orden FIFO, hasta 5 por loop)
    //    Solo si hay conexión. Los fallos no avanzan el cursor.
    // --------------------------------------------------------

    if (mqttClient->connected()) {
        for (uint8_t i = 0; i < MAX_POR_LOOP; i++) {
            if (!publicarSiguienteDelBuffer()) break;
        }

        // 3. Compactación: borra el tramo ya confirmado cuando supera
        //    el umbral calculado en setup().
        if (bufferCompactarBytes > 0 &&
            leerCursor() >= bufferCompactarBytes) {
            compactarBuffer();
        }
    }
}
