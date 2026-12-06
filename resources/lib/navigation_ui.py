# -*- coding: utf-8 -*-
"""Presentation helpers for MatchFinder's top-level navigation."""


def render_main_menu(add_item, action_url, end_directory):
    add_item("TV", action_url("tv_menu"), is_folder=True)
    add_item("RADIO", action_url("radio_menu"), is_folder=True)
    add_item("FÚTBOL", action_url("football_menu"), is_folder=True)
    add_item("Actualizar listas TV y Radio", action_url("export_catalogs", refresh="1"), is_folder=False)
    add_item("Configuración", action_url("settings"), is_folder=False)
    end_directory()


def render_tv_menu(add_item, action_url, end_directory):
    add_item("TDT nacionales y autonómicos", action_url("browse", category="TDT"), is_folder=True)
    add_item("Otras cadenas", action_url("browse", category="OTRAS"), is_folder=True)
    add_item("Generar / actualizar tv.m3u", action_url("export_catalogs", refresh="1"), is_folder=False)
    end_directory()


def render_radio_menu(add_item, action_url, end_directory):
    add_item("Emisoras por país y región", action_url("browse", category="RADIOS"), is_folder=True)
    add_item("Generar / actualizar radio.m3u", action_url("export_catalogs", refresh="1"), is_folder=False)
    end_directory()


def render_football_menu(add_item, action_url, end_directory, club):
    club = club or "FC Barcelona"
    add_item("Partidos de hoy · todas las competiciones", action_url("schedule", today="1"), is_folder=True)
    add_item("Partidos de hoy de {}".format(club), action_url("schedule", team="1", today="1"), is_folder=True)
    add_item("Próximos partidos de {}".format(club), action_url("schedule", team="1"), is_folder=True)
    add_item("Toda la agenda del mes", action_url("schedule"), is_folder=True)
    add_item(
        "DaddyLive · eventos y enlaces publicados (no verificados)",
        action_url("daddylive_events"),
        is_folder=True,
    )
    add_item("Diagnóstico de fuentes", action_url("source_diagnostics"), is_folder=False)
    add_item(
        "Guía de emisiones oficiales · AllSportDB Live",
        action_url(
            "open_external_candidate",
            url="https://live.allsportdb.com/",
            title="AllSportDB Live · Emisiones oficiales",
            legal="authorized",
        ),
        is_folder=False,
    )
    add_item(
        "Guía de TV por país · Live Soccer TV",
        action_url(
            "open_external_candidate",
            url="https://www.livesoccertv.com/",
            title="Live Soccer TV · Guía de televisión",
            legal="authorized",
        ),
        is_folder=False,
    )
    end_directory()


def render_admin_menu(add_item, action_url, end_directory):
    add_item("Gestionar canales del catálogo", action_url("channels"), is_folder=False)
    add_item("Gestionar palabras clave de búsqueda", action_url("keywords"), is_folder=False)
    add_item("Descubrir canales en Telegram", action_url("discover"), is_folder=False)
    add_item("Invitaciones privadas detectadas", action_url("invites"), is_folder=False)
    add_item("Mostrar ubicación de la lista M3U", action_url("show"), is_folder=False)
    add_item("Configuración del addon", action_url("settings"), is_folder=False)
    end_directory()
