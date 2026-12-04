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


## Verificación de vigencia de los catálogos (4 de diciembre de 2026)

Se han vuelto a consultar los XML reales del repositorio remoto `posadka/xmls2`, no solo la descripción del addon. Resultados de la revisión:

| Catálogo | Entradas | Estructura observada | Última modificación del fichero |
|---|---:|---|---|
| `sports/channels/channels.xml` | 12 | 9 enlaces multimedia directos reconocibles; también hay referencias a otros XML | 14-05-2022 |
| `sports/channels/sports-streams.xml` | 47 | 46 rutas `plugin://` que delegan en SportsDevil | 14-05-2022 |
| `sports/fifa/fifa.xml` | 29 | 56 enlaces basados en macros `$doregex`; incluye búsqueda de eventos y adaptadores externos | 04-12-2026 04:48 UTC |
| `sports/fullsites/fullsites.xml` | 31 | 63 enlaces basados en macros `$doregex` | 03-12-2026 01:12 UTC |
| `sports/replays/replays.xml` | 22 | 32 enlaces basados en macros `$doregex` | 30-11-2026 03:50 UTC |

La fecha de modificación importa: los catálogos de canales y SportsDevil llevan más de cuatro años sin cambios. No deben tratarse como fuentes actuales sin una verificación individual. En cambio, FIFA, Full Sites y Replays siguen recibiendo modificaciones recientes.

### Qué aporta cada grupo a la búsqueda de fútbol

- **FIFA:** es el catálogo más relevante para partidos de fútbol. No contiene 29 URLs de vídeo: contiene 29 entradas de menú y 56 referencias de enlace, en su mayoría macros que llaman a listas auxiliares y páginas de proveedores externos. La dirección final se obtiene después de ejecutar esas reglas.
- **Full Sites:** agrega fuentes externas de eventos y páginas completas. Su contenido también es dinámico y requiere procesar las macros.
- **Channels:** es un directorio de canales, no una agenda de encuentros. La presencia de un canal no demuestra que esté emitiendo el partido.
- **Sports Streams:** no entrega directamente el vídeo desde el XML; delega la navegación en SportsDevil.
- **Replays:** cubre principalmente repeticiones y deportes de combate, no es la fuente principal para localizar partidos de fútbol en directo.

### Comparación con MatchFinder 0.10.15

La revisión del código de MatchFinder confirma que **0.10.15 todavía no consulta ninguno de esos cinco catálogos de The Crew**. Su búsqueda deportiva sigue apoyándose en TVEvents, el M3U Sports de iptv-org y el acceso específico a Esport3. Por tanto, la ampliación anterior no incorporó todavía la cobertura de proveedores que aparece en FIFA y Full Sites.

Además, la comprobación añadida en 0.10.15 limita la reproducción automática a una lista de dominios de emisoras. Esa condición técnica excluye por diseño muchos de los hosts que aparecen en los catálogos de terceros; no debe interpretarse como una conclusión sobre la legalidad de una dirección ni confundirse con una comprobación de permisos.

**Conclusión de la auditoría:** las fuentes relevantes ya están identificadas y su vigencia está diferenciada. Las listas FIFA y Full Sites son las que requieren el análisis más profundo; Channels y Sports Streams son catálogos antiguos y de otra naturaleza. No se debe afirmar que MatchFinder las utiliza hasta que exista un conector explícito y pruebas que lo demuestren.


## Addon relacionado: DaddyLive (revisión adicional)

El repositorio de distribución de The Crew también publica `plugin.video.daddylive` **5.2.10** como addon independiente. Su manifiesto lo describe como televisión y deportes en directo mediante una agenda DaddyLive y canales 24/7. No aparece como dependencia del addon principal `plugin.video.thecrew`; por tanto, no debe confundirse con las listas Bluehat integradas en The Crew.

Se ha contrastado el manifiesto actual con una copia pública del código de DaddyLive 5.1. Esa copia anterior muestra el flujo de trabajo siguiente:

1. consulta una agenda web y obtiene categorías y eventos;
2. extrae la hora, el nombre del evento y los identificadores de los canales asociados;
3. al elegir un canal, solicita la ruta de reproducción al servicio web y utiliza una capa de proxy para preparar la señal;
4. mantiene una lista separada de canales 24/7.

La implementación de referencia usa extracción HTML mediante expresiones regulares y un proxy externo. **No es una API pública de programación ni un feed XML limpio.** El código consultado corresponde a 5.1, no al ZIP actual 5.2.10; no atribuyo todos sus detalles internos a la versión actual sin inspeccionar ese paquete concreto.

