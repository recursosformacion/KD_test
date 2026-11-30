# MatchFinder para Kodi

Addon privado de Kodi para recopilar y verificar enlaces HTTP/HTTPS publicados en fuentes de Telegram que el usuario haya configurado, y generar una lista M3U local para IPTV Simple Client.

## Objetivo de la primera versión

- Kodi 20 (Nexus) y Kodi 21 (Omega), Python 3.
- Lectura del historial reciente de Telegram mediante Telethon.
- Catálogo local de canales SQLite, con altas manuales, candidatos pendientes e historial de evaluaciones.
- Extracción de enlaces del texto, entidades de texto y botones URL.
- Comprobación HTTP y detección de manifiestos HLS.
- Generación de M3U local.

## Estructura

- addon.py: interfaz y coordinación Kodi.
- resources/lib/: Telegram, extracción, comprobación, M3U y persistencia.
- resources/settings.xml: configuración del addon.
- docs/INSTALL.md: instalación y configuración.
- docs/ARCHITECTURE.md: diseño y seguridad.
- docs/CHANNEL_CATALOG.md: modelo del catálogo de canales.
- tests/: pruebas unitarias.

## Instalación

La instalación y el requisito de Telethon están descritos en docs/INSTALL.md. La compatibilidad de instalación de dependencias depende de la distribución y de cómo se haya instalado Kodi.

## Seguridad y uso

El usuario administra los canales que incorpora. El addon no incluye credenciales ni consulta directorios externos por defecto. No elude DRM, autenticación, restricciones geográficas ni controles de acceso.
