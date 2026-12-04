# Investigación LaLiga en MatchFinder

## Objetivo

La entrada **INVESTIGACIÓN LaLiga** es un espacio documental independiente para registrar servicios públicos que anuncian u ofrecen retransmisiones de LaLiga EA Sports y comprobar qué ocurre al intentar acceder a ellos. No sustituye ni modifica TV, RADIO o FÚTBOL.

## Aislamiento

- Base de datos propia: `research.sqlite`, dentro del perfil privado de MatchFinder.
- No comparte tablas con `channels.sqlite`.
- No modifica los catálogos TV/Radio, las listas `tv.m3u` y `radio.m3u`, el escáner Telegram ni la reproducción actual de FÚTBOL.
- El calendario se consulta para la competición LaLiga (`esp.1`) y sirve para asociar observaciones a encuentros concretos.

## Funciones

1. **Casos documentados**: muestra expedientes iniciales basados en comunicados públicos de LaLiga y del Ministerio del Interior: DuckVision, DazcFutbolios, RBTV77, IPTVStack, RapidIPTV, KRATOS 2 y una operación internacional de IPTV de noviembre de 2026. Cada ficha separa hechos comunicados, qué revela sobre la cadena de distribución y límites de la evidencia.
2. **Partidos de LaLiga EA Sports**: consulta el calendario y permite seleccionar un encuentro para registrar una comprobación.
3. **Servicios identificados**: catálogo de nombre público, dominio, tipo de servicio, estado documental, autorización y referencia pública.
4. **Añadir hallazgo manual (opcional)**: alta auxiliar y actualización idempotente por dominio; no es requisito para utilizar los expedientes documentales.
5. **Observaciones y evidencias**: registra país, vía de acceso, necesidad de registro/pago, uso de VPN, resultado observado, duración, autorización, referencia pública y notas.
6. **Exportar expediente**: genera `research-export.json` con servicios y observaciones para análisis externo.

Los casos documentados no son servicios operativos ni enlaces de acceso. Se utilizan referencias públicas institucionales. Cuando una nota no publica el dominio o la identidad de los servicios, MatchFinder no inventa esos datos. Los casos históricos no acreditan disponibilidad actual ni reproducción de un partido completo.

## Informe de resultados

El análisis transversal está en [`RESEARCH_FINDINGS.md`](RESEARCH_FINDINGS.md) y también aparece en Kodi en «Análisis: dónde falla la protección». Distingue las capas de señal, plataforma, CDN/hosting, distribución, reventa y pagos. Incluye los límites de la evidencia y las comprobaciones que siguen pendientes.

## Estados de comprobación

- `announced`: el servicio anuncia el encuentro.
- `catalogued`: el encuentro aparece en un catálogo.
- `player_opened`: se abre un reproductor, sin acreditar reproducción.
- `partial`: se ha observado reproducción parcial.
- `full`: se ha comprobado el partido completo.
- `no_access`: no se consigue acceder.
- `not_tested`: no se ha probado.

No se debe elevar un resultado de estado por inferencia. Anunciar un encuentro no prueba que exista una emisión; abrir un reproductor no prueba que funcione; una reproducción parcial no prueba que se pueda ver el partido completo.

## Tratamiento de referencias y seguridad

El registro conserva el dominio público del servicio y, opcionalmente, una página pública de referencia. No descarga, prueba ni reproduce emisiones. Rechaza referencias que parezcan manifiestos o ficheros multimedia (`.m3u8`, `.mpd`, `.ts`, `.mp4`, etc.) y URLs con parámetros típicos de tokens o sesión. No se guardan endpoints de reproducción, credenciales ni enlaces de acceso.

La huella SHA-256 de cada observación identifica el contenido textual registrado (encuentro, país, referencia y notas); **no** acredita por sí sola la autenticidad de una captura ni sustituye la conservación de la evidencia original. Para una prueba pericial deben conservarse por separado capturas originales, fecha/hora, metadatos y cadena de custodia.

## Interpretación de resultados

El estado de autorización se registra separadamente del resultado técnico. Si no existe una resolución, comunicado o evidencia suficiente, debe permanecer en `unknown` o `alleged`; no se etiqueta como no autorizado por la mera apariencia del servicio.

La aplicación no automatiza búsquedas en servicios sospechosos, no sortea geobloqueos, DRM, autenticación ni controles territoriales y no facilita reproducción. Su cometido es estructurar observaciones documentales verificables.

## Persistencia y compatibilidad

La base de investigación se crea al entrar por primera vez en el menú nuevo. La instalación no requiere migrar ni borrar la base de canales existente. Desinstalar o actualizar MatchFinder no debe confundirse con borrar los datos del perfil Kodi.
