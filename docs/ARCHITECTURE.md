# Arquitectura MatchFinder 0.1

El addon es una extensión Kodi Python 3 con una interfaz mínima y módulos independientes:

- `addon.py`: menú, progreso, notificaciones y coordinación.
- `config.py`: lectura y normalización de ajustes.
- `telegram_client.py`: autenticación de usuario y lectura del historial reciente mediante Telethon.
- `link_extractor.py`: extracción de URLs HTTP/HTTPS desde texto y botones URL.
- `quality_checker.py`: validación de destinos públicos, HTTP y detección de manifiestos HLS.
- `m3u_writer.py`: escritura atómica de la lista M3U.
- `utils.py`: logging de Kodi.

## Flujo

1. El usuario inicia manualmente la búsqueda desde el addon.
2. Telethon consulta los canales configurados y filtra mensajes de las últimas dos horas.
3. Se extraen y deduplican enlaces web.
4. Se comprueba su accesibilidad y, si procede, el manifiesto HLS.
5. Se escribe una M3U local mediante reemplazo atómico.

No hay servicio remoto, backend ni envío de credenciales a terceros.

## Seguridad

- No se almacenan credenciales en el código.
- La sesión de Telegram queda en el directorio de perfil de Kodi.
- Se rechazan destinos locales/privados y se vuelve a validar cada redirección para reducir el riesgo SSRF.
- No se admiten esquemas distintos de HTTP/HTTPS.
- No se intenta eludir DRM, autenticación, restricciones geográficas ni controles de acceso.
