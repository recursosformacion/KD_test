# MatchFinder para Kodi

Addon de Kodi con catálogo mundial de televisión, radio, fútbol y otras cadenas, verificación de emisiones y descubrimiento controlado en Telegram, con generación de lista M3U para IPTV Simple Client.

## Organización principal (4 grupos)

1. **TDT nacionales y autonómicos (`TDT`)**: canales terrestres y equivalentes en abierto organizados por país y región (en España incluye nacionales, autonómicas y locales desde TDTChannels; resto del mundo mediante IPTV-org).
2. **Radios (`RADIOS`)**: grupo independiente con `radio="true"` en M3U para que Kodi lo separe de TV, organizado por país y región (TDTChannels + Radio Browser mundial).
3. **Fútbol (`FUTBOL`)**: fuentes y canales clasificados con señales multilingües de fútbol (competiciones, equipos, idiomas) con corrección manual de categoría y ranking de calidad.
4. **Otras cadenas (`OTRAS`)**: noticias, cultura, música, documentales, infantil, religión, temáticos e internacionales navegables por país, idioma y temática.

## Resolución de enlaces Telegram y verificación

- Distingue canales públicos (`t.me/usuario`, `t.me/s/usuario`, `@usuario`), enlaces a mensajes (`t.me/usuario/123`, `t.me/c/...`), invitaciones privadas (`t.me/+HASH`, `t.me/joinchat/HASH` — registradas aparte sin entrar automáticamente) y otros enlaces no canal.
- Extrae URLs de texto, botones, `reply_markup`, entidades y `media.webpage.url`.
- Clasifica cada comprobación de emisión en 5 estados: `hls`, `direct_stream`, `web_platform`, `unavailable` e `invalid_html`.
- Compatible con Kodi 20/21 (Omega) en Windows y Raspberry Pi (incluye protección contra `_asyncio.pyd` en sub-intérpretes de Python 3.8).

## Estructura

- `addon.py`: navegación jerárquica paginada, búsqueda mundial, favoritos y administración.
- `service.py`: servicio de actualización automática al arrancar Kodi.
- `resources/lib/catalog_sources.py`: proveedores extensibles mundiales (IPTV-org, Radio Browser).
- `resources/lib/national_tv.py`: TDT nacional/autonómica y radios (TDTChannels).
- `resources/lib/classifier.py`: clasificación en 4 grupos y expansión multilingüe.
- `resources/lib/link_extractor.py`, `telegram_client.py`, `scanner.py`: resolución `t.me` y escaneo acotado.
- `resources/lib/quality_checker.py`, `m3u_writer.py`: verificación de emisiones y M3U.
- `resources/lib/storage/channel_repository.py`: persistencia SQLite con migración automática.
- `tests/`: pruebas unitarias (`python -m unittest discover -s tests -v`).

## Activación de emisiones de Fútbol (0.9.3)

- Una URL detectada que supera la comprobación como HLS o flujo directo se activa automáticamente y se exporta al grupo `FUTBOL` de la M3U.
- Las páginas web, plataformas no verificables y enlaces no disponibles permanecen pendientes y no se exportan como emisiones reproducibles.
- La activación automática solo promociona candidatos pendientes. Los estados elegidos manualmente (`disabled` y `rejected`) se conservan en los escaneos posteriores.
- La comprobación técnica no garantiza que el canal vaya a reproducirse correctamente en Kodi; esa verificación requiere probar la reproducción.

## Recuperación de emisiones anteriores (0.9.5)

Al iniciar un escaneo, MatchFinder promociona a activas las emisiones de Fútbol que ya estaban verificadas como HLS o flujo directo y seguían pendientes por versiones anteriores. No modifica emisiones desactivadas o descartadas ni direcciones web/no verificadas. Si existe al menos una emisión activa reproducible, la M3U incluye el grupo `FUTBOL` y lo ordena en primer lugar.

## Flujo de emisiones de Fútbol (0.9.6)

MatchFinder envía automáticamente a la lista M3U todas las direcciones de Fútbol que puedan ser emisiones, independientemente de su estado anterior o de si el verificador consiguió confirmarlas. Se excluyen únicamente destinos identificados como páginas web/plataformas o HTML no válido. La prueba real de reproducción se realiza en Simple IPTV Client; ya no hay que activar/desactivar emisiones dentro de MatchFinder.
