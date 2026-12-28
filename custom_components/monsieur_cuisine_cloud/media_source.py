"""Hands the photo of a running scan to an AI Task, which takes attachments only as media sources.

A photo has a random ID and can be resolved only while its scan runs. Nothing is listed or served.
"""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from homeassistant.components.media_player import MediaClass, MediaType
from homeassistant.components.media_source import (
    BrowseMediaSource,
    MediaSource,
    MediaSourceItem,
    PlayMedia,
    Unresolvable,
)
from homeassistant.core import HomeAssistant
from homeassistant.util.hass_dict import HassKey

from .const import DOMAIN

_PHOTOS: HassKey[dict[str, Path]] = HassKey(f"{DOMAIN}_scan_photos")


@contextmanager
def offer_photo(hass: HomeAssistant, path: Path) -> Iterator[str]:
    """Make a photo resolvable for the length of the block and yield its media content ID."""
    photos = hass.data.setdefault(_PHOTOS, {})
    photo_id = uuid4().hex
    photos[photo_id] = path
    try:
        yield f"media-source://{DOMAIN}/{photo_id}"
    finally:
        del photos[photo_id]


async def async_get_media_source(hass: HomeAssistant) -> ScanPhotoSource:
    """Called by Home Assistant's media source integration."""
    return ScanPhotoSource(hass)


class ScanPhotoSource(MediaSource):
    name = "Monsieur Cuisine"

    def __init__(self, hass: HomeAssistant) -> None:
        super().__init__(DOMAIN)
        self.hass = hass

    async def async_resolve_media(self, item: MediaSourceItem) -> PlayMedia:
        path = self.hass.data.get(_PHOTOS, {}).get(item.identifier)
        if path is None:
            raise Unresolvable(f"Unknown photo: {item.identifier}")
        # Only the path is used. No view serves the photo, so there is no address for it.
        return PlayMedia("", "image/jpeg", path=path)

    async def async_browse_media(self, item: MediaSourceItem) -> BrowseMediaSource:
        """The media browser lists every source; this one stays empty."""
        return BrowseMediaSource(
            domain=DOMAIN, identifier=None, media_class=MediaClass.DIRECTORY, media_content_type=MediaType.IMAGE,
            title="Monsieur Cuisine", can_play=False, can_expand=True, children=[],
        )
