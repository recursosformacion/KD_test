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

## Fútbol: comportamiento de la versión 0.10.10

El menú Fútbol contiene únicamente dos entradas:

- **Partidos de [club configurado]**.
- **Todos los partidos**.

Al abrir una de ellas, MatchFinder muestra solo los encuentros que tienen al menos una fuente reproducible asociada de forma comprobable. Al seleccionar una fuente operativa, Kodi inicia la reproducción directamente. Los candidatos genéricos del explorador y las fuentes de Telegram no se mezclan en esta vista.

### Asociación y comprobación

- TVEvents aporta una referencia de canales asociados a eventos; no proporciona por sí mismo la dirección de vídeo.
- Esport3 se obtiene mediante la API de medios de CCMA/3Cat.
- Como Esport3 es un canal lineal, no se presenta como fuente de un partido futuro solo porque el HLS responda.
- Para asociarlo, TVEvents debe marcar el evento como `live`, ESPN debe marcar el encuentro como `in`, deben coincidir los dos equipos y las horas de inicio deben diferir como máximo cuatro horas.
- La dirección multimedia se comprueba antes de mostrarla y se vuelve a comprobar al seleccionarla.
- Si no hay una asociación verificable o la señal no supera la comprobación técnica, el partido no muestra esa fuente.

La versión no garantiza que exista una fuente para cada encuentro. Tampoco clasifica un dominio como legal o ilegal: disponibilidad técnica, identidad del contenido y situación de derechos son cuestiones independientes.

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
