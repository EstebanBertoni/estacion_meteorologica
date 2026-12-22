# Servidor en Debian 13 (paso a paso)

Guía para dejar el backend de la estación corriendo 24/7 en una PC con
**Debian 13 (amd64)**, sin escritorio, administrada por SSH.

Esta PC reemplaza a la notebook como servidor central: recibe MQTT desde
EMQX, guarda en SQLite y sirve el dashboard.

## 1. Instalación de Debian

1. Descargar ISO **Debian 13 netinst amd64** desde https://www.debian.org/.
2. Crear USB booteable (Rufus/Ventoy).
3. Instalar con:
   - Idioma/región a elección.
   - Nombre de host: `estacion-meteo` (o el que prefieras).
   - Dominio: `localdomain` (o vacío).
   - Usuario normal: `esteb` (o el tuyo).
   - Particionado: **Guided - use entire disk** → **All files in one partition**.
   - Selección de software:
     - [x] SSH server
     - [x] standard system utilities
     - [ ] sin entorno de escritorio
   - Instalar GRUB en el disco (`/dev/sda`).

Al reiniciar, iniciar sesión con el usuario creado.

## 2. Primeros comandos (como usuario)

Comprobar red y sistema:

```bash
ip a
cat /etc/os-release
free -h
df -h
```

Si `sudo` no está disponible, reiniciar en **Recovery mode** (GRUB →
Advanced options → recovery mode → **root**) y configurarlo:

```bash
mount -o remount,rw /
apt update
apt install -y sudo
usermod -aG sudo esteb
exit
reboot
```

> Cambiar `esteb` por tu usuario. Al reiniciar, entrar como usuario normal.

Si en “Software selection” no marcaste **SSH server**, instalarlo después:

```bash
sudo apt update
sudo apt install -y openssh-server
sudo systemctl enable --now ssh
sudo systemctl status ssh
```

Probar:

```bash
sudo whoami
```

Debe responder `root`.

## 3. Actualizar e instalar paquetes

```bash
sudo apt update
sudo apt upgrade -y
sudo apt install -y python3 python3-venv python3-pip git curl ca-certificates
```

Verificar:

```bash
python3 --version
git --version
```

## 4. (Recomendado) SSH desde otra PC

En la PC servidora, ver la IP:

```bash
hostname -I
```

Desde esta PC (Windows):

```powershell
ssh esteb@IP-DE-LA-PC
```

Así podés copiar/pegar los comandos siguientes.

## 5. Copiar el proyecto

Opción A — clonar desde GitHub:

```bash
cd ~
git clone https://github.com/EstebanBertoni/estacion_meteorologica.git
cd estacion_meteorologica
```

Opción B — copiar la carpeta por SCP desde Windows:

```powershell
scp -r C:\Users\esteb\Desktop\estacion_meteo esteb@IP-DE-LA-PC:~/estacion_meteorologica
```

## 6. Crear entorno virtual e instalar dependencias

```bash
cd ~/estacion_meteorologica/backend
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

## 7. Configurar credenciales

Crear `backend/credentials.py` (no se versiona). Usar como base:

```bash
cp credentials.py.example credentials.py
nano credentials.py
```

Completar al menos:

- `MQTT_HOST`, `MQTT_PORT`, `MQTT_TLS`
- `MQTT_USER`, `MQTT_PASS`
- coordenadas/umbrales si hace falta

Guardar con `Ctrl+O`, Enter, `Ctrl+X`.

## 8. Probar el backend manualmente

```bash
cd ~/estacion_meteorologica/backend
source .venv/bin/activate
python -m uvicorn main:app --host 0.0.0.0 --port 8000
```

Desde otra PC en la misma red:

```text
http://IP-DE-LA-PC:8000
```

Y revisar:

```text
http://IP-DE-LA-PC:8000/health
```

Si funciona, detener con `Ctrl+C`.

## 9. Instalar como servicio (arranque automático)

Copiar la plantilla del repo:

```bash
sudo cp ~/estacion_meteorologica/backend/estacion-meteo.service.example /etc/systemd/system/estacion-meteo.service
```

Editar usuario/rutas si cambian:

```bash
sudo nano /etc/systemd/system/estacion-meteo.service
```

Habilitar e iniciar:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now estacion-meteo.service
sudo systemctl status estacion-meteo.service
```

Comandos útiles:

```bash
sudo systemctl restart estacion-meteo.service
sudo systemctl stop estacion-meteo.service
journalctl -u estacion-meteo.service -f
```

## 10. Tailscale (acceso remoto)

Instalar:

```bash
curl -fsSL https://tailscale.com/install.sh | sh
sudo tailscale up
```

Abrir el enlace que muestra, iniciar sesión y confirmar.

Ver IP de Tailscale:

```bash
tailscale ip -4
```

Desde otro dispositivo (con Tailscale en la misma cuenta):

```text
http://IP-TAILSCALE:8000
```

Recomendado en el panel de Tailscale:
- habilitar “Run at startup” (ya queda por systemd en Linux);
- desactivar expiración de clave para este servidor;
- no usarlo como Exit Node.

## 11. Firewall (opcional pero recomendado)

Si activás UFW, permitir SSH y el puerto del backend (solo en red local o
Tailscale según prefieras):

```bash
sudo apt install -y ufw
sudo ufw allow OpenSSH
sudo ufw allow 8000/tcp
sudo ufw enable
sudo ufw status
```

> Si solo vas a acceder por Tailscale, se puede restringir más adelante.

## 12. Verificación final

- `sudo systemctl status estacion-meteo.service` → activo.
- `curl http://127.0.0.1:8000/health` → responde JSON.
- Desde otro dispositivo por Tailscale: carga el dashboard.
- La bitácora debe crecer en `backend/logs/bitacora_estacion.txt`.
- Si el ESP32 publica, `/health` debe mostrar `fuente_sensores: "estacion"`.

## 13. Mantenimiento

- Actualizar sistema:

```bash
sudo apt update && sudo apt upgrade -y
```

- Actualizar código:

```bash
cd ~/estacion_meteorologica
git pull
sudo systemctl restart estacion-meteo.service
```

- Backup: copiar `backend/estacion_meteo.db`, `backend/credentials.py` y
  `backend/backups/`.

## Notas

- La PC debe quedar encendida, con Internet y Tailscale activo.
- Si se corta la luz/Internet, el dashboard remoto cae; cuando vuelve, el
  servicio arranca solo (si está habilitado).
- No exponer el puerto 8000 a Internet sin HTTPS y `COOKIE_SECURE=True`.