Para MatchFinder, la parte conceptualmente útil es la relación explícita evento → hora → canal. La parte no trasladable sin cambiar el criterio acordado es la extracción HTML y la dependencia de un proxy externo. Tampoco basta con copiar una lista de canales 24/7: habría que demostrar qué partido está emitiendo cada canal en ese momento.

No se ha copiado ningún proxy, credencial, URL de reproducción ni código de resolución de DaddyLive.


## Fuentes estructuradas evaluadas para MatchFinder (4 de diciembre de 2026)

La búsqueda se ha acotado a feeds JSON o APIs documentadas, sin incorporar extracción HTML ni scrapers:

| Fuente | Datos que ofrece | Qué no ofrece | Decisión |
|---|---|---|---|
| TVEvents API | Partido, equipos, hora UTC, estado y canales anunciados | No entrega la URL de vídeo del canal | Mantener como fuente de asociación evento → canal |
| OpenFootball / football.json | Calendarios y resultados JSON; incluye Primera y Segunda españolas y se actualiza diariamente | No contiene canales ni direcciones de retransmisión | Fuente complementaria posible para completar calendarios; no resuelve emisiones |
| Live2Sport API v1 | Agenda, estado y resultados JSON; ventana pública de fechas limitada | El esquema publicado no contiene canales de TV ni URLs de vídeo | No integrar como fuente de emisiones; además, su licencia de uso gratuito se limita a usos personales/de investigación no comerciales |
| Matchora API | Agenda, canales agregados y reproductor embebido mediante iframe | No publica las URLs directas de vídeo; la reproducción queda dentro de su reproductor | No integrar: no cumple el requisito de abrir una dirección multimedia directa desde Kodi |

OpenFootball publica datos en dominio público y cubre las ligas españolas, pero es únicamente un calendario. Live2Sport documenta un API JSON y sus condiciones de uso; tampoco enlaza cada partido con una emisión. Matchora ofrece un reproductor integrado en su web, no una dirección multimedia directa que MatchFinder pueda validar y reproducir como tal.

### Cambio aplicado en MatchFinder 0.10.16

Se ha corregido una distinción importante del código anterior:

- La lista fija de dominios de emisoras ya no se usa como filtro de reproducción. El dominio de una URL no demuestra por sí solo ni autorización ni falta de autorización.
- Se aceptan candidatos HTTP(S) para su comprobación técnica. quality_checker.py mantiene la protección de red: resolución DNS, rechazo de direcciones privadas/locales y validación de redirecciones.
- Un canal lineal encontrado en el M3U deportivo solo se asocia a un partido cuando TVEvents lo marca como live y ESPN marca el encuentro como in, además de coincidir ambos equipos y la hora. Antes del inicio se conserva como programación, no se presenta falsamente como una emisión del partido.
- La agenda futura sigue separada de la disponibilidad del medio. Una URL ausente no convierte un anuncio futuro en una emisión reproducible ni justifica borrarlo antes de su hora.

El M3U de iptv-org sigue siendo un índice de canales deportivos, no una lista de partidos ni una garantía de derechos. MatchFinder comprueba que la dirección entrega HLS o un medio directo y que el canal coincide con el anunciado para el encuentro. La comprobación técnica no certifica los derechos de distribución.

### Pruebas y compilación

En main, la ejecución de GitHub Actions asociada al commit aff1b6e8a51031796c78cdab1893c650e19ce6ac terminó correctamente:

- MatchFinder checks: correcto.
- Build Kodi ZIP: correcto.
- Artefacto generado: matchfinder-kodi-zip, SHA-256 c66858f50046b895e11bcd30dff11da526341eea83a6cbabc4fc113a08712133.

La versión 0.10.16 no integra todavía los XML FIFA/Full Sites de The Crew ni DaddyLive: hacerlo exigiría procesar sus macros o extraer páginas, en contra del criterio de no usar scrapers. Tampoco se ha presentado una agenda como si fuera una dirección de vídeo.


## Correcciones de navegación y filtro Barcelona (0.10.18)

- El filtro de club compara la identidad normalizada del equipo completo; ya no acepta cualquier equipo que contenga la palabra Barcelona. Se conserva el alias Barça y se distingue FC Barcelona de Espanyol Barcelona y Barcelona B.
- La sección Partidos ya no muestra anuncios de la guía de TVEvents como si fueran elementos seleccionables. Los anuncios futuros se conservan internamente para su re comprobación al inicio, pero solo se listan partidos con una URL de vídeo validada.
- Se ha eliminado la ficha «Emisiones de fútbol en España» y su acción de navegación. Los elementos de partidos reproducibles apuntan directamente a la acción de reproducción.
- El listado de partidos no se almacena en la caché de directorios de Kodi para evitar que sobrevivan elementos de la versión anterior.
