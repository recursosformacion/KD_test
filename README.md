# MatchFinder para Kodi

Addon privado de Kodi para recopilar y verificar enlaces HTTP/HTTPS publicados en fuentes de Telegram que el usuario esté autorizado a consultar, y generar una lista M3U local para IPTV Simple Client.

## Objetivo de la primera versión

- Kodi 20 (Nexus) y Kodi 21 (Omega), Python 3.
- Raspberry Pi.
- Lectura del historial reciente de Telegram mediante Telethon.
- Extracción de enlaces del texto, entidades de texto y botones URL.
- Comprobación básica HTTP y detección de manifiestos HLS.
- Generación de M3U local.

## Estructura

- `addon.py`: interfaz y coordinación Kodi.
- `resources/lib/`: Telegram, extracción, comprobación y M3U.
- `resources/settings.xml`: configuración del addon.
- `docs/INSTALL.md`: instalación y configuración.
- `docs/ARCHITECTURE.md`: diseño y seguridad.
- `tests/`: pruebas unitarias iniciales.

## Instalación

La instalación y el requisito de Telethon están descritos en [docs/INSTALL.md](docs/INSTALL.md). La compatibilidad de instalación de dependencias depende de la distribución de Raspberry Pi y de cómo se haya instalado Kodi.

## Seguridad y uso

No se incluyen credenciales. Configura únicamente canales y fuentes para los que tengas autorización. MatchFinder no busca retransmisiones ilícitas, no extrae enlaces de webs, no elude DRM ni controles de acceso.
