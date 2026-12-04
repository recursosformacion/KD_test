# Fuentes de partidos y emisiones en MatchFinder 0.10.12

Revisión: 4 de diciembre de 2026.

## Flujo de datos

MatchFinder separa tres datos que no deben confundirse:

1. **Partido y hora:** ESPN Scoreboard aporta los encuentros, equipos, competición, hora y estado.
2. **Canal anunciado para el partido:** TVEvents aporta el vínculo entre el encuentro y los canales anunciados para España.
3. **Dirección multimedia:** el catálogo deportivo M3U de iptv-org aporta candidatos de canal. MatchFinder solo comprueba los candidatos cuyo nombre normalizado coincide exactamente con un canal anunciado por TVEvents.

Una coincidencia de canal no prueba por sí sola que el partido esté emitiéndose. Por eso cada dirección se somete a `check_stream` y solo se muestra como reproducible si devuelve HLS o vídeo directo. El estado técnico se vuelve a comprobar al iniciar la reproducción.

## Catálogo añadido

- Fuente: `https://iptv-org.github.io/iptv/categories/sports.m3u`
- Inventario de listas: `https://github.com/iptv-org/iptv/blob/master/PLAYLISTS.md`
- El inventario publicado indica 525 canales en la categoría Sports; la lista M3U consultada contiene entradas directas y entradas que requieren cabeceras.
- Caché local: 15 minutos.
- Se omiten enlaces `plugin://`, entradas sin HTTP(S), y entradas que declaran User-Agent o Referer mediante opciones VLC o atributos M3U, porque el comprobador actual no puede reproducir fielmente esas cabeceras.
- La comparación de nombres es deliberadamente estricta: se eliminan calidad, etiquetas entre paréntesis y alias de marca como 3Cat; no se aceptan coincidencias parciales ambiguas.

El catálogo es comunitario. Que una entrada esté publicada o responda técnicamente no demuestra quién controla la señal ni qué permisos de distribución tiene. MatchFinder no deduce la autorización a partir del dominio.

## Fuentes guardadas

La vista de Fútbol también recupera candidatos activos ya guardados en la base de datos, con independencia de que su origen sea un canal descubierto, una entrada manual u otro proceso de importación. Solo se vuelven a comprobar los candidatos cuyo título y canal identifican a los dos equipos del encuentro. Se respeta el estado elegido por el usuario: las entradas desactivadas o rechazadas no se reactivan.

## Qué se ha aprendido de The Crew

En el módulo compartido de The Crew 3.2.29, las listas deportivas remiten a catálogos XML externos. Algunas secciones de fútbol no contienen direcciones multimedia: construyen listas de eventos llamando a proveedores externos mediante funciones como `client.schedule` y `client.external`. En el XML inspeccionado aparecen adaptadores diferenciados (por ejemplo, GSE y RSKY), no una sola API de partidos. Otras listas contienen canales con URL directas.

MatchFinder no copia el sistema de extracción dinámica de The Crew. La ampliación actual utiliza un índice M3U estático de canales, el vínculo de programación de TVEvents y comprobación técnica de cada candidato; no ejecuta expresiones regex de páginas de terceros ni código remoto.

## Retransmisiones futuras

- Se conserva una retransmisión anunciada hasta su hora de inicio aunque todavía no exista una dirección reproducible.
- En la consulta de inicio se buscan candidatos de canal y se comprueba su entrega multimedia.
- Si se confirma vídeo, el partido aparece como reproducible.
- Si no se confirma, la entrada programada deja de figurar en la lista activa una vez superada la hora anunciada.

## Límites actuales

- La lista M3U no cubre todos los canales anunciados por TVEvents.
- Muchos canales requieren cabeceras, autenticación, geolocalización o una página intermedia; esos casos no se presentan falsamente como reproducción directa.
- La coincidencia por canal puede identificar una señal lineal, pero no demuestra que el contenido que emite en ese momento sea el partido anunciado. Para evitar esa inferencia, MatchFinder exige la asociación de TVEvents y vuelve a comprobar el medio; una futura mejora deberá contrastar también la programación en curso del canal.
- No se garantiza que cada partido tenga una emisión disponible.

## Referencias

- ESPN Scoreboard: https://site.api.espn.com/apis/site/v2/sports/soccer/
- TVEvents: https://tvevents.org/
- iptv-org, inventario de listas: https://github.com/iptv-org/iptv/blob/master/PLAYLISTS.md
- iptv-org, documentación del formato: https://github.com/iptv-org/iptv/blob/master/docs/playlists.md
- Investigación del módulo The Crew: [RESEARCH_THE_CREW.md](RESEARCH_THE_CREW.md)
