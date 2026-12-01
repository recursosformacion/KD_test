# -*- coding: utf-8 -*-
"""Multilingual channel classification and query term expansion."""
import re
import unicodedata

CATEGORIES = ("TDT", "RADIOS", "FUTBOL", "OTRAS")

CATEGORY_LABELS = {
    "TDT": "TDT nacionales y autonómicos",
    "RADIOS": "Radios",
    "FUTBOL": "Fútbol",
    "OTRAS": "Otras cadenas",
}

TOPICS = (
    "Generalistas",
    "Noticias",
    "Cultura",
    "Música",
    "Documentales",
    "Infantil",
    "Religión",
    "Temáticos",
    "Internacionales",
    "Deportes",
    "Fútbol",
    "Otros",
)

FOOTBALL_SIGNALS = (
    "futbol", "football", "soccer", "futebol", "calcio", "fussball",
    "foot streaming", "foot en direct", "match en direct", "match du jour",
    "laliga", "la liga", "champions league", "ucl", "europa league",
    "conference league", "copa del rey", "premier league", "serie a",
    "bundesliga", "ligue 1", "libertadores", "copa america", "eurocopa",
    "uefa", "fifa", "mundial", "world cup", "eredivisie", "primeira liga",
    "barca", "barcelona", "blaugrana", "cule", "real madrid", "rmtv",
    "atletico", "sevilla fc", "betis", "valencia cf", "fcb",
    "manchester", "liverpool", "arsenal", "chelsea", "bayern", "juventus",
    "milan", "inter", "psg", "boca", "river plate", "flamengo",
    "partido en directo", "partidos en vivo", "gol tv", "goltv", "dazn",
    "movistar laliga", "espn futbol", "tyc sports", "sport tv",
)

TOPIC_KEYWORDS = (
    ("Noticias", ("noticias", "news", "informativo", "24h", "24 horas", "actualite", "info", "euronews", "cnn", "bbc news", "france 24", "al jazeera", "dw ", "negocios", "business")),
    ("Infantil", ("infantil", "kids", "children", "cartoon", "anime", "clan", "disney", "nick", "boing", "pocoyo", "bluey", "peque", "baby", "junior", "super3", "sx3")),
    ("Música", ("musica", "music", "musique", "musical", "rock", "pop", "jazz", "classic", "mtv", "vh1", "hits", "dance", "urban", "flamenco", "los40", "kiss fm", "europa fm")),
    ("Documentales", ("documental", "documentary", "nature", "science", "history", "historia", "national geographic", "discovery", "arte", "travel", "viajes")),
    ("Cultura", ("cultura", "culture", "teatro", "opera", "cine", "movies", "cinema", "film", "classic", "education", "educacion", "universidad")),
    ("Religión", ("religion", "religious", "iglesia", "catholic", "catolic", "trece", "ewtn", "maria vision", "gospel", "islam", "christian", "biblia")),
    ("Internacionales", ("internacional", "international", "world", "global", "bbc world", "tv5monde", "rai italia", "tve internacional", "rtve internacional", "antena 3 internacional")),
    ("Deportes", ("deporte", "sport", "sports", "esport", "teledeporte", "tdp", "tennis", "tenis", "basket", "nba", "f1", "formula 1", "moto", "boxing", "ufc", "golf", "cycling", "horse", "nautical")),
    ("Temáticos", ("series", "entertainment", "entretenimiento", "comedy", "comedia", "cooking", "cocina", "lifestyle", "fashion", "moda", "gaming", "auto", "motor", "weather", "tiempo", "shop")),
)

TERRESTRIAL_GROUPS = {
    "tdt", "generalistas", "general", "national", "regional", "local",
    "public", "terrestrial", "autonomicas", "autonómicas",
}

TERM_EQUIVALENTS = {
    "futbol": ("football", "soccer", "futebol", "calcio", "foot"),
    "football": ("futbol", "soccer", "futebol", "calcio"),
    "soccer": ("futbol", "football", "futebol"),
    "noticias": ("news", "info", "actualite"),
    "news": ("noticias", "info", "informativos"),
    "infantil": ("kids", "children", "animation"),
    "kids": ("infantil", "children"),
    "musica": ("music", "musique"),
    "music": ("musica", "musique"),
    "documentales": ("documentary", "science", "history"),
    "documentary": ("documentales", "doc"),
    "cultura": ("culture", "cinema", "movies"),
    "religion": ("religious",),
    "deportes": ("sports", "sport"),
    "barca": ("barcelona", "fcb", "blaugrana"),
    "champions": ("champions league", "ucl"),
    "laliga": ("la liga", "primera division"),
}


def _fold(text):
    normalized = unicodedata.normalize("NFKD", str(text or ""))
    stripped = "".join(ch for ch in normalized if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", stripped).strip().casefold()


def normalize_category(category):
    value = _fold(category)
    if value in ("tdt", "tdt nacionales y autonomicos", "terrestrial"):
        return "TDT"
    if value in ("radios", "radio"):
        return "RADIOS"
    if value in ("futbol", "football", "soccer"):
        return "FUTBOL"
    if value in ("otras", "otras cadenas", "other", "others"):
        return "OTRAS"
    raise ValueError("Categoría desconocida: {}".format(category))


def detect_topic(text):
    folded = _fold(text)
    if not folded:
        return "Otros"
    for signal in FOOTBALL_SIGNALS:
        if signal in folded:
            return "Fútbol"
    for topic, keywords in TOPIC_KEYWORDS:
        for kw in keywords:
            if kw in folded:
                return topic
    return "Otros"


def classify_channel(
    title="",
    text="",
    source_group="",
    is_radio=False,
    source_type="telegram",
    is_terrestrial=False,
):
    """Classify a channel into one of the 4 main categories plus a topic.

    Never blindly assigns FUTBOL to Telegram channels: football classification
    requires explicit football signals in the title, group, or message text.
    """
    if is_radio:
        topic = detect_topic("{} {}".format(title, source_group))
        if topic == "Otros" and _fold(source_group) in ("populares", "general", "generalistas"):
            topic = "Generalistas"
        return "RADIOS", topic

    combined = "{} {} {}".format(title, source_group, text)
    folded = _fold(combined)
    group_folded = _fold(source_group)

    has_football = any(signal in folded for signal in FOOTBALL_SIGNALS)
    if has_football and not is_terrestrial:
        return "FUTBOL", "Fútbol"

    if is_terrestrial or group_folded in TERRESTRIAL_GROUPS:
        topic = "Generalistas" if group_folded in ("generalistas", "general", "tdt") else detect_topic(combined)
        if topic == "Otros":
            topic = "Generalistas"
        return "TDT", topic

    topic = detect_topic(combined)
    if topic == "Fútbol":
        return "FUTBOL", "Fútbol"
    return "OTRAS", topic


def expand_search_terms(query, max_terms=6):
    """Expand a user query with multilingual equivalents while staying bounded."""
    raw = str(query or "").strip()
    if not raw:
        return []
    result = [raw]
    seen = {_fold(raw)}
    folded = _fold(raw)
    for key, equivalents in TERM_EQUIVALENTS.items():
        if key in folded:
            for eq in equivalents:
                candidate = folded.replace(key, eq) if folded != key else eq
                if candidate not in seen:
                    seen.add(candidate)
                    result.append(candidate)
                if len(result) >= max_terms:
                    return result
    return result
