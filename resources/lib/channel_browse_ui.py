# -*- coding: utf-8 -*-
"""Category, country, region and topic navigation for channel browsing."""


def browse_category(
    repo, category, country="", region="", topic="", page=0,
    add_item=None, action_url=None, end_directory=None, render_channel_page=None,
):
    """Render the next hierarchy level or delegate to the channel result page."""
    page = max(0, int(page or 0))

    if category in ("TDT", "RADIOS") and not country:
        countries = repo.list_facets("country", category=category)
        for facet in countries:
            add_item(
                "{} ({})".format(facet["value"], facet["count"]),
                action_url("browse", category=category, country=facet["value"]),
                is_folder=True,
            )
        add_item(
            "+ Explorar cualquier país del mundo",
            action_url("explore_world", category=category),
            is_folder=False,
        )
        end_directory()
        return

    if category in ("TDT", "RADIOS") and country and not region:
        regions = repo.list_facets("region", category=category, country=country)
        if len(regions) > 1:
            add_item(
                "Todos en {}".format(country),
                action_url("browse", category=category, country=country, region="__ALL__"),
                is_folder=True,
            )
            for facet in regions:
                add_item(
                    "{} ({})".format(facet["value"], facet["count"]),
                    action_url("browse", category=category, country=country, region=facet["value"]),
                    is_folder=True,
                )
            end_directory()
            return

    if category == "OTRAS" and not topic and not country:
        topics = repo.list_facets("topic", category="OTRAS")
        if topics:
            for facet in topics:
                add_item(
                    "Temática: {} ({})".format(facet["value"], facet["count"]),
                    action_url("browse", category="OTRAS", topic=facet["value"]),
                    is_folder=True,
                )
        add_item(
            "+ Explorar otras cadenas de cualquier país",
            action_url("explore_world", category="OTRAS"),
            is_folder=False,
        )
        if not topics:
            render_channel_page(repo, category="OTRAS", page=page)
            return
        end_directory()
        return

    effective_region = "" if region == "__ALL__" else region
    render_channel_page(
        repo,
        category=category,
        country=country,
        region=effective_region,
        topic=topic,
        page=page,
    )
