# -*- coding: utf-8 -*-
"""Interactive management of saved keyword sets."""


def manage_keyword_sets(repo, dialog, notify, log, input_type=None):
    try:
        keyword_sets = repo.list_keyword_sets()
        enabled_count = sum(1 for item in keyword_sets if item["enabled"])
        action = dialog.select(
            "Palabras clave — {}/{} conjuntos activos".format(enabled_count, len(keyword_sets)),
            [
                "Activar / desactivar conjuntos para búsqueda automática",
                "Crear conjunto personalizado (palabra a palabra)",
                "Ver o editar conjuntos guardados",
            ],
        )
        if action == 0:
            labels = [
                "{} ({} palabras){}".format(
                    item["name"], len(item["keywords"]),
                    "" if item["is_builtin"] else " [Personalizado]",
                )
                for item in keyword_sets
            ]
            preselect = [idx for idx, item in enumerate(keyword_sets) if item["enabled"]]
            chosen = dialog.multiselect(
                "Selecciona los conjuntos activos", labels, preselect=preselect,
            )
            if chosen is None:
                return
            chosen_indices = set(chosen)
            for idx, keyword_set in enumerate(keyword_sets):
                should_enable = idx in chosen_indices
                if keyword_set["enabled"] != should_enable:
                    repo.set_keyword_set_enabled(keyword_set["name"], should_enable)
            notify("{} conjunto(s) activos guardados.".format(len(chosen_indices)))
        elif action == 1:
            from resources.lib.keyword_set_ui import create_custom_keyword_set
            create_custom_keyword_set(
                repo,
                lambda heading: dialog.input(heading, input_type=input_type),
                notify,
            )
        elif action == 2:
            if not keyword_sets:
                notify("No hay conjuntos de palabras clave guardados.")
                return
            labels = [
                "{} ({} palabras) — {}".format(
                    item["name"], len(item["keywords"]), ", ".join(item["keywords"][:3]),
                )
                for item in keyword_sets
            ]
            index = dialog.select("Conjuntos de palabras clave", labels)
            if index < 0:
                return
            chosen_set = keyword_sets[index]
            options = [
                "Ver palabras ({})".format(len(chosen_set["keywords"])),
                "Añadir más palabras",
            ]
            if not chosen_set["is_builtin"]:
                options.append("Eliminar conjunto")
            sub_action = dialog.select(chosen_set["name"], options)
            if sub_action == 0:
                dialog.ok(chosen_set["name"], "\n".join(chosen_set["keywords"]))
            elif sub_action == 1:
                extra = []
                while True:
                    word = (dialog.input(
                        "Nueva palabra para '{}' (vacío para terminar)".format(chosen_set["name"]),
                        input_type=input_type,
                    ) or "").strip()
                    if not word:
                        break
                    extra.append(word)
                if extra:
                    repo.add_words_to_keyword_set(chosen_set["name"], extra)
                    notify("Conjunto '{}' actualizado.".format(chosen_set["name"]))
            elif sub_action == 2 and not chosen_set["is_builtin"]:
                if dialog.yesno(
                    "Eliminar conjunto", "¿Eliminar el conjunto '{}'?".format(chosen_set["name"]),
                ):
                    repo.delete_keyword_set(chosen_set["name"])
                    notify("Conjunto eliminado.")
    except Exception as exc:
        log("Error al gestionar palabras clave: {}".format(exc))
        notify("Error en palabras clave: {}".format(exc), "error")
