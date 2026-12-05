# Fuentes relevantes que MatchFinder no debe integrar

Revisión: 5 de diciembre de 2026.

Este documento complementa \`FOOTBALL_SOURCE_REGISTER.md\`. No es una lista de sitios para visitar ni de direcciones de retransmisión: clasifica familias de fuentes que aparecen en la investigación y explica por qué algunas no deben convertirse en proveedores de reproducción de MatchFinder.

## Criterios

Una fuente solo puede incorporarse como proveedor si podemos explicar:

1. Qué dato entrega realmente: fixture, anuncio, canal lineal, página de reproductor o medio.
2. Quién publica el dato y qué condiciones permiten reutilizarlo.
3. Si la integración requiere ejecutar código remoto, eludir controles técnicos, reutilizar credenciales o transformar enlaces protegidos.
4. Si podemos comprobar la identidad del acontecimiento sin asumir que una etiqueta o una URL prueban el contenido.
5. Si el proyecto puede mantener la integración sin depender de endpoints opacos o abandonados.

La disponibilidad técnica y los derechos de distribución son cuestiones distintas. Un endpoint accesible no acredita una licencia.

## Fuentes importantes excluidas como proveedores de reproducción

| Familia / referencia investigada | Por qué es relevante | Qué impide integrarla | Decisión |
|---|---|---|---|
| Catálogos deportivos XML de The Crew | Amplían mucho el inventario de deportes y reúnen canales, eventos y páginas externas | Mezclan enlaces directos con macros de extracción y páginas intermedias; parte de la lógica se carga dinámicamente desde repositorios mutables. No tenemos una cadena de procedencia y autorización fiable para convertir esos resultados en fuentes de reproducción | Mantener como investigación arquitectónica. No ejecutar macros, módulos remotos ni resolutores para obtener destinos de reproducción |
| SportsDevil y rutas \`plugin://\` delegadas | Aparecen como destino de algunas entradas antiguas de catálogos deportivos | No son medios HTTP independientes; delegan en otro addon y su comportamiento depende de código externo. La instantánea revisada de \`sports-streams.xml\` era de 2022 | No integrar ni presentar esas rutas como URLs de emisión |
| Kable-Killers / live-sport-plugin | Referencia útil para estudiar registro de proveedores, adaptadores, diagnóstico y pruebas | La investigación identifica mecanismos de extracción y tratamiento de tokens/controles de acceso que no debemos reproducir para localizar o resolver retransmisiones protegidas | Aprovechar únicamente patrones arquitectónicos genéricos; excluir resolutores, evasión de anti-bot y mecanismos de acceso |
| AIO Sports | Referencia histórica de adaptadores y gestión de proveedores | La documentación revisada describe enlaces firmados y túneles/proxies ligados a límites de IP o cabeceras. No debemos reconstruir ni sortear esos controles | No integrar sus resolutores ni su infraestructura |
| DaddyLive / DLTV y listas de eventos M3U de procedencia variable | Sus etiquetas pueden describir partidos y permiten estudiar el problema de identidad y duplicados | Una etiqueta M3U no demuestra qué vídeo contiene la dirección. La auditoría guardada en el registro encontró una lista antigua sin asociaciones con los encuentros actuales; muchas filas compartían URL entre títulos distintos | No convertir estas listas en un catálogo de reproducción ni inferir el partido por el título. Conservar únicamente resultados de auditoría agregados |
| WatchFooty y Matchora: campos \`streams\`, embeds o player pages | Pueden aportar equipos, hora, competición y una relación declarada entre partido y página externa | La URL de un embed no es una URL multimedia directa ni prueba de derechos. WatchFooty tampoco superó la comprobación de DNS desde GitHub Actions en la auditoría registrada | Solo considerar metadatos estructurados cuando el servicio esté disponible y sus condiciones permitan el uso. No resolver, transformar ni reproducir embeds |
| Agregadores deportivos y páginas de reproductor de terceros | Pueden anunciar eventos que no aparecen en las guías convencionales | No hay garantía independiente de identidad del contenido, titularidad de derechos, estabilidad ni procedencia. Un cambio de página puede alterar el destino sin revisión del addon | No crear adaptadores de extracción ni convertir sus páginas en enlaces reproducibles |
| Grupos privados, invitaciones y canales cerrados de mensajería | Pueden contener avisos de eventos y conversaciones sobre retransmisiones | El acceso puede depender de invitaciones, cuentas o pertenencia privada; automatizar la lectura o recopilar enlaces de esos espacios plantea problemas de privacidad, autorización y trazabilidad | No acceder ni rastrear grupos privados. No usar invitaciones como fuentes de emisión |
| Redes P2P y sistemas de distribución entre pares | Pueden aparecer en ecosistemas de retransmisión deportiva | La integración puede convertirse en un mecanismo de localización y acceso a emisiones no autorizadas, además de requerir gestión de peers y controles específicos | Fuera del alcance de MatchFinder |
| Reproductores con DRM, cookies, tokens firmados o controles geográficos | Son habituales en plataformas con derechos y sesiones de usuario | Extraer tokens, reutilizar sesiones o eludir DRM, geobloqueos o controles de acceso no es una integración admisible | No extraer ni sortear protecciones. Remitir al reproductor oficial del operador |

## Fuentes que sí pueden conservarse, con alcance limitado

| Fuente | Uso admisible | Límite |
|---|---|---|
| ESPN Scoreboard | Identidad del partido, competición, equipos, hora y estado | No aporta una emisión |
| TVEvents | Metadatos de canales anunciados para un partido | No prueba que el canal esté emitiendo ese partido ni aporta por sí solo un medio |
| Guías públicas de emisoras y operadores | Programación, nombre del canal y página oficial del servicio | La página lineal no equivale a una señal individual del encuentro |
| APIs públicas de emisoras, como CCMA/3Cat | Metadatos oficiales y, cuando proceda, el reproductor oficial publicado por la propia emisora | La disponibilidad regional y la reproducción deben probarse desde el dispositivo y territorio reales |
| Catálogos públicos de canales, como iptv-org | Inventario y metadatos de canales | No usar la coincidencia del nombre del canal como prueba de que emite el partido |

## Consecuencia para la arquitectura

Los adaptadores deben declarar explícitamente el alcance de sus datos:

- \`fixture_metadata\`: identidad y horario del encuentro.
- \`broadcast_metadata\`: canal anunciado y proveedor de la programación.
- \`official_player_page\`: página oficial del operador, no un medio directo.
- \`linear_channel_metadata\`: canal lineal cuya programación puede no coincidir con el partido.
- \`excluded_source\`: referencia documentada que no se consulta ni se convierte en destino reproducible.

No debe existir una conversión automática de \`player_page\` a \`direct_media\`. Tampoco se debe inferir autorización a partir de que una URL responda, tenga formato HLS o aparezca en un repositorio público.

## Resultado de la investigación

Las fuentes excluidas son importantes para entender por qué otros addons parecen disponer de más resultados: agregan catálogos externos, páginas de terceros y resolutores dinámicos. Esa amplitud no equivale a una agenda fiable ni a una fuente verificable del contenido. MatchFinder debe priorizar la calidad y trazabilidad de los metadatos y los reproductores oficiales, no replicar esas cadenas de extracción.
