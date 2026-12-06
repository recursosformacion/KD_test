# -*- coding: utf-8 -*-
"""Action dispatcher for MatchFinder's Kodi entry point."""

def configure(namespace):
    globals().update({key: value for key, value in namespace.items() if not key.startswith('__')})


def dispatch(params):
    action = params.get("action")
    if action == "browse":
        browse_category(
            params.get("category", "TDT"),
            country=params.get("country", ""),
            region=params.get("region", ""),
            topic=params.get("topic", ""),
            page=int(params.get("page", "0") or "0"),
        )
    elif action == "explore_world":
        explore_worldwide(preset_category=params.get("category", ""), ask_query=False)
    elif action == "world_search":
        explore_worldwide(preset_category="", ask_query=True)
    elif action == "favorites":
        _render_channel_page(repository(), favorites_only=True, page=int(params.get("page", "0") or "0"))
    elif action == "play":
        play_channel(params.get("identifier", ""))
    elif action == "play_candidate":
        play_stream_candidate(params.get("url", ""), params.get("title", "Partido"), params.get("source", ""), use_easyproxy=params.get("easyproxy") == "1", legal_status=params.get("legal", "authorized"), url_kind=params.get("kind", "unknown"), referer=params.get("referer", ""), user_agent=params.get("ua", ""))
    elif action == "show_candidate_url":
        show_candidate_url(params.get("url", ""), params.get("title", "Fuente de vídeo"))
    elif action == "quality_check":
        show_stream_quality(
            params.get("url", ""), params.get("title", "Fuente de vídeo"),
            referer=params.get("ref", ""), user_agent=params.get("ua", ""),
        )
    elif action == "open_external_candidate":
        open_external_candidate(params.get("url", ""), params.get("title", "Fuente externa"), legal_status=params.get("legal", "authorized"))
    elif action == "scheduled_info":
        show_scheduled_info(
            params.get("home", ""), params.get("away", ""),
            params.get("when", ""), params.get("channels", ""),
            params.get("state", "Programado"),
            team_only=params.get("team") == "1",
            today_only=params.get("today") == "1",
        )
    elif action == "toggle_fav":
        toggle_favorite(params.get("identifier", ""))
    elif action == "change_cat":
        change_category_dialog(params.get("identifier", ""))
    elif action == "channel_menu":
        ch = repository().get_channel(params.get("identifier", ""))
        if ch:
            manage_channel(ch)
    elif action == "tv_menu":
        tv_menu()
    elif action == "radio_menu":
        radio_menu()
    elif action == "football_menu":
        football_menu()
    elif action == "export_catalogs":
        export_catalog_m3us(refresh=params.get("refresh") == "1")
    elif action == "admin":
        admin_menu()
    elif action == "scan":
        scan(refresh_tdt_radios=False)
    elif action == "source_diagnostics":
        show_source_diagnostics()
    elif action == "daddylive_events":
        show_daddylive_events()
    elif action == "schedule":
        show_match_schedule(
            team_only=params.get("team") == "1",
            today_only=params.get("today") == "1",
        )
    elif action == "match_detail":
        show_match_schedule(
            team_only=params.get("team") == "1",
            match_id=params.get("match_id", ""),
            today_only=params.get("today") == "1",
        )
    elif action == "unmatched_sources":
        show_match_schedule(unmatched_only=True)
    elif action == "refresh_tdt":
        scan(refresh_tdt_radios=True)
    elif action == "discover":
        discover_channels_interactive()
    elif action == "keywords":
        manage_keyword_sets()
    elif action == "invites":
        show_invites()
    elif action == "show":
        show_m3u_location()
    elif action == "settings":
        ADDON.openSettings()
    elif action == "channels":
        manage_channels()
    else:
        main_menu()
