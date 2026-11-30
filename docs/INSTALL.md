# Instalación y configuración en Raspberry Pi

## 1. Requisitos

- Kodi 20 o 21 con Python 3.
- Cuenta de Telegram.
- API ID y API hash propios, obtenidos en https://my.telegram.org.
- Acceso autorizado a los canales o chats configurados.
- IPTV Simple Client instalado en Kodi.

## 2. Instalar Telethon

MatchFinder utiliza la API pública de usuario de Telegram mediante Telethon para consultar el historial reciente. Telethon no forma parte de la biblioteca estándar de Python y debe estar instalado en el mismo entorno Python que utiliza Kodi.

En Raspberry Pi OS, identifica primero el intérprete Python asociado a Kodi. Instala Telethon en ese entorno, no en un Python distinto:

```bash
python3 -m pip install 'Telethon>=1.36,<2'
```

En distribuciones inmutables como LibreELEC, no ejecutes este comando a ciegas: el sistema puede no permitir instalar paquetes en el Python de Kodi. En ese caso habrá que preparar un paquete Kodi específico o un servicio local auxiliar. La versión actual detecta la ausencia de Telethon y muestra un error explicativo.

## 3. Configurar el addon

En Ajustes de MatchFinder:

1. Introduce API ID y API hash.
2. Introduce el teléfono de Telegram en formato internacional.
3. Añade los nombres públicos o identificadores de los canales/chats separados por comas.
4. Selecciona dónde guardar `matchfinder.m3u`.
5. Ajusta el timeout si lo necesitas.

La primera ejecución solicitará el código de inicio de sesión de Telegram y, si está activada, la contraseña de verificación en dos pasos. La sesión queda guardada en el perfil privado del addon. No compartas ese archivo ni tus credenciales.

## 4. IPTV Simple Client

En IPTV Simple Client:

1. Selecciona ubicación de lista M3U local.
2. Indica exactamente la misma ruta configurada en MatchFinder.
3. Guarda los ajustes y actualiza la lista de canales.

## Limitaciones de esta versión

- Solo recoge URLs HTTP/HTTPS presentes en el texto o botones URL de mensajes recientes (ventana de dos horas).
- No pulsa botones callback ni resuelve enlaces protegidos.
- No extrae enlaces de páginas web.
- La comprobación HTTP/HLS es técnica: una respuesta HTTP correcta no garantiza que el vídeo pueda reproducirse.
- Los enlaces que requieran cabeceras, cookies, DRM, autenticación adicional o motores externos pueden no funcionar en IPTV Simple Client.
- El análisis HLS identifica variantes del manifiesto maestro; no mide de forma sostenida la calidad real del vídeo.
- Configura únicamente fuentes para las que tengas autorización.
