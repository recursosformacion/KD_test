# Investigación: cómo descubre fuentes deportivas The Crew

Fecha de revisión: 4 de diciembre de 2026.

## Alcance y cautela sobre las fuentes

La inspección se ha hecho sobre el manifiesto público de The Crew 3.2.2 y espejos públicos de código y listas del ecosistema The Crew. El manifiesto declara la dependencia de `script.module.thecrew` y explica que el complemento busca contenido en sitios web de terceros, sin alojarlo. Los espejos no son el repositorio oficial completo; sirven para identificar la arquitectura y no garantizan que cada compilación distribuida sea idéntica.

## Arquitectura observada

The Crew no obtiene todas las emisiones de una única API ni de una lista M3U universal. La implementación observada separa varias capas:

1. **Menú y catálogos remotos.** El menú deportivo carga listas externas organizadas por deporte/competición. Los ficheros remotos describen categorías, fuentes y enlaces de navegación; pueden actualizarse sin publicar una nueva versión del complemento.
2. **Agendas de varios proveedores.** Un módulo de agenda contiene adaptadores distintos para consultar páginas y feeds de varios sitios deportivos. Devuelven pares de evento y fuente, normalizando etiquetas y horarios.
3. **Coincidencia del encuentro.** La capa de búsqueda compara el texto del evento solicitado (equipos/competición) con los eventos encontrados en las distintas fuentes. Puede consultar varias fuentes en paralelo y deduplicar resultados.
4. **Resolución por dominio/proveedor.** La URL de la fuente suele ser una página intermediaria, no el manifiesto de vídeo. Un conjunto de resolutores específicos interpreta cada proveedor y trata de obtener un medio reproducible.
5. **Fallback.** Si falla una fuente, la implementación puede buscar el mismo evento en otras fuentes de la categoría deportiva y ofrecer alternativas. También hay búsqueda manual por nombre/equipos.

En los espejos examinados, los módulos de agenda y resolución aparecen como código Python alojado en ficheros con extensión `.xml`; la extensión no describe su contenido real. En el espejo consultado, el módulo de agenda contiene 87 métodos y el de resolución 143; esas cifras incluyen utilidades internas y no equivalen al número de fuentes, pero muestran la cantidad de adaptadores específicos por proveedor y funciones auxiliares. La capa de reproducción incluye lógica separada para HLS y gestión de sesiones/cabeceras. No se reproducen aquí nombres de proveedores de retransmisiones de terceros ni detalles de resolución.

## Punto de confianza y cadena de suministro

En el espejo de código examinado aparece un límite de seguridad especialmente relevante para la investigación:

- El módulo deportivo declara una URL remota para el módulo de agenda y utiliza listas deportivas alojadas en ramas mutables de repositorios externos.
- La función `cdnImport` del espejo de `script.module.thecrew` comprueba primero archivos locales y caché; si no existen, descarga el contenido remoto, lo guarda como archivo Python y lo carga con `load_source`.
- En la implementación examinada no se aprecia una verificación de firma ni de hash del contenido remoto antes de cargarlo. La referencia a una rama `main` tampoco fija una revisión inmutable.

Esto constituye una dependencia de cadena de suministro: el código que ejecuta Kodi puede depender de contenido remoto que cambia fuera de una actualización normal del complemento. No demuestra que el contenido sea malicioso ni permite afirmar que todos los paquetes oficiales actuales se comporten igual; el código inspeccionado procede de un espejo público, no del repositorio oficial completo.

La capa de resolución también concentra numerosas peticiones a dominios externos y lógica de sesión/proxy. Es una superficie de confianza amplia. Sin una auditoría de cada adaptador y de sus validaciones no se debe afirmar que exista una vulnerabilidad concreta, pero sí que la seguridad depende de múltiples proveedores y código externo.

## Qué explica esto y qué no

- Explica por qué The Crew puede encontrar más resultados que una API deportiva única: combina catálogos mantenidos externamente, múltiples agendas, adaptadores y búsqueda alternativa.
- Explica también su fragilidad: depende de sitios de terceros, cambios de dominio, estructuras HTML/API variables, disponibilidad temporal y resolutores específicos.
- Encontrar una página o extraer un manifiesto no demuestra por sí solo qué partido se está emitiendo, que la señal siga activa, ni qué derechos tiene el proveedor.
- La existencia de una URL no permite clasificarla jurídicamente. Disponibilidad técnica, identidad del contenido y situación de derechos son campos distintos.

## Decisión de diseño para MatchFinder

MatchFinder no debe copiar este modelo de scraping ni replicar resolutores de terceros. La línea de trabajo acordada es:

- Priorizar APIs y feeds públicos de organismos y emisoras.
- Guardar por separado el partido, el proveedor, la programación anunciada y la dirección multimedia.
- Diferenciar emisión específica del evento de canal lineal; una comprobación HLS de un canal no prueba que esté emitiendo el partido.
- Asociar una fuente a un partido solo con identificadores o metadatos de evento suficientes y horarios coherentes.
- Comprobar la disponibilidad técnica al mostrar y volver a comprobar al reproducir.
- Mantener la protección SSRF como control de seguridad independiente, sin listas negras de dominios basadas en reputación o juicios de legalidad.

## Referencias consultadas

- Manifiesto público de The Crew 3.2.2: https://github.com/thecrewwh/zips/blob/master/matrix/_zip/plugin.video.thecrew/addon.xml
- Espejo público de listas/módulos deportivos del ecosistema: https://github.com/posadka/xmls2
- Espejo de código de módulos de The Crew (no oficial): https://github.com/rifters/mykodi
- Implementación de `cdnImport` en ese espejo: https://github.com/rifters/mykodi/blob/470a8c3b004d9304f57c5c5ad158e39ae655e86b/Kodi/addons/script.module.thecrew/lib/resources/lib/modules/control.py
- Manifiesto del módulo deportivo auxiliar encontrado en otro espejo: https://github.com/repoil/club/tree/main/script.crew.sports

No se incluyen aquí direcciones de retransmisiones ni instrucciones para resolver proveedores de terceros. El objetivo es documentar el modelo de descubrimiento y sus límites, no reproducir sus mecanismos de acceso.
