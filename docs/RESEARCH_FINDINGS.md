# Investigación LaLiga: dónde falla la protección

## Alcance y método

Este informe se limita a LaLiga EA Sports y a evidencia pública institucional, judicial y de medición técnica. Distingue la señal audiovisual, el servicio de cara al usuario, el alojamiento/CDN, la distribución IPTV/P2P, la reventa y los pagos. No atribuye el origen de la señal a una IP de CDN ni considera que una página que anuncia un partido pruebe que la emisión exista.

## Hallazgos contrastados

### 1. La señal puede salir del circuito autorizado

En el caso DuckVision, LaLiga afirmó que la plataforma ofrecía contenido de LaLiga sustraído de broadcasters como ESPN, Movistar, DAZN, Sky Sports, Ziggo y beIN. Esto apunta a una ruptura posterior a la entrega de la señal al broadcaster o a su entorno de distribución. El comunicado no identifica el punto técnico exacto de captura, por lo que no se puede atribuir el fallo a un abonado, decodificador, operador o empleado concreto.

Fuente: https://www.laliga.com/noticias/laliga-desactiva-antes-del-derbi-de-madrid-la-plataforma-de-pirateria-de-vivo-duckvision

### 2. Una plataforma de usuario puede combinar varias vías

DuckVision fue descrita como web, aplicación Android, IPTV y Ace Stream, con promoción en Telegram. La protección de una sola web o tienda de aplicaciones no cubre por sí sola todas las superficies por las que el usuario descubre el servicio o consume el contenido.

Fuente: https://www.laliga.com/noticias/laliga-desactiva-antes-del-derbi-de-madrid-la-plataforma-de-pirateria-de-vivo-duckvision

### 3. La marca visible no es necesariamente el origen audiovisual

LaLiga describió DazcFutbolios y RBTV77 como servicios web/app apoyados en Cloudflare. OONI explica que una IP de proxy inverso o CDN puede servir miles de dominios distintos. Por tanto, identificar una IP de Cloudflare, Amazon o Akamai no identifica por sí mismo el servidor de origen de la señal ni al responsable que la publica.

Fuentes:
- https://www.laliga.com/noticias/laliga-bloquea-las-emisiones-de-las-plataformas-ilegales-dazcfutbolios-y-rbtv77-en-espana
- https://ooni.org/post/2026-laliga-collateral

### 4. El bloqueo por IP puede ser impreciso y temporal

OONI analizó mediciones de España entre enero y junio de 2026 y estimó 7.441 IP únicas afectadas en 36 redes/proveedores. En ventanas de una hora, el bloqueo de 4–20 IP podía afectar a más de 400.000 dominios que compartían infraestructura. El estudio mide impacto de bloqueos y daños colaterales; no mide cuántas retransmisiones ilegales funcionaban.

Fuente: https://ooni.org/post/2026-laliga-collateral

### 5. La distribución puede ser una cadena comercial internacional

La sentencia sobre la red que incluía IPTVStack y RapidIPTV, según LaLiga, conecta retransmisiones ilegales, miles de canales, servidores en 13 países, más de dos millones de usuarios y mecanismos de cobro/blanqueo. La protección no falla solo en el reproductor: la cadena incluye captación, reventa, alojamiento, distribución y pagos.

Fuente: https://www.laliga.com/en-US/news/record-blow-against-audiovisual-piracy-criminal-convictions-damages-and-fines-of-more-than-43-million-euros-against-one-of-the-largest-illegal-iptv-networks

### 6. Retirar URLs no equivale a desmantelar toda la infraestructura

En KRATOS 2, LaLiga comunicó 27.332 URLs retiradas, 4.370 nuevos dominios identificados y 18.331 IP asociadas. La misma nota explica que las webs visibles para el usuario pueden estar separadas de los servidores de contenido y repartidas entre jurisdicciones. Esto explica por qué las retiradas de páginas son una intervención sobre una capa, no necesariamente sobre toda la cadena.

Fuente: https://www.laliga.com/noticias/laliga-participa-junto-a-europol-y-autoridades-internacionales-en-una-nueva-ofensiva-contra-la-pirateria-audiovisual

### 7. La financiación también es un punto de intervención

La Policía Nacional comunicó en noviembre de 2026 la interrupción de 57 servicios IPTV, la identificación de 321 webs y el rastreo de más de 26 millones de euros en criptomonedas. El enfoque financiero permite actuar sobre suscripciones, cobros y operadores, además del bloqueo técnico de webs o IP.

Fuente: https://www.interior.gob.es/opencms/va/detalle/articulo/La-Policia-Nacional-participa-en-una-operacion-internacional-que-desmantela-57-servicios-de-IPTV-ilegal-y-rastrea-mas-de-26-millones-de-euros-en-criptomonedas/

## Conclusión probatoria

Las fuentes públicas acreditan que existieron plataformas con audiencia relevante, que algunas distribuían contenido de LaLiga por varias vías y que operaban redes IPTV internacionales. No acreditan que hoy exista una web concreta que permita a un usuario normal en España ver un partido completo, gratis y de forma reproducible. Para afirmar eso haría falta una prueba de reproducción fechada, con partido, país, duración y condiciones de acceso. MatchFinder no inventará esa prueba ni confundirá anuncios con emisiones.

## Qué queda por comprobar

- Qué servicios identificados siguen existiendo bajo su marca pública y cuáles han sido retirados o sustituidos.
- Qué papel desempeña cada actor: origen de señal, capturador/republicador, plataforma, reseller, CDN/hosting, canal de promoción o proveedor de pagos.
- Qué evidencias públicas relacionan cada servicio con partidos concretos de LaLiga EA Sports.
- Si existe evidencia independiente de acceso completo desde distintos países. Los comunicados de operaciones y las cifras de usuarios no sustituyen esa prueba.
- Qué bloqueos afectan realmente a cada operador y qué diferencias existen entre acceso directo, ISP y servicios VPN, sin convertir el informe en instrucciones para eludir controles.

## Límites

Las fichas históricas no son servicios operativos ni enlaces de acceso. No se incluyen direcciones de reproducción, manifests, tokens, credenciales ni instrucciones para eludir DRM o geobloqueos. La ausencia de una URL de servicio en un comunicado se conserva como dato ausente; no se rellena con dominios encontrados sin corroboración.
