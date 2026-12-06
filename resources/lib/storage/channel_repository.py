# -*- coding: utf-8 -*-
"""Public ChannelRepository facade, preserving the original repository API."""

from resources.lib.storage.channel_repository_core import (
    AVAILABILITY_STATES,
    BUILTIN_KEYWORD_SETS,
    SOURCE_TYPES,
    STATUSES,
    _dedupe_keywords,
    _iso,
    _utc_now,
    normalize_channel,
)
from resources.lib.storage.channel_catalog_write import ChannelCatalogWriteMixin
from resources.lib.storage.channel_catalog_query import ChannelCatalogQueryMixin
from resources.lib.storage.channel_lifecycle import ChannelLifecycleMixin
from resources.lib.storage.channel_auxiliary import ChannelAuxiliaryMixin
from resources.lib.storage.stream_candidate_repository import StreamCandidateMixin


class ChannelRepository(
    ChannelCatalogWriteMixin,
    ChannelCatalogQueryMixin,
    ChannelLifecycleMixin,
    ChannelAuxiliaryMixin,
    StreamCandidateMixin,
    __import__("resources.lib.storage.channel_repository_core", fromlist=["ChannelRepositoryCore"]).ChannelRepositoryCore,
):
    """SQLite repository assembled from focused persistence mixins."""
    pass
