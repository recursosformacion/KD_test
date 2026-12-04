# MatchFinder para Kodi

Addon para Kodi 20/21 (Omega), compatible con Windows y Raspberry Pi.

## Organización principal

MatchFinder presenta cuatro apartados independientes:

1. **TV**: TDT nacionales y autonómicos, además de otras cadenas. Genera `tv.m3u` para IPTV Simple Client.
2. **RADIO**: emisoras organizadas por país y región. Genera `radio.m3u` independiente para IPTV Simple Client.
3. **FÚTBOL**: agenda de partidos y descubrimiento de fuentes deportivas dentro del propio addon. No genera una lista de partidos en IPTV Simple Client. El club seguido se configura en Ajustes y el valor inicial es **FC Barcelona**.
4. **INVESTIGACIÓN LaLiga**: espacio documental separado para registrar servicios públicos, encuentros, países, condiciones de acceso y resultados de comprobación. Permite exportar el expediente a JSON.

Las dos listas se guardan en la carpeta configurada en Ajustes → Salida. Si el ajuste antiguo apuntaba a un archivo M3U, se conserva su carpeta y se crean allí `tv.m3u` y `radio.m3u`.

## Catálogos y fuentes

- TDT española: TDTChannels, con comprobación de disponibilidad.
- Radio: TDTChannels; el catálogo mundial puede ampliarse con Radio Browser.
- Catálogo mundial de TV: IPTV-org.
- Descubrimiento deportivo: fuentes públicas accesibles mediante el flujo de exploración existente; no equivale a una búsqueda global de todas las retransmisiones disponibles.

## Fútbol: alcance de esta versión

El club seguido es configurable (por defecto FC Barcelona) y la agenda puede mostrar sus próximos encuentros o los partidos de las competiciones principales. Las emisiones deportivas verificadas se conservan en el catálogo interno y ya no se mezclan con las listas de TV/Radio.

La asociación automática de fuentes con cada partido y la comprobación específica por encuentro son la siguiente fase de desarrollo; esta versión todavía no garantiza que haya una fuente disponible para cada partido ni que un enlace verificado vaya a reproducirse en Kodi.

## Seguridad y compatibilidad

- No se entra automáticamente en grupos privados ni se eluden restricciones, DRM o autenticación.
- El comprobador rechaza destinos locales/privados y vuelve a validar redirecciones para reducir riesgos SSRF.
- Compatible con Python 3 de Kodi 20/21.

## Pruebas

```bash
python -m unittest discover -s tests -v
python -m compileall -q addon.py service.py resources tests
```


## Investigación LaLiga (0.11.0)

La nueva entrada mantiene una base independiente (research.sqlite) y no altera los catálogos, listas M3U, escáner Telegram ni reproducción actuales. Registra dominios públicos y referencias documentales; no almacena URLs de reproducción, no descarga emisiones y no las reproduce. Consulta docs/RESEARCH.md para los estados de comprobación, criterios de evidencia y límites.
