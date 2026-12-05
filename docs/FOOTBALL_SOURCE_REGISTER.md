# Registro de fuentes de fútbol de MatchFinder

Revisión: 5 de diciembre de 2026.

Este registro separa proveedores de agenda, índices de enlaces, páginas de reproductor, medios directos y herramientas de listas. Que un proyecto exista, esté cerrado o publique una URL no acredita los derechos de retransmisión.

## Estados de confianza

| Estado | Color | Significado | Reproducción |
|---|---|---|---|
| Autorizada | Verde | Hay evidencia verificable de que el proveedor puede distribuir ese contenido | Permitida, con comprobación técnica |
| No verificada | Ámbar | No se ha acreditado ni descartado la autorización o la identidad del contenido | Aviso y comprobación al seleccionar |
| No autorizada / ilícita acreditada | Rojo | Hay evidencia concreta y documentada aplicable a esa URL o distribución | Bloqueada en uso normal; solo registro de laboratorio |
| No disponible | Gris | URL retirada, servicio cerrado o respuesta inexistente | No reproducible |

**Regla:** no se marca en rojo un dominio, repositorio o proyecto entero por rumores, por estar cerrado o por ser un addon no oficial. El rojo exige evidencia concreta aplicable a la URL o distribución. Una URL desconocida queda en ámbar. La respuesta HTTP/HLS nunca cambia por sí sola el estado jurídico.

## Inventario

| Fuente/proyecto | Qué aporta realmente | Tipo | Estado inicial | Decisión |
|---|---|---|---|---|
| ESPN Scoreboard | Calendario, equipos, competición, hora y estado | Agenda | Verde para metadatos | Referencia de identidad; no aporta vídeo |
| TVEvents | Relación entre encuentro y canales anunciados | Programación/canal | Ámbar | Mantener; no tratar el canal como URL específica del partido |
| 3Cat / Esport3 | API oficial y directo de la emisora pública catalana | Medio oficial | Verde cuando el endpoint pertenece a 3Cat | Mantener y comprobar disponibilidad |
| iptv-org Sports | Catálogo comunitario de canales deportivos | Canal lineal | Ámbar | Exigir coincidencia de canal y asociación temporal; no inferir que emite el partido |
| DaddyLive M3U | Entradas M3U con etiquetas de eventos y URLs | Candidato de evento | Ámbar | Mantener como candidata; mostrar procedencia y URL; no afirmar que es directa ni específica sin validación |
| DLTV / DaddyLive Kodi (Arkane14) | Agenda, identificadores de canal y páginas watch/player | Agenda + página | Ámbar | Inspección: evento → ID de canal → watch.php/watchs2watch.php; no entrega demostrada de HLS directo |
| WatchFooty API | Partidos y streams[] con URL, calidad, idioma, isRedirect, ads y nsfw | API + enlaces de reproductor | Ámbar | Probar ingestión; tratar URL como página externa hasta identificar tipo real |
| Matchora API | Agenda y URL de embed/player | Agenda + página | Ámbar | Útil para cruzar eventos; no promete URL multimedia directa |
| The Crew XML deportivos | Catálogos XML externos; enlaces directos mezclados con páginas y macros de extracción | Índice mixto | Ámbar por entrada | Analizar estructura; excluir resolutores de fuentes protegidas |
| Kable-Killers / live-sport-plugin | Arquitectura modular de proveedores, scraping, estado de fuentes y tests | Referencia técnica | No es fuente de vídeo | Aprovechar catálogo/adaptadores/tests; excluir descifrado de tokens, evasión anti-bot y proxies residenciales |
| AIO Sports | Historial de proveedores y manejo de enlaces firmados | Referencia histórica | No es fuente de vídeo | Estudiar modelo de datos; no reproducir túneles domésticos ni evasión de límites IP/User-Agent |
| IPTV Two / Rebel IPTV | Agregador M3U/EPG y scrapers deportivos, especialmente ligas norteamericanas | Gestor/servicio | No integrar código: licencia propietaria | No copiar ni bifurcar; solo evaluar como caja negra si sus términos lo permiten |
| M3U Editor | Importación, fusión, edición M3U/XMLTV y publicación de listas | Gestor de listas | Neutral | Referencia de gestión; no descubre streams de partidos |
| Legal IPTV | Agregación de canales públicos | Catálogo de canales | Revisar por emisora | Útil para TV abierta; no es buscador por evento |
| XStreamPro | Reproductor Kodi y datos deportivos/scoreboard | Reproductor + agenda | No es fuente de URL de partido | No resuelve la carencia de fuentes |
| Cristal Azul | Addon histórico cerrado tras actuaciones policiales en España | Proyecto histórico | No clasificar automáticamente cada URL como roja | Estudiar diseño y procedencia; no reutilizar emisiones no autorizadas |
| TVAddons | Ecosistema de addons afectado por litigios y acuerdos | Proyecto histórico | No clasificar automáticamente cada URL como roja | Referencia de riesgos legales; no es fuente activa |
| UrlResolver, Bennu, DeathStreams, Sportie | Proyectos históricos cuyo mantenimiento cesó tras presión antipiratería | Código histórico | No son fuentes actuales | Analizar patrones y fallos; no reactivar resolutores de fuentes protegidas |
| KodiUKTV / OneNation | Repositorios/addons cerrados tras actuaciones legales | Proyecto histórico | No son fuentes actuales | Referencia documental; no integrar endpoints |
| Streamed.pk | Servicio de agregación citado por proyectos deportivos; vigencia no acreditada | Servicio histórico/no fiable | No disponible hasta prueba actual | No usar como fuente activa |
| IPTV-m3u_ddy y otras listas M3U | Listas de canales/eventos de procedencia variable | Índice de URLs | Ámbar | Importar solo con origen, fecha, título y URL; deduplicar y detectar URLs compartidas |

