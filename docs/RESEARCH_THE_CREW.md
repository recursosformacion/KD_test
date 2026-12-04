# Investigación: cómo localiza fuentes deportivas The Crew

Fecha de revisión: 4 de diciembre de 2026.

## Paquetes oficiales inspeccionados

Se descargaron y analizaron los ZIP públicos del repositorio de The Crew:

- `plugin.video.thecrew` **3.2.2**: el paquete contiene dos archivos Python y depende de `script.module.thecrew`. No contiene un módulo de agenda deportiva ni referencia al complemento `script.crew.sports`.
- `script.module.thecrew` **3.2.29**: contiene 243 archivos Python. Aquí está la navegación y la lógica que utiliza el complemento.

La diferencia es importante: el paquete principal es pequeño; gran parte del comportamiento está en el módulo compartido.

## Cómo obtiene las fuentes deportivas en la versión 3.2.2

En el módulo oficial 3.2.29 se ha comprobado lo siguiente:

1. **Menú deportivo.** `navigator.py` contiene la entrada de deportes denominada internamente `Bluehat`, activada por el ajuste `navi.sports`.
2. **Catálogo remoto.** `lists.py` define una tabla `ROOT_URLS` que apunta a ficheros XML remotos alojados en el repositorio `posadka/xmls2`, dentro de `sports/`. Hay 19 categorías, entre ellas canales deportivos, repeticiones y distintas disciplinas.
3. **Contenido de las listas.** El complemento descarga y presenta esos XML. Ahí se mantienen las entradas y direcciones que el usuario ve en cada categoría. No es una única API de partidos ni una M3U universal.
4. **Reproducción.** Al elegir una entrada, la capa de listas utiliza el reproductor de URL del módulo, con tratamiento para medios directos y HLS. La lista proporciona la fuente; el reproductor intenta abrirla.

Por tanto, en la versión actual inspeccionada, el mecanismo principal de deportes es **un menú que carga catálogos XML externos y cambiables**, no una agenda que descubra automáticamente todos los partidos y sus emisiones. El módulo compartido contiene muchos resolutores y scrapers para otros tipos de contenido, pero no se ha encontrado en el paquete oficial una agenda de fútbol que asocie automáticamente cada partido con una emisión.

## Qué contienen los catálogos remotos

Se ha comprobado la estructura de varios XML del repositorio remoto que usa `lists.py`. En la instantánea consultada:

- `sports/channels/channels.xml`: 12 entradas; 9 de sus enlaces apuntan directamente a formatos de medios reconocibles.
- `sports/fifa/fifa.xml`: 29 entradas y 57 elementos de enlace; contiene reglas `regex` para resolver páginas.
- `sports/fullsites/fullsites.xml`: 31 entradas y 64 elementos de enlace; también contiene reglas `regex`.
- `sports/channels/sports-streams.xml`: 47 entradas y 46 elementos de enlace.

Esto confirma que el catálogo mezcla dos tipos de fuente: direcciones multimedia directas y páginas intermedias que requieren reglas de extracción. En los XML con reglas `regex`, la obtención de la dirección final depende de analizar el contenido de páginas externas; es una forma de scraping. No todas las entradas son enlaces HLS directos ni todas representan un evento concreto.

Los recuentos describen una instantánea del repositorio remoto y pueden cambiar sin actualizar The Crew.

## Diferencia con el complemento deportivo antiguo

Existe otro complemento llamado `script.crew.sports`, versión **0.0.73**, en un repositorio distinto. Su manifiesto declara `xbmc.python 2.25.0`, por lo que corresponde a una generación Python 2 antigua. Ese módulo sí contiene lógica separada de agendas y adaptadores de fuentes.

No forma parte del ZIP actual `plugin.video.thecrew 3.2.2`, y el paquete oficial inspeccionado no lo referencia. Su arquitectura no debe atribuirse al The Crew actual.

## Punto de confianza y cadena de suministro

En el módulo oficial `script.module.thecrew 3.2.29` se han medido estas características:

- 39 referencias a ficheros bajo `raw.githubusercontent.com`; las 39 usan ramas mutables como `main` o `master`.
- La función `cdnImport` utiliza carga dinámica de módulos Python mediante `SourceFileLoader` y `exec_module`.
- Hay 15 referencias a `cdnImport` en el módulo.
- En el cuerpo de `cdnImport` inspeccionado no aparece una comprobación explícita de firma o hash antes de cargar el módulo. Esto no sustituye una auditoría de todos los posibles ayudantes, pero sí identifica un límite de confianza que merece revisión.

Esto significa que parte de la lógica y de los catálogos puede cambiar fuera de una actualización del ZIP del complemento. Es una dependencia de cadena de suministro: Kodi confía en repositorios remotos y en el código que obtiene de ellos. No demuestra que el contenido sea malicioso; identifica dónde se deposita la confianza.

Los catálogos XML externos también pueden cambiar sin una nueva versión de The Crew. Además, una fuente que aparece en una lista no queda acreditada como emisión del partido anunciado ni como autorizada.

## Qué explica esto y qué no

- Explica de dónde salen muchas de las direcciones que presenta el menú deportivo actual: de catálogos XML externos mantenidos fuera del ZIP principal.
- Explica por qué el catálogo puede cambiar sin instalar una nueva versión del addon.
- No demuestra que The Crew actual tenga una agenda fiable que empareje cada encuentro con una emisión.
- No permite concluir que una URL sea legal o ilegal por su dominio. Disponibilidad técnica, identidad del contenido y derechos son datos distintos.
- No se han copiado al proyecto MatchFinder las listas de terceros, sus direcciones ni sus resolutores.

## Decisión de diseño para MatchFinder

MatchFinder no debe reproducir el sistema de scraping/resolución de terceros. La línea acordada es:

- Priorizar APIs y feeds públicos de emisoras y organismos.
- Guardar por separado partido, programación, proveedor, canal y medio reproducible.
- Diferenciar emisión específica del evento de canal lineal.
- No mostrar un canal como fuente de un partido si solo se ha comprobado que el canal responde.
- Comprobar la asociación temporal y volver a verificar la disponibilidad al reproducir.
- Mantener la protección SSRF como seguridad de red independiente de cualquier valoración jurídica.

## Referencias

- ZIP oficial de The Crew 3.2.2: https://github.com/thecrewwh/zips/tree/master/matrix/_zip/plugin.video.thecrew
- ZIP oficial del módulo compartido 3.2.29: https://github.com/thecrewwh/zips/tree/master/matrix/_zip/script.module.thecrew
- Catálogos XML deportivos remotos: https://github.com/posadka/xmls2/tree/main/sports
- Complemento deportivo antiguo `script.crew.sports` (repositorio separado): https://github.com/repoil/club/tree/master/script.crew.sports

La inspección de ZIP se realizó sin copiar ni publicar direcciones de retransmisiones de terceros.
