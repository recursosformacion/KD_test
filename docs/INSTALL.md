# Instalación de MatchFinder en Kodi

## 1. Requisitos

- Kodi 20 (Nexus) o Kodi 21 (Omega).
- Windows, Raspberry Pi OS u otra distribución compatible con Kodi y Python 3.
- Cuenta de Telegram.
- API ID y API hash propios, obtenidos en https://my.telegram.org.
- Acceso autorizado a los canales o chats configurados.
- IPTV Simple Client instalado en Kodi.

## 2. Obtener e instalar el ZIP

Las compilaciones de MatchFinder generan un ZIP de Kodi que incluye Telethon y sus dependencias Python puras. No es necesario instalar Telethon con el Python del sistema ni ejecutar `pip` dentro de Kodi.

1. Abre el repositorio de MatchFinder en GitHub y entra en **Actions**.
2. Abre la ejecución más reciente del flujo **Build Kodi ZIP** que haya terminado correctamente.
3. Descarga el artefacto `matchfinder-kodi-zip`.
4. Extrae el artefacto descargado: dentro estará `plugin.video.matchfinder-0.8.2.zip`.
5. En Kodi, abre **Add-ons → Install from zip file** y selecciona ese ZIP.
6. Si Kodi solicita permitir instalaciones desde orígenes desconocidos, habilita esa opción en los ajustes de Add-ons.

El ZIP contiene esta estructura en su raíz:

```text
plugin.video.matchfinder/
  addon.xml
  addon.py
  resources/
    lib/
      ...
      vendor/
        telethon/
        pyaes/
        rsa/
        pyasn1/
```

No selecciones el ZIP de código fuente generado automáticamente por GitHub; ese archivo no contiene la estructura ni las dependencias del paquete instalable.

## 3. Configurar Telegram

Abre los ajustes de MatchFinder:

1. Introduce API ID y API hash.
2. Introduce el teléfono de Telegram en formato internacional.
3. Elige la carpeta donde se generará `matchfinder.m3u`, o déjala vacía para usar el perfil del addon.
4. Ajusta el timeout si lo necesitas.

La gestión de canales se realiza desde el menú **Gestionar canales**. Puedes añadir directamente un canal activo o incorporarlo como candidato pendiente para verificarlo antes de activarlo.

La primera lectura solicitará el código de inicio de sesión de Telegram y, si está activada, la contraseña de verificación en dos pasos. La sesión queda guardada en el perfil privado del addon. No compartas ese archivo ni tus credenciales.

## 4. IPTV Simple Client

En IPTV Simple Client:

1. Selecciona la ubicación de lista M3U local.
2. Indica exactamente la misma ruta configurada en MatchFinder.
3. Guarda los ajustes y actualiza la lista de canales.

## 5. Raspberry Pi y LibreELEC

El ZIP incluye Telethon y sus dependencias puras de Python, por lo que no depende de que el sistema permita instalar paquetes con `pip`. Esto evita modificar el Python del sistema en distribuciones inmutables como LibreELEC.

La compatibilidad definitiva debe comprobarse en el modelo de Raspberry Pi y versión de Kodi concretos. La compilación del ZIP y los tests automatizados no sustituyen esa prueba en el dispositivo.

## Limitaciones

- Solo recoge URLs HTTP/HTTPS presentes en el texto o botones URL de mensajes recientes (ventana de dos horas).
- No pulsa botones callback ni resuelve enlaces protegidos.
- No extrae enlaces de páginas web.
- La comprobación HTTP/HLS es técnica: una respuesta HTTP correcta no garantiza que el vídeo pueda reproducirse.
- Los enlaces que requieran cabeceras, cookies, DRM, autenticación adicional o motores externos pueden no funcionar en IPTV Simple Client.
- El análisis HLS identifica variantes del manifiesto maestro; no mide de forma sostenida la calidad real del vídeo.
- Configura únicamente fuentes para las que tengas autorización.
