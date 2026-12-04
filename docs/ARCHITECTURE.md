# Arquitectura MatchFinder 0.10.10

Addon Kodi Python 3 con catálogo SQLite en el perfil privado.

## Navegación

El menú principal contiene tres áreas independientes:

- **TV**: TDT y otras cadenas; exportación a `tv.m3u`.
- **RADIO**: emisoras; exportación a `radio.m3u`.
- **FÚTBOL**: dos entradas, partidos del club configurado y todos los partidos. La selección de un encuentro conduce directamente a sus fuentes disponibles; seleccionar una fuente inicia la reproducción.

El club seguido se guarda en Ajustes (`football_club`) y usa `FC Barcelona` como valor inicial.

## Componentes principales

- `addon.py`: navegación Kodi, actualización independiente de catálogos TV/Radio y reproducción.
- `resources/lib/match_schedule.py`: consulta de calendarios y asociación de eventos deportivos.
- `resources/lib/broadcast_schedule.py`: consulta de la referencia de programación/canales de TVEvents.
- `resources/lib/threecat_live.py`: resolución de la señal lineal Esport3 mediante los servicios de geolocalización y medios de CCMA.
- `resources/lib/quality_checker.py`: comprobación técnica de redirecciones, HLS y medios directos, además de protección SSRF.
- `resources/lib/m3u_writer.py`: escritura de listas M3U.
- `resources/lib/storage/channel_repository.py`: persistencia SQLite de catálogo y candidatos.

Los módulos `telegram_client.py`, `link_extractor.py` y `scanner.py` permanecen como herramientas heredadas de exploración del catálogo general. Sus candidatos genéricos —incluidos los de Telegram— no se consultan en la vista Fútbol ni se usan para asociar partidos. La vista Fútbol solo incorpora proveedores que aporten una asociación estructurada entre evento y emisión.

## Separación de listas

`config.py` resuelve una carpeta común de salida y define dos rutas:

- `tv.m3u`: canales de TV, excluyendo Radio y Fútbol.
- `radio.m3u`: emisoras, con el atributo `radio="true"` cuando corresponde.

El ajuste anterior `m3u_path` se conserva como selector de carpeta compatible: si contiene una ruta terminada en `.m3u`, se utiliza su directorio. No se elimina ni se reinicia la base SQLite del usuario.

## Asociación de partidos y fuentes

- ESPN proporciona los partidos, equipos, competición, hora y estado.
- TVEvents aporta una referencia de programación y canales; no se trata como dirección multimedia.
- Los candidatos guardados por el explorador genérico no se incorporan a la lista de fuentes de Fútbol.
- Esport3 se resuelve por la API pública de medios de CCMA.
- La asociación de una señal lineal exige coincidencia de ambos equipos, estado `live` en TVEvents, estado `in` en ESPN y diferencia máxima de cuatro horas entre horas de inicio.
- La URL HLS se comprueba técnicamente antes de ofrecerla y se revalida al reproducir.
- No se presenta una fuente solo porque el dominio responda o porque el canal tenga un HLS disponible.

La implementación no interpreta la legalidad a partir del dominio. Identidad del contenido, disponibilidad técnica y derechos se mantienen como dimensiones separadas.

## Fuentes e investigación

- `docs/RESEARCH_THE_CREW.md`: análisis del modelo remoto de catálogos, agendas, coincidencia y resolutores de The Crew.
- `docs/RESEARCH_OFFICIAL_BROADCASTERS.md`: estado de investigación de RTVE, 3Cat, Aragón Play y EITB. Las fuentes que todavía no tienen un feed y una ruta de reproducción verificados no se integran.

## Seguridad

El comprobador rechaza destinos locales/privados y vuelve a validar redirecciones para reducir riesgos SSRF. Esta validación es una protección de red independiente de cualquier valoración sobre disponibilidad, reputación o situación jurídica del dominio.
