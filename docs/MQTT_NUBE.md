# MQTT en la nube con EMQX Serverless

Guía corta para mover la estación entre redes sin cambiar IP ni abrir
puertos en el router. Se usa un broker MQTT administrado: **EMQX Serverless**.

> Alternativa económica a HiveMQ Cloud. Con **Spend Limit = 0** se usa solo
> el cupón gratuito: 1M minutos de sesión, 1 GB de tráfico y 1M acciones de
> reglas por mes. El consumo de esta estación (~864k mensajes/mes, 2 clientes,
> ~170 MB) entra dentro del free tier. Verificar always los límites vigentes
> en la consola antes de depender de ellos.

## Idea en una línea

```text
ESP32  ──TLS 8883──►  EMQX Serverless  ◄──TLS 8883──  Backend
```

El ESP32 deja mensajes en `estacion/telemetria`. El backend los lee.

## Paso 1: crear el broker

1. Entrar a <https://cloud-intl.emqx.com/console/>.
2. Registrarse y verificar el email.
3. Si pide un **Project**, crear uno (es solo una carpeta). Ejemplo:
   `estacion-meteo`.
4. Clic en **New Deployment**.
5. En **Choose Plan**, elegir **Serverless**.
6. Dejar **Spend Limit = 0**. Eso evita cargos por excedente.
7. Nombre del deployment: `estacion-meteo-broker`.
8. Aceptar términos y clic en **Deploy**.
9. Esperar a que el estado diga **Running**.

Si la web pide tarjeta, revisar que `Spend Limit` siga en `0`.

## Paso 2: copiar los datos de conexión

En **Overview** del deployment copiar el **Address**. En este proyecto:

```text
Host:  f0f06e6f.ala.us-east-1.emqxsl.com
Puerto MQTT/TLS: 8883
```

No usar el puerto `8084`: es WebSocket para navegador.

## Paso 3: crear usuario MQTT

El usuario de la cuenta EMQX **no** es el usuario MQTT.

1. Menú: **Access Control → Authentication**.
2. Clic en **Add**.
3. Completar:

```text
Username: estacion-meteo
Password: clave-larga-y-secreta
```

4. Clic en **Confirm**.

Ese mismo par se carga en backend y ESP32. La contraseña no se versiona.

## Paso 4: backend

Editar `backend/credentials.py` (no versionado):

```python
MQTT_HOST = "f0f06e6f.ala.us-east-1.emqxsl.com"
MQTT_PORT = 8883
MQTT_TLS = True

MQTT_USER = "estacion-meteo"
MQTT_PASS = "la-clave-creada-en-el-paso-3"

MQTT_CA_CERTS = None
MQTT_TLS_INSECURE = False
```

Reiniciar como Administrador:

```powershell
Restart-Service EstacionBackend
```

Verificar <http://127.0.0.1:8000/health>:

```json
{
  "mqtt": "conectado",
  "broker": "f0f06e6f.ala.us-east-1.emqxsl.com:8883",
  "mqtt_tls": true
}
```

## Paso 5: ESP32

1. Flashear `firmware/Test_MQTT_buffer/Test_MQTT_buffer.ino`.
2. Abrir Monitor Serie a 115200 baud.
3. Conectarse a `EstacionMeteo-Config` o entrar a `http://192.168.4.1`.
4. Cargar:

| Campo | Valor |
|---|---|
| Wi-Fi SSID | Red actual |
| Wi-Fi password | Clave de esa red |
| MQTT host | `f0f06e6f.ala.us-east-1.emqxsl.com` |
| MQTT puerto | `8883` |
| MQTT usuario | `estacion-meteo` |
| MQTT password | La clave del paso 3 |
| TLS | `1` |

Para reabrir el portal sin reflashear, enviar `config` por el Monitor
Serie (115200 baud). Funciona aunque el ESP32 ya esté conectado a Wi-Fi.

**Alternativa sin portal:** en el Monitor Serie, enviar en una sola línea:

```text
mqtt f0f06e6f.ala.us-east-1.emqxsl.com 8883 estacion-meteo <clave-del-paso-3> 1
```

El firmware guarda el host, puerto, usuario, clave y TLS en `Preferences`,
se reconecta y no imprime la clave. Para confirmar dónde está apuntando:

```text
estado
```

Debe mostrar `broker=f0f06e6f.ala.us-east-1.emqxsl.com:8883`, `TLS=si` y
`usuario='estacion-meteo'`.

## Paso 6: prueba rápida con MQTTX

Opcional, con <https://mqttx.app/>:

| Campo | Valor |
|---|---|
| Host | `f0f06e6f.ala.us-east-1.emqxsl.com` |
| Port | `8883` |
| TLS | On |
| Username | `estacion-meteo` |
| Password | La clave del paso 3 |

Suscribirse a `estacion/telemetria`. Publicar `hola`. Si aparece, el
buzón funciona.

## Problemas comunes

| Síntoma | Causa probable |
|---|---|
| `Authentication failed` | Se usó el usuario de EMQX en vez del usuario MQTT, o la clave es otra. |
| No conecta | Host mal copiado, puerto `1883` o TLS apagado. |
| `/health` sigue local | Falta reiniciar `EstacionBackend` con permisos de administrador. |
| No llegan datos | Backend y ESP32 no usan el mismo host o el mismo tópico. |
| `/health` dice `mqtt: conectado` pero la fuente sigue en `SIGA-INTA (fallback)` u `open-meteo (fallback)` | El backend está bien; el ESP32 no publica. Enviar `estado` por serie y verificar broker, TLS y que reciba datos del Nano (`[BUFFER] Encolado`). |
| Aparece cobro | `Spend Limit` quedó mayor que 0. |

EMQX apaga un deployment sin clientes conectados durante 30 días. Con la
estación en marcha eso no ocurre.
