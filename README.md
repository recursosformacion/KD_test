# MatchFinder para Kodi

Addon para Kodi 20/21 (Omega), compatible con Windows y Raspberry Pi.

## Organización principal

MatchFinder presenta tres apartados independientes:

1. **TV**: TDT nacionales y autonómicos, además de otras cadenas. Genera `tv.m3u` para IPTV Simple Client.
2. **RADIO**: emisoras organizadas por país y región. Genera `radio.m3u` independiente para IPTV Simple Client.
3. **FÚTBOL**: agenda de partidos y descubrimiento de fuentes deportivas dentro del propio addon. No genera una lista de partidos en IPTV Simple Client. El club seguido se configura en Ajustes y el valor inicial es **FC Barcelona**.

Las dos listas se guardan en la carpeta configurada en Ajustes → Salida. Si el ajuste antiguo apuntaba a un archivo M3U, se conserva su carpeta y se crean allí `tv.m3u` y `radio.m3u`.

## Catálogos y fuentes

- TDT española: TDTChannels, con comprobación de disponibilidad.
- Radio: TDTChannels; el catálogo mundial puede ampliarse con Radio Browser.
- Catálogo mundial de TV: IPTV-org.
- Descubrimiento deportivo: fuentes públicas accesibles mediante el flujo de exploración existente; no equivale a una búsqueda global de todas las retransmisiones disponibles.

## Fútbol: alcance de esta versión

El club seguido es configurable (por defecto FC Barcelona) y la agenda puede mostrar sus próximos encuentros o los partidos de las competiciones principales. Las emisiones deportivas verificadas se conservan en el catálogo interno y ya no se mezclan con las listas de TV/Radio.

La asociación automática de fuentes con cada partido y la comprobación específica por encuentro son la siguiente fase de desarrollo; esta versión todavía no garantiza que haya una fuente disponible para cada partido ni que un enlace verificado vaya a reproducirse en Kodi.

### Guía de emisiones en España (0.10.5)

- Añade una consulta independiente a la API JSON pública de TVEvents.org para identificar los canales españoles asociados a los partidos del día.
- Solo muestra canales identificados por el proveedor como España; excluye los partidos sin canales españoles y los ya finalizados.
- La respuesta se almacena localmente durante 60 segundos y se puede reutilizar como máximo 15 minutos si falla la conexión.
- Esta guía identifica canales y plataformas; no obtiene direcciones de vídeo ni sustituye la reproducción verificada del apartado FÚTBOL.
- Uso personal no comercial y atribución a TVEvents.org; la consulta respeta su límite publicado de una petición cada cinco segundos.

### Reproducción de fuentes verificadas (0.10.6)

- Cada partido muestra una línea independiente por cada dirección de vídeo activa que identifica a los dos equipos.
- La ficha de cada fuente incluye la dirección directa; el menú contextual permite mostrarla completa.
- MatchFinder vuelve a comprobar la dirección al seleccionarla. Si ya no devuelve un manifiesto HLS o un flujo multimedia directo, no inicia la reproducción y descarta esa fuente de la lista visible.
- Las fuentes de esta función proceden del catálogo local de emisiones verificadas. La guía TVEvents.org sigue siendo informativa y nunca se trata como una fuente de vídeo.
- Proveedor oficial adicional: Esport3 se resuelve mediante las API públicas de geolocalización y medios de CCMA/3Cat. Solo se incorpora a un partido cuando la guía de emisiones asocia expresamente Esport3 con ambos equipos y el HLS devuelto supera la comprobación multimedia.
- La resolución respeta el perfil geográfico que devuelve 3Cat; no fuerza ubicaciones ni evita restricciones territoriales.

## Seguridad y compatibilidad

- No se entra automáticamente en grupos privados ni se eluden restricciones, DRM o autenticación.
- El comprobador rechaza destinos locales/privados y vuelve a validar redirecciones para reducir riesgos SSRF.
- Compatible con Python 3 de Kodi 20/21.

## Pruebas

```bash
python -m unittest discover -s tests -v
python -m compileall -q addon.py service.py resources tests
```
