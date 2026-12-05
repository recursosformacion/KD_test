# -*- coding: utf-8 -*-
"""Dialog flow for creating custom keyword sets."""


def create_custom_keyword_set(repo, prompt, notify):
    name = (prompt("Nombre del conjunto personalizado") or "").strip()
    if not name:
        return None

    words = []
    while True:
        question = "Palabra clave #{} para '{}' (vacío para terminar)".format(len(words) + 1, name)
        word = (prompt(question) or "").strip()
        if not word:
            break
        words.append(word)

    if not words:
        notify("No se introdujo ninguna palabra clave.", "warning")
        return None

    try:
        saved = repo.save_keyword_set(name, words, enabled=True)
        notify("Conjunto '{}' guardado ({} palabras).".format(saved["name"], len(saved["keywords"])))
        return saved
    except Exception as exc:
        notify("No se pudo guardar: {}".format(exc), "error")
        return None
