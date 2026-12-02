# Arquitectura MatchFinder 0.9.1

Addon Kodi Python 3 con catálogo SQLite en el perfil privado.

## Responsabilidades

- `addon.py`: navegación Kodi, gestión de fuentes, gestión de emisiones, favoritos y QR de invitaciones.
- `telegram_client.py`: autenticación, búsqueda de fuentes públicas y lectura de publicaciones accesibles mediante Telethon.
- `link_extractor.py`: extracción de URLs y clasificación de referencias Telegram.
- `scanner.py`: exploración de fuentes, extracción, clasificación, verificación y generación M3U.
- `quality_checker.py`: comprobación conservadora de URLs HTTP/HLS y rechazo de páginas HTML.
- `storage/channel_repository.py`: persistencia SQLite de fuentes, emisiones candidatas, catálogo e invitaciones.

## Separación de fuentes y emisiones

La tabla `channels` conserva las fuentes que MatchFinder consulta (canales/grupos Telegram y fuentes añadidas manualmente).

La tabla `stream_candidates` conserva cada dirección multimedia encontrada de forma independiente:
- URL única, título y fuente de procedencia.
- Categoría y estado de disponibilidad.
- Estado de decisión del usuario: `pending`, `active`, `disabled` o `rejected`.
- Fecha de descubrimiento, última comprobación y último error.

Volver a descubrir una URL actualiza sus datos técnicos, pero **nunca cambia su estado de activación**. Encontrar una dirección válida no activa automáticamente ni la fuente ni la emisión.

## Flujo de exploración

1. Al arrancar Kodi, el servicio ejecuta una exploración si está habilitada y existe una sesión Telegram autorizada.
2. Se consultan las fuentes activas/sospechosas y las fuentes pendientes, incluidas las añadidas manualmente.
3. Las fuentes se vuelven a leer aunque ya tengan una URL antigua guardada.
4. Se extraen todas las URLs HTTP/HTTPS diferentes de los mensajes accesibles.
5. Cada emisión verificada se registra como candidata independiente; no se limita a guardar la mejor URL de cada fuente.
6. Las invitaciones privadas se registran para intervención humana; nunca se aceptan automáticamente.
7. Solo las emisiones con estado `active` se incorporan al grupo Fútbol de la M3U. Las pendientes y desactivadas permanecen guardadas y visibles en la gestión.

## Límites y seguridad

La búsqueda de canales por palabras clave no equivale a una búsqueda global de todas las publicaciones de Telegram. El alcance real depende de las fuentes públicas accesibles, los límites de Telegram, las palabras clave y los mensajes recientes. MatchFinder no entra automáticamente en grupos privados ni elude restricciones, DRM o autenticación.

El comprobador rechaza destinos locales/privados y vuelve a validar redirecciones para reducir riesgos SSRF. Esta validación no elimina por completo riesgos como DNS rebinding.
