# Arquitectura MatchFinder 0.2

Extensión Kodi Python 3 con módulos independientes y persistencia local:

- addon.py: menú, progreso, notificaciones y coordinación.
- config.py: lectura y normalización de ajustes.
- telegram_client.py: autenticación y lectura de mensajes mediante Telethon.
- link_extractor.py: extracción de URLs HTTP/HTTPS.
- quality_checker.py: validación HTTP y detección HLS.
- m3u_writer.py: escritura atómica de la lista M3U.
- storage/channel_repository.py: catálogo e historial SQLite.
- utils.py: logging de Kodi.

## Flujo previsto

1. El usuario administra los canales desde Kodi o los ajustes del addon.
2. El catálogo persiste en el perfil privado de Kodi.
3. Se leen mensajes recientes de los canales activos.
4. Se extraen y deduplican enlaces.
5. Se comprueba su accesibilidad y, si procede, el manifiesto HLS.
6. Se registra la evaluación y se actualiza el estado del canal.
7. Se escribe una M3U local.

## Estados del catálogo

active, pending, suspect y archived. A los 14 días sin enlaces válidos un canal pasa a suspect; a los 30 días pasa a archived. Los registros archivados no se borran automáticamente y pueden recuperarse. Los candidatos pendientes no pasan a activos por una tasa de validez: la activación requiere una decisión explícita.

## Persistencia y seguridad

La base de datos channels.sqlite y la sesión de Telegram quedan en el perfil privado del addon, fuera del directorio de instalación. No se almacenan mensajes completos ni credenciales en el catálogo.

El comprobador rechaza destinos locales/privados y vuelve a validar redirecciones para reducir el riesgo SSRF. Esta validación no elimina por completo riesgos como DNS rebinding. Solo se admiten HTTP/HTTPS. No se intenta eludir DRM, autenticación ni controles de acceso.