## WatchFooty: estructura comprobada

La documentación pública describe /api/v1/matches/football y respuestas con matchId, equipos, fecha, competición y streams[]. Cada stream puede incluir url, quality, language, isRedirect, nsfw y ads. El ejemplo documentado usa una URL de embed de spiderembed.top; por tanto, url no debe asumirse como HLS ni como medio directo. La documentación permite usar sus embeds sin alterarlos, pero no acredita por sí sola los derechos de cada retransmisión subyacente.

- API: https://api.watchfooty.st/api/v1/matches/football
- Documentación: https://watchfooty.st/en/docs/api/matches
- Condiciones: https://watchfooty.st/en/docs/api

## DaddyLive / DLTV

El parser del feed M3U conserva título, canal y URL. La auditoría del 4-12-2026 encontró muchas URLs repetidas bajo títulos distintos; esas URLs compartidas quedan excluidas de la asociación específica a un encuentro. Una URL única sigue siendo solo una asociación por metadatos, no prueba de que el vídeo sea ese partido.

La inspección del addon DLTV muestra la cadena evento → ID de canal → página watch.php/watchs2watch.php. No se ha demostrado que ese flujo entregue a MatchFinder una URL multimedia directa. No presentar una página de reproductor como si fuera HLS.

## Auditoría de DaddyLive M3U (instantánea del 4-12-2026)

- 483.755 bytes descargados.
- 714 entradas de fútbol.
- 292 URLs distintas.
- 216 URLs asociadas a más de un título de evento.
- Las URLs compartidas no se deben asignar a ningún partido concreto.
- Una URL única tampoco certifica el contenido que transporta.

## Modelo de datos requerido

Cada candidato debe guardar: provider_id, provider_label, event_id, event_title, url original, url_kind (direct_media/player_page/channel/unknown), legal_status (authorized/unknown/unauthorized), legal_evidence, availability, discovered_at, last_checked_at y source_scope (event/channel/shared).

No mezclar legal_status y availability: un enlace puede responder y ser rojo, o estar autorizado y temporalmente fuera de línea.

## Referencias

- WatchFooty API: https://watchfooty.st/en/docs/api/matches
- DLTV / Arkane14: https://github.com/Arkane14/arkane14.github.io
- Kable-Killers: https://github.com/kablekillers/Kable-Killers-Sports-Addon
- IPTV Two: https://github.com/xnxixi/iptv-two
- M3U Editor: https://github.com/m3ue/m3u-editor
- Legal IPTV: https://github.com/gambiarras/legal-iptv
- XStreamPro: https://github.com/Pesicp/XStreamPro
- Kodi third-party repositories guidance: https://kodi.wiki/view/3rd_party_add-on_repositories

## Estado de validación en MatchFinder 0.10.26 (5-12-2026)

La integración WatchFooty sigue sin estar validada en producción. La auditoría ejecutada desde GitHub Actions consultó las fechas actuales mediante `date=YYYY-MM-DD`, pero el runner no pudo resolver `api.watchfooty.st` (`socket.gaierror: [Errno -2] Name or service not known`). No hubo respuesta HTTP: no debe interpretarse como un 4xx/5xx ni como prueba definitiva de que el servicio esté caído para todos los usuarios. La documentación pública confirma el esquema de partidos y streams, pero no confirma que el host API siga operativo hoy.

La asociación de candidatos WatchFooty se ha endurecido: exige coincidencia de los dos equipos estructurados y un timestamp del encuentro dentro de una ventana de cuatro horas respecto al kickoff ESPN. Se admite que el proveedor invierta local/visitante; no se acepta una coincidencia basada solo en el título si existen campos estructurados. Sin timestamp o con equipos distintos, el candidato no se asigna al partido. Esto evita asociar un embed a otro encuentro entre los mismos clubes.

La validación automatizada del código pasa (94 pruebas, compilación Python y XML). Eso no acredita conectividad con WatchFooty ni reproducción de embeds. No se debe generar ni distribuir un ZIP como versión probada hasta superar la auditoría de API y comprobar una fuente autorizada reproducible en Kodi. La URL de WatchFooty se mantiene como página externa pendiente, no como HLS ni como medio directo.

