# Investigación: fuentes deportivas de emisoras y plataformas oficiales

Fecha de revisión: 4 de diciembre de 2026.

## Criterio

Una fuente solo se integra cuando podemos identificar de forma reproducible:

- el evento concreto (equipos/competición);
- la hora y el estado de la emisión;
- el proveedor y el canal o emisión digital;
- un medio reproducible oficial o una URL de reproducción que la propia plataforma publique;
- la correspondencia entre ese medio y el evento.

Que una página cargue o que un HLS responda no demuestra que esté emitiendo el partido anunciado. Tampoco se deduce la situación de derechos a partir del nombre del dominio.

## RTVE / Teledeporte Play

**Hallazgo confirmado:** RTVE lanzó Teledeporte Play el 29 de mayo de 2026. La presentación oficial describe nuevos canales en directo, emisiones simultáneas y una agenda de próximos directos. La página actual de TDP Play publica eventos deportivos con equipos y hora prevista; entre ellos aparecen partidos de fútbol y otras competiciones.

**Vía de datos probada:** la documentación pública no oficial del API de RTVE describe rutas de cadena para consultar directos actuales y próximos (`directos/proximos`, `directos/en-vivo/proximos`). El feed `https://api.rtve.es/api/lives/agr-directos/7/directos.json` sí responde por HTTP y devuelve JSON estructurado; en la consulta del 4 de diciembre de 2026 contenía el directo de 24 Horas y dos emisiones informativas futuras, pero no eventos deportivos. En cambio, el catálogo `api/cadenas.json` devolvió HTTP 403 en las variantes `api.rtve.es`, `api2.rtve.es` y `www.rtve.es`, incluso con cabeceras de navegador y referencia. El endpoint antiguo `api2.rtve.es/api/lives/peticiones/28.json` devolvió una lista vacía. Por tanto, aún no podemos identificar la cadena TDP ni su feed de próximos partidos mediante una API pública abierta. Un pliego técnico de RTVE confirma que sus sistemas emplean APIs para conocer la emisión actual y la parrilla estimada, pero eso no implica que todas esas interfaces internas estén disponibles para terceros.

**Resolución de medios:** el código abierto de Streamlink incluye un adaptador para el reproductor oficial de RTVE y su servicio de medios. Esto demuestra que existe un camino técnico para resolver páginas oficiales de RTVE a sus formatos de reproducción, pero no sustituye la identificación del evento ni acredita que una página concreta corresponda al partido buscado.

**Estado:** candidato prioritario; no integrado todavía. Falta confirmar desde un cliente normal el identificador de Teledeporte/TDP Play y el esquema de respuesta del feed de próximos directos. No se debe adivinar el identificador ni extraerlo mediante scraping.

## FormulaTV Data

**Hallazgo confirmado:** FormulaTV ofrece un conjunto de datos específico de fútbol en televisión: anuncia LaLiga y otras 20 competiciones, con el canal que emite cada partido, hora y marcador para España, México y Colombia.

**Acceso:** API REST JSON con clave. La página ofrece una clave de prueba previa solicitud; los planes profesionales se presupuestan según los datos y el uso, sin precio público cerrado.

**Límite:** aporta programación/canal, no una dirección multimedia para Kodi. Podría sustituir o complementar la referencia de canales de TVEvents, pero no resuelve la reproducción.

**Estado:** fuente estructurada prioritaria para evaluar si se obtiene una clave de prueba; no integrada porque requiere acceso y no proporciona por sí sola el medio reproducible.

## 3Cat / Esport3

**Hallazgo confirmado:** la página deportiva de 3Cat publica próximas transmisiones de vídeo y audio separadas, con categorías de fútbol y otras competiciones.

**Resolución de medios:** el reproductor oficial de 3Cat utiliza servicios públicos de geolocalización y metadatos multimedia de CCMA para obtener la señal HLS. MatchFinder ya implementa el acceso a la señal lineal de Esport3.

**Límite detectado:** la señal lineal no identifica por sí misma el contenido que está emitiendo. En MatchFinder 0.10.9 solo se asocia a un partido cuando ambas agendas lo marcan en directo y sus horas de inicio coinciden dentro del margen establecido. La identificación de un identificador multimedia específico para cada transmisión digital de 3Cat sigue pendiente.

**Estado:** Esport3 lineal integrado con comprobación temporal estricta; transmisiones digitales específicas pendientes.

## Aragón Play / CARTV

**Hallazgo confirmado:** la plataforma oficial publica una agenda de directos con eventos deportivos concretos y páginas individuales de cada emisión.

**Límite detectado:** todavía no se ha verificado un endpoint público estable que permita obtener el identificador multimedia o manifiesto de cada evento desde su ficha. Las listas de canales de terceros no bastan para demostrar que una señal lineal corresponde al evento de la agenda.

**Estado:** candidato de investigación; no integrado.

## EITB / Kirolak 360

**Hallazgo confirmado:** EITB publica una sección de emisiones deportivas y una oferta de señales de Kirolak 360.

**Límite detectado:** no está verificada una relación automática y estable entre cada partido anunciado, el canal concreto y el medio reproducible. No se añadirá una señal genérica como fuente de un partido sin esa relación.

**Estado:** candidato de investigación; no integrado.

## Decisión técnica para MatchFinder

- No copiar los scrapers ni los resolutores de terceros de The Crew.
- Priorizar feeds JSON/XML publicados por las propias emisoras y sus APIs de reproducción.
- Mantener separados evento, programación, canal lineal y medio específico del evento.
- Una señal lineal solo puede figurar como fuente de un partido cuando la programación del proveedor la asocia expresamente y el estado temporal es coherente.
- No presentar como fuente una señal cuyo único dato comprobado sea que responde técnicamente.
- Mantener la protección SSRF como seguridad de red, sin confundirla con disponibilidad, reputación o situación jurídica del dominio.

## Fuentes

- RTVE, lanzamiento de Teledeporte Play (29-05-2026): https://www.rtve.es/play/noticias/20260529/nace-teledeporte-play-deportes-rtve-play-como-nunca-antes-habias-visto/17091518.shtml
- RTVE, portal TDP Play y programación: https://www.rtve.es/play/teledeporte/
- FormulaTV Data, dataset de fútbol en televisión y condiciones de acceso: https://www.formulatv.com/api/
- RTVE, documentación no oficial del API: https://github.com/UlisesGascon/RTVE-API
- RTVE, explicación técnica de APIs de programación y directos en pliego: https://licitaciones.rtve.es/licitacion/documento?idDoc=R0404065&numExpediente=S-05850-2023
- Streamlink, adaptador del reproductor RTVE: https://github.com/streamlink/streamlink/blob/master/src/streamlink/plugins/rtve.py
- Streamlink, adaptador del reproductor 3Cat: https://github.com/streamlink/streamlink/blob/master/src/streamlink/plugins/tv3cat.py
- 3Cat, emisiones deportivas: https://www.3cat.cat/esport3/
- Aragón Play, directos: https://www.aragonplay.es/directos
- EITB, Kirolak 360: https://www.kirolakeitb.eus/es/kirolak-360/en-directo/

No se incluyen enlaces a retransmisiones de terceros ni instrucciones para resolver páginas de proveedores no oficiales.
