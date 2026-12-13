"""Firebase endpoint derivation for the long-poll chat bridge."""
from __future__ import annotations

import pytest

from custom_components.monsieur_cuisine_cloud.chat_relay import relay_url_from_sync_url


def test_relay_url_uses_the_matching_firebase_function() -> None:
    assert relay_url_from_sync_url(
        "https://europe-west3-example.cloudfunctions.net/haSyncDelta"
    ) == "https://europe-west3-example.cloudfunctions.net/haChatRelay"


@pytest.mark.parametrize(
    "url",
    [
        "http://example.test/haSyncDelta",
        "https://example.test/other",
        "not a URL",
    ],
)
def test_relay_url_rejects_non_firebase_sync_urls(url: str) -> None:
    with pytest.raises(ValueError):
        relay_url_from_sync_url(url)