La reputación de seguridad del dominio también requiere cautela: fuentes de terceros han publicado alertas de phishing/malware para `watchfooty.st`, y agregadores de avisos de copyright registran notificaciones contra el dominio. Son señales de riesgo del dominio y del servicio, no evidencia suficiente para declarar ilícita cada URL individual. Mantener `legal_status=unknown` hasta disponer de evidencia específica y bloquear cualquier solicitud de credenciales o datos de pago.


## MatchFinder 0.10.29 — separación de canal y partido y reproductores oficiales

Un HLS de un canal lineal (por ejemplo Esport3 o una entrada de IPTV-org) no se puede presentar como una señal específica de un encuentro solo porque TVEvents anuncie ese canal para el partido. MatchFinder lo muestra ahora con la etiqueta **CANAL LINEAL · NO ESPECÍFICO DEL PARTIDO**. Los canales lineales quedan excluidos del grupo de señales de partido y ya no se guardan como descubrimientos específicos del evento. Las entradas heredadas de Esport3 e IPTV-org también se excluyen del grupo de partido.

Las entradas de agenda incluyen accesos contextuales a los reproductores web oficiales reconocidos: 3Cat Esport3, 3Cat TV3 y RTVE Teledeporte. Son páginas oficiales de canal, no enlaces directos ni garantía de que el encuentro concreto esté en emisión. No se inventan accesos para DAZN o Movistar+.

La asociación de canales lineales se conserva mediante el ID exacto del evento ESPN para evitar que un canal asignado a un partido se replique sobre otro encuentro de los mismos equipos.

**Validación de código:** 105 pruebas, compilación Python y validación XML superadas en GitHub Actions para el commit `3d4cb90`. La API de CCMA devuelve `geo=TOTS` en el runner y variantes HLS `CATALUNYA`/`ESPANYA`; el resolver ahora selecciona una variante regional publicada por la propia API en ese caso, priorizando CATALUNYA y recurriendo a ESPANYA si no existe. La auditoría inicial de 3Cat se había detenido por no contemplar `TOTS`. WatchFooty sigue sin validación de conectividad: `api.watchfooty.st` no resuelve por DNS desde GitHub Actions. No se ha probado reproducción en Raspberry/Kodi.


La auditoría en vivo de Esport3 debe comprobar que la URL elegida devuelve realmente una playlist `#EXTM3U`; que la API de CCMA entregue una URL no es suficiente. La disponibilidad regional puede variar y debe confirmarse desde la ubicación del usuario.


El acceso contextual de Teledeporte apunta al reproductor lineal oficial `https://www.rtve.es/play/videos/directo/canales-lineales/tdp/`, verificado en la página de directos de RTVE. La programación que aparece en ese reproductor puede cambiar; por tanto sigue clasificado como canal lineal y no como URL individual del partido.


## Auditoría en vivo de fuentes candidatas (5-12-2026)

La lista que estaba configurada por defecto, `jamie-203/daddylivehd-m3u/daddylive-events.m3u8`, no es actual. Su último commit del fichero de eventos es del **21-09-2025**. La auditoría ejecutada desde GitHub Actions descargó el contenido actual del repositorio y comparó sus 714 filas con 113 encuentros actuales de ESPN: encontró 292 URL distintas, 638 filas marcadas como compartidas/ambiguas y **0 encuentros actuales con candidato asociado**. Los títulos del M3U corresponden a otra jornada/temporada. Por eso MatchFinder 0.10.30 deja de usarla como valor predeterminado y la omite incluso si quedó guardada en los ajustes de una instalación anterior. El campo de fuente externa sigue disponible para introducir otra lista que sí esté actualizada.

No se deben confundir las 76 filas con URL única con 76 emisiones válidas: ninguna coincidió con los 113 encuentros actuales y no se solicitó ninguna de esas URL. Esta auditoría solo comprobó metadatos; no hizo peticiones a los servidores de vídeo.

**Validación de código:** 111 pruebas, compilación Python y validación XML superadas en GitHub Actions. WatchFooty continúa sin resolver por DNS desde el runner; 3Cat devuelve un bloqueo geográfico HTTP 403 desde GitHub Actions. No se ha certificado reproducción en el Kodi/Raspberry del usuario.


## WatchFooty: recuperación por mirror web

Se comprobó `https://www.watchfooty.top/api/v1/matches/football` y devuelve HTTP 404; por tanto no se conserva como mirror API. El cliente prueba el subdominio API original y `www.watchfooty.st`; ambos siguen sin resolver por DNS desde GitHub Actions. La página web de `watchfooty.top` sí carga, pero muestra cero partidos en el índice consultado y no demuestra que su API esté disponible. Solo se consumen metadatos; los embeds no se resuelven ni transforman.


MatchFinder 0.10.32 reconoce también el rótulo `RTVE en directo` y abre la página oficial de directos de RTVE. Sigue siendo una página de programación/canal, no una URL HLS individual del partido.


MatchFinder 0.10.33 amplía el catálogo de páginas oficiales lineales a Telemadrid y ETB1/ETB2. Cuando TVEvents asocia uno de esos canales al encuentro, el menú contextual abre el reproductor oficial correspondiente. La entrada se etiqueta como canal, nunca como señal específica del partido.
