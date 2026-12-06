# -*- coding: utf-8 -*-
"""Kodi-independent orchestration of the interactive channel scan dialog."""


def execute_scan_dialog(
    config,
    repo,
    scan_runner,
    progress_factory,
    notify,
    open_settings,
    gui,
    warning_icon,
    error_icon,
    logger,
    error_level,
    channels_override=None,
    refresh_tdt_radios=False,
    telegram_error_type=None,
):
    """Run the existing scanner while adapting Kodi progress and notifications.

    The scanner algorithm remains in scanner.run_scan. This controller only owns
    the interactive lifecycle: configuration guard, progress callbacks,
    cancellation, result notifications, error reporting and dialog cleanup.
    """
    if not config.get("api_id") or not config.get("api_hash") or not config.get("phone"):
        notify(
            "Configura api_id, api_hash y teléfono en Ajustes.",
            icon=warning_icon,
        )
        open_settings()
        return None

    if callable(repo):
        repo = repo()

    if telegram_error_type is None:
        from resources.lib.telegram_client import TelegramError
        telegram_error_type = TelegramError

    progress = progress_factory()
    heading = (
        "Actualizando TDT y Radios…"
        if refresh_tdt_radios
        else "Revisando canales de Telegram y comprobando enlaces…"
    )
    progress.create("MatchFinder", heading)
    try:
        summary = scan_runner(
            config,
            repo,
            gui=gui,
            interactive=True,
            channels_override=channels_override,
            refresh_tdt_radios=refresh_tdt_radios,
            on_progress=lambda pct, msg: progress.update(pct, msg),
            is_canceled=progress.iscanceled,
        )
        if summary.get("canceled"):
            return summary
        if summary.get("no_channels"):
            notify(
                "Sin canales ni palabras clave activas. Activa conjuntos en Palabras clave o añade canales.",
                icon=warning_icon,
            )
            return summary

        from resources.lib.scan_summary_service import build_scan_summary
        message, level = build_scan_summary(summary)
        if level == "warning":
            notify(message, icon=warning_icon)
        else:
            notify(message)
        return summary
    except telegram_error_type as exc:
        logger("Telegram: {}".format(exc), error_level)
        notify(str(exc), icon=error_icon)
        return None
    except Exception as exc:
        logger("Error durante la búsqueda: {}".format(exc), error_level)
        notify("Error: {}".format(exc), icon=error_icon)
        return None
    finally:
        progress.close()
