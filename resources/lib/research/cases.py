# -*- coding: utf-8 -*-
"""Curated public case files for the independent LaLiga research area.

These are documentary records, not links to pirate services or playable sources.
"""
CASES = (
    {
        "name": "DuckVision",
        "date": "2025-02-09",
        "status": "Desactivada según LaLiga (referencia histórica)",
        "summary": (
            "LaLiga afirmó que la plataforma ofrecía acceso no autorizado a deporte en directo, "
            "incluida la competición española. Describió una web que promovía una app Android, "
            "distribución mediante IPTV y Ace Stream y promoción en canales de Telegram. "
            "LaLiga comunicó más de 200.000 usuarios activos en España durante enero de 2025."
        ),
        "failure": (
            "La señal sustraída de broadcasters autorizados llegaba a una plataforma de cara al "
            "usuario que combinaba web/app, IPTV y P2P. La separación entre interfaz pública, "
            "aplicación y transporte dificultaba reducir el caso a una única página web."
        ),
        "evidence": "Afirmaciones y cifras atribuidas a LaLiga; no constituyen una prueba independiente de reproducción actual.",
        "reference": "https://www.laliga.com/noticias/laliga-desactiva-antes-del-derbi-de-madrid-la-plataforma-de-pirateria-de-vivo-duckvision",
    },
    {
        "name": "DazcFutbolios",
        "date": "2025-02-17",
        "status": "Bloqueada en España según LaLiga (referencia histórica)",
        "summary": (
            "LaLiga comunicó el bloqueo de emisiones de esta plataforma, disponible mediante web "
            "y aplicación, y atribuyó a DazcFutbolios y RBTV77 conjuntamente más de 400.000 "
            "usuarios únicos mensuales en España."
        ),
        "failure": (
            "LaLiga señaló el uso de infraestructura Cloudflare como capa de protección/distribución. "
            "El caso permite estudiar la diferencia entre el dominio visible, el proxy/CDN y las "
            "direcciones IP de infraestructura."
        ),
        "evidence": "La cifra de audiencia y la atribución técnica proceden del comunicado de LaLiga; no hay comprobación de emisión actual.",
        "reference": "https://www.laliga.com/noticias/laliga-bloquea-las-emisiones-de-las-plataformas-ilegales-dazcfutbolios-y-rbtv77-en-espana",
    },
    {
        "name": "RBTV77",
        "date": "2025-02-17",
        "status": "Bloqueada en España según LaLiga (referencia histórica)",
        "summary": (
            "LaLiga incluyó RBTV77 en la actuación comunicada el 17 de febrero de 2025. "
            "La nota describe una operación web y app y contabiliza su audiencia junto con DazcFutbolios."
        ),
        "failure": (
            "El caso apunta a distribución mediante servicios web/app y a infraestructura compartida "
            "o intermediada. La nota pública no individualiza el origen de señal ni los servidores "
            "de vídeo de cada plataforma."
        ),
        "evidence": "LaLiga no desglosa las cifras ni la infraestructura individual de RBTV77.",
        "reference": "https://www.laliga.com/noticias/laliga-bloquea-las-emisiones-de-las-plataformas-ilegales-dazcfutbolios-y-rbtv77-en-espana",
    },
    {
        "name": "IPTVStack",
        "date": "2026-04-20",
        "status": "Red condenada; cierre permanente de dominios según LaLiga",
        "summary": (
            "LaLiga comunicó una sentencia de la Sala de lo Penal de la Audiencia Nacional contra "
            "una red IPTV internacional que incluía IPTVStack y distribuía retransmisiones de fútbol, "
            "entre ellas contenido de LaLiga."
        ),
        "failure": (
            "La investigación y la sentencia descritas conectan comercialización, infraestructura "
            "multipaís, distribución de miles de canales y blanqueo de ingresos. Es un caso de "
            "cadena empresarial y técnica, no solo de una web que incrusta un reproductor."
        ),
        "evidence": "Comunicado de LaLiga sobre la sentencia y la acusación conjunta; el comunicado no permite probar una emisión actual.",
        "reference": "https://www.laliga.com/en-US/news/record-blow-against-audiovisual-piracy-criminal-convictions-damages-and-fines-of-more-than-43-million-euros-against-one-of-the-largest-illegal-iptv-networks",
    },
    {
        "name": "RapidIPTV",
        "date": "2026-04-20",
        "status": "Red condenada; cierre permanente de dominios según LaLiga",
        "summary": (
            "LaLiga identificó rapidiptv.com y rapidiptv.net como canales de una red IPTV que "
            "distribuía ilegalmente fútbol, películas y series a más de dos millones de usuarios."
        ),
        "failure": (
            "La comunicación judicial descrita por LaLiga expone la persistencia de marcas y "
            "dominios de comercialización pese a una infraestructura distribuida en varios países."
        ),
        "evidence": "Identificación de dominios y cierre permanente comunicados por LaLiga; no se reproducen aquí las direcciones de acceso.",
        "reference": "https://www.laliga.com/en-US/news/record-blow-against-audiovisual-piracy-criminal-convictions-damages-and-fines-of-more-than-43-million-euros-against-one-of-the-largest-illegal-iptv-networks",
    },
    {
        "name": "KRATOS 2 — nueve redes",
        "date": "2026-06-03",
        "status": "Nueve grupos desmantelados según LaLiga y Europol",
        "summary": (
            "La operación internacional, desarrollada entre septiembre de 2025 y abril de 2026, "
            "comunicó 29 detenciones, nueve grupos desmantelados, 27.332 URLs retiradas, "
            "4.370 nuevos dominios identificados y 18.331 direcciones IP asociadas."
        ),
        "failure": (
            "LaLiga describe una arquitectura en la que los sitios orientados al usuario se separan "
            "de los servidores que alojan el contenido y se distribuyen por distintas jurisdicciones. "
            "La operación investigó responsables, comercialización e infraestructura técnica."
        ),
        "evidence": "Datos agregados de la operación publicados por LaLiga; no se publicaron en esta nota los nombres de las nueve redes.",
        "reference": "https://www.laliga.com/noticias/laliga-participa-junto-a-europol-y-autoridades-internacionales-en-una-nueva-ofensiva-contra-la-pirateria-audiovisual",
    },
    {
        "name": "Operación internacional IPTV — Policía Nacional / Europol",
        "date": "2026-11-25",
        "status": "57 servicios interrumpidos; 321 webs identificadas",
        "summary": (
            "El Ministerio del Interior informó de una operación coordinada por Europol con "
            "participación de la Policía Nacional: 57 servicios IPTV interrumpidos, 321 sitios web "
            "identificados y más de 26 millones de euros rastreados en transacciones de criptomonedas."
        ),
        "failure": (
            "La investigación se centró también en los pagos y la infraestructura financiera que "
            "sostiene las suscripciones, mostrando que la continuidad del servicio depende de "
            "proveedores, revendedores y mecanismos de cobro, no solo del servidor de vídeo."
        ),
        "evidence": "Comunicado del Ministerio del Interior; no identifica los 57 servicios ni acredita que todos distribuyeran LaLiga.",
        "reference": "https://www.interior.gob.es/opencms/va/detalle/articulo/La-Policia-Nacional-participa-en-una-operacion-internacional-que-desmantela-57-servicios-de-IPTV-ilegal-y-rastrea-mas-de-26-millones-de-euros-en-criptomonedas/",
    },
)
