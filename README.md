# MatchFinder para Kodi

Addon para Kodi 20/21 (Omega), compatible con Windows y Raspberry Pi.

## Organización principal

MatchFinder presenta tres apartados independientes:

1. **TV**: TDT nacionales y autonómicos, además de otras cadenas. Genera `tv.m3u` para IPTV Simple Client.
2. **RADIO**: emisoras organizadas por país y región. Genera `radio.m3u` independiente para IPTV Simple Client.
3. **FÚTBOL**: agenda de partidos y fuentes disponibles dentro del propio addon. No genera una lista de partidos en IPTV Simple Client. El club seguido se configura en Ajustes y el valor inicial es **FC Barcelona**.

Las dos listas se guardan en la carpeta configurada en Ajustes → Salida. Si el ajuste antiguo apuntaba a un archivo M3U, se conserva su carpeta y se crean allí `tv.m3u` y `radio.m3u`.

## Catálogos y fuentes

- TDT española: TDTChannels, con comprobación de disponibilidad.
- Radio: TDTChannels; el catálogo mundial puede ampliarse con Radio Browser.
- Catálogo mundial de TV: IPTV-org.
- Agenda de fútbol: ESPN para los encuentros y TVEvents como referencia de programación/canales.
- Proveedor oficial integrado: Esport3 mediante los servicios públicos de geolocalización y medios de CCMA/3Cat.

## Fútbol: comportamiento actual (0.10.24)

El menú Fútbol contiene los partidos del club seguido y la agenda completa. MatchFinder combina:

- ESPN para la identidad y el estado del encuentro.
- TVEvents para anuncios de canales y programación.
- Esport3 como fuente oficial integrada cuando su emisión está activa.
- Listas M3U externas para importar candidatos específicos de eventos.

Las fuentes oficiales que se pueden asociar y comprobar se muestran como disponibles. Las entradas importadas de M3U se muestran como **NO VERIFICADA**: la importación no consulta sus URLs. Solo se comprueba la dirección cuando el usuario selecciona esa fuente para reproducirla; si no entrega vídeo reproducible, MatchFinder la descarta.

La asociación de una fuente de evento exige que el título identifique a los dos equipos del encuentro. Un canal genérico no se convierte en una emisión específica del partido por el mero hecho de estar listado.

## Seguridad y compatibilidad

- El comprobador rechaza destinos locales/privados y vuelve a validar redirecciones para reducir riesgos SSRF.
- Esta protección es una medida de seguridad de red; no es una clasificación jurídica de la dirección.
- Compatible con Python 3 de Kodi 20/21.

## Pruebas

```bash
python -m unittest discover -s tests -v
python -m compileall -q addon.py service.py resources tests
```

## Investigación

- [Cómo descubre fuentes deportivas The Crew](docs/RESEARCH_THE_CREW.md).
- [Fuentes oficiales de emisoras y plataformas deportivas](docs/RESEARCH_OFFICIAL_BROADCASTERS.md).

## EasyProxy

El cliente EasyProxy queda como integración opcional heredada. La importación M3U de terceros no depende de un servidor EasyProxy externo ni de un PC en la red: las direcciones importadas se entregan a la comprobación normal de MatchFinder al seleccionarlas.

## Fuentes externas de fútbol (0.10.24)

MatchFinder puede importar candidatos de eventos desde una lista M3U externa configurable en **Ajustes → Fuentes de terceros**. La URL inicial apunta al archivo de eventos publicado en el repositorio comunitario jamie-203/daddylivehd-m3u:

`https://raw.githubusercontent.com/jamie-203/daddylivehd-m3u/main/daddylive-events.m3u8`

El importador solo lee metadatos M3U de grupos de fútbol y relaciona el título del evento con los dos equipos de la agenda ESPN. Antes de ofrecer una dirección como candidata específica, comprueba la unicidad de la URL dentro de la lista: si una misma URL aparece asociada a títulos de eventos distintos, se clasifica como ambigua y **no se atribuye a ningún partido**. Solo las URLs inequívocas se conservan como **pendiente / no verificada**. No se realiza una prueba de reproducción durante la importación; la comprobación técnica se hace al seleccionar el candidato. Una URL única en el M3U tampoco garantiza por sí sola que el vídeo corresponda realmente al encuentro: eso solo se confirma al reproducirlo. La lista y sus enlaces son mantenidos por terceros, pueden cambiar o dejar de funcionar y no constituyen una garantía de autorización de distribución.

La importación utiliza una caché local de cinco minutos, con reutilización de la última lista guardada si la descarga falla. No incorpora el extractor ni el proxy de otros proyectos.
