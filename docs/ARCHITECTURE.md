# Arquitectura MatchFinder 0.10.0

Addon Kodi Python 3 con catálogo SQLite en el perfil privado.

## Navegación

El menú principal contiene tres áreas independientes:

- **TV**: TDT y otras cadenas; exportación a `tv.m3u`.
- **RADIO**: emisoras; exportación a `radio.m3u`.
- **FÚTBOL**: agenda y fuentes deportivas dentro de MatchFinder. Las fuentes deportivas no se exportan a IPTV Simple Client.

El club seguido se guarda en Ajustes (`football_club`) y usa `FC Barcelona` como valor inicial.

## Componentes

- `addon.py`: navegación Kodi, actualización independiente de catálogos TV/Radio y reproducción.
- `match_schedule.py`: consulta de calendarios de competiciones.
- `telegram_client.py`: autenticación, búsqueda de fuentes públicas y lectura de publicaciones accesibles mediante Telethon.
- `link_extractor.py`: extracción de URLs y referencias Telegram.
- `scanner.py`: exploración de fuentes, extracción y comprobación de emisiones deportivas.
- `quality_checker.py`: comprobación conservadora de URLs HTTP/HLS y rechazo de páginas HTML.
- `m3u_writer.py`: escritura atómica de listas M3U.
- `storage/channel_repository.py`: persistencia SQLite de fuentes, emisiones candidatas, catálogo e invitaciones.

## Separación de listas

`config.py` resuelve una carpeta común de salida y define dos rutas:

- `tv.m3u`: canales de TV, excluyendo Radio y Fútbol.
- `radio.m3u`: emisoras, con el atributo `radio="true"` cuando corresponde.

El ajuste anterior `m3u_path` se conserva como selector de carpeta compatible: si contiene una ruta terminada en `.m3u`, se utiliza su directorio. No se elimina ni se reinicia la base SQLite del usuario.

## Catálogo de fuentes y emisiones

La tabla `channels` conserva fuentes de Telegram y canales de catálogos oficiales/directorios.

La tabla `stream_candidates` conserva cada URL multimedia descubierta de forma independiente, con título, fuente, categoría, disponibilidad, estado, fecha de descubrimiento y último error.

Los flujos deportivos HLS/directos verificados permanecen en el catálogo interno. No se mezclan en `tv.m3u` ni en `radio.m3u`.

## Próxima fase: partidos y fuentes

La agenda actual proporciona eventos de competiciones y permite filtrar por el club configurado. La base actual todavía no relaciona una emisión con un partido concreto. Para cumplir el diseño completo se necesita incorporar:

1. Identidad estable de partido (competición, temporada, equipos y comienzo).
2. Relación muchos-a-muchos entre partido y fuente/emisión.
3. Actualización del calendario y normalización de nombres de equipos.
4. Comprobación de disponibilidad por fuente y partido, con caducidad de resultados.
5. Vista de partidos globales y filtro del club seguido, mostrando únicamente fuentes operativas para cada encuentro.

No se debe presentar una emisión como fuente de un partido hasta disponer de una relación comprobable.

## Seguridad y límites

La búsqueda Telegram depende de las fuentes públicas accesibles, palabras clave, límites de servicio y mensajes consultables. MatchFinder no entra automáticamente en grupos privados ni elude restricciones, DRM o autenticación.

El comprobador rechaza destinos locales/privados y vuelve a validar redirecciones para reducir riesgos SSRF. Esta validación no elimina por completo riesgos como DNS rebinding.

## Investigación LaLiga (0.11.0)

La entrada nueva **INVESTIGACIÓN LaLiga** es un subsistema documental independiente:

- resources/lib/research/repository.py: persistencia SQLite, validación de referencias públicas y registro de observaciones.
- research.sqlite: base propia en el perfil Kodi; no comparte tablas con channels.sqlite.
- addon.py: menú de investigación, consulta del calendario de LaLiga, alta de servicios, registro de observaciones y exportación JSON.
- docs/RESEARCH.md: alcance, estados, reglas de evidencia y límites.

La entrada registra dominios públicos de servicios, referencias documentales y resultados observados. No obtiene ni reproduce emisiones, no comprueba endpoints de reproducción y no modifica los flujos de TV, RADIO o FÚTBOL. Las referencias a manifiestos multimedia y URLs con parámetros de sesión/token se rechazan.

La huella SHA-256 identifica los campos textuales de una observación; no es una firma de captura ni sustituye la conservación de originales. La exportación se escribe como research-export.json junto a la base de investigación.

**Regla de compatibilidad:** cualquier ampliación de esta área debe conservar su base separada y no reutilizar ni migrar las tablas del catálogo existente.
