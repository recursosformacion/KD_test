# Arquitectura MatchFinder 0.3

Addon Kodi Python 3 con módulos independientes y persistencia SQLite en el perfil privado:

- addon.py: menú, gestión del catálogo, progreso, notificaciones y coordinación.
- config.py: lectura de ajustes y rutas.
- telegram_client.py: autenticación y lectura de mensajes mediante Telethon.
- link_extractor.py: extracción de URLs HTTP/HTTPS.
- quality_checker.py: validación HTTP y detección HLS.
- m3u_writer.py: escritura atómica de la lista M3U.
- storage/channel_repository.py: catálogo, historial y ciclo de vida de canales.
- utils.py: logging de Kodi.

## Flujo

1. El usuario administra los canales en Kodi.
2. Los canales activos se leen desde SQLite.
3. Telethon consulta los mensajes recientes de cada canal activo.
4. Los candidatos pendientes se pueden verificar individualmente desde su ficha, sin activarlos.
5. Se extraen y deduplican enlaces.
6. Se comprueba su accesibilidad y, si procede, el manifiesto HLS.
7. Se registra por canal el total y los enlaces válidos.
8. Se actualiza el estado por inactividad y se escribe la M3U.

## Gestión del catálogo

Los estados son active, pending, suspect y archived. La interfaz permite altas directas y altas pendientes, consulta, verificación puntual de candidatos, activación/restauración, marcar sospechoso, archivar y eliminación explícita. Los candidatos pendientes no se activan automáticamente.

Tras 14 días sin enlaces válidos se marca suspect; tras 30 días se marca archived. El archivado conserva los datos y el historial. Un enlace válido reciente reinicia el periodo de inactividad.

## Persistencia y seguridad

La base de datos channels.sqlite y la sesión de Telegram quedan en el perfil privado del addon. No se almacenan mensajes completos ni credenciales en el catálogo.

El comprobador rechaza destinos locales/privados y vuelve a validar redirecciones para reducir el riesgo SSRF. Esta validación no elimina por completo riesgos como DNS rebinding. Solo se admiten HTTP/HTTPS. No se intenta eludir DRM, autenticación ni controles de acceso.
