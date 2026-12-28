"""Photos go through Home Assistant's public AI Task function, with real AI Task entities (H025)."""
from __future__ import annotations

import base64
import io
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image
from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.setup import async_setup_component

from custom_components.monsieur_cuisine_cloud.const import DOMAIN
from custom_components.monsieur_cuisine_cloud.media_source import offer_photo
from custom_components.monsieur_cuisine_cloud.pantry_index import _vision_entity, extract_recipe_from_photo
from custom_components.monsieur_cuisine_cloud.recipe_panel import run_command

# AI Task needs the conversation integration's packages, as pinned in CI.
pytest.importorskip("hassil")

from homeassistant.components import ai_task, media_source  # noqa: E402
from homeassistant.components.ai_task.const import DATA_COMPONENT, DATA_PREFERENCES  # noqa: E402

TEXT = ai_task.AITaskEntityFeature.GENERATE_DATA
VISION = TEXT | ai_task.AITaskEntityFeature.SUPPORT_ATTACHMENTS
RECIPE = json.dumps({
    "title": "Omas Tomatensuppe", "description": "Schnell und cremig", "servings": 4,
    "preparation_min": 10, "ready_in_min": 25,
    "ingredients": ["500 g Tomaten", "1 Zwiebel", "200 ml Sahne"],
    "steps": ["Zwiebel 5 Sek./Stufe 5 zerkleinern.", "Tomaten 15 Min./100 °C/Stufe 1 kochen."],
})


class FakeTask(ai_task.AITaskEntity):
    def __init__(self, name: str, features: ai_task.AITaskEntityFeature, answer: object = RECIPE) -> None:
        self.entity_id = f"ai_task.{name}"
        self._attr_supported_features = features
        self.answer = answer
        self.seen: list[tuple[str, str, bytes, Path]] = []

    async def _async_generate_data(self, task, chat_log):
        [photo] = task.attachments
        self.seen.append((photo.media_content_id, photo.mime_type, photo.path.read_bytes(), photo.path))
        if isinstance(self.answer, Exception):
            raise self.answer
        return ai_task.GenDataTaskResult(conversation_id=chat_log.conversation_id, data=self.answer)


def _photo() -> str:
    buf = io.BytesIO()
    Image.new("RGB", (320, 240), (180, 90, 50)).save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


async def _setup(hass: HomeAssistant, config_entry, *entities: FakeTask, preferred: str | None = None) -> None:
    for component in ("homeassistant", "http", "ai_task"):
        assert await async_setup_component(hass, component, {})
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.data[DATA_COMPONENT].async_add_entities(list(entities))
    hass.data[DATA_PREFERENCES].gen_data_entity_id = preferred
    await hass.async_block_till_done()


async def test_the_panel_scan_reaches_the_preferred_entity_and_leaves_no_photo(
    hass: HomeAssistant, config_entry, mock_cloud, hass_admin_user,
) -> None:
    other, chosen = FakeTask("other", VISION), FakeTask("chosen", VISION)
    await _setup(hass, config_entry, other, chosen, preferred="ai_task.chosen")
    results: list = []
    connection = SimpleNamespace(user=hass_admin_user, context=lambda _msg: Context(user_id=hass_admin_user.id),
                                 send_result=lambda _id, result: results.append(result))
    await run_command(hass, connection, {"id": 1, "action": "recipe_from_photo", "account": config_entry.entry_id,
                                         "image": _photo(), "language": "de-DE"})
    recipe = results[0]["recipe"]
    assert recipe["title"] == "Omas Tomatensuppe"
    assert len(recipe["groups"][0]["ingredients"]) == 3
    assert not other.seen
    [(content_id, mime_type, jpeg, path)] = chosen.seen
    assert content_id.startswith(f"media-source://{DOMAIN}/")
    assert mime_type == "image/jpeg"
    assert jpeg.startswith(b"\xff\xd8")
    # Afterwards the photo is neither on disk nor resolvable.
    assert not path.exists()
    with pytest.raises(media_source.Unresolvable):
        await media_source.async_resolve_media(hass, content_id, None)


# How Home Assistant 2026.11 reports a missing or blind preferred entity, and the retry that follows,
# is tested in tests/ha_runtime_smoke.py: this harness brings 2026.10.
async def test_the_fallback_is_the_first_entity_that_sees_pictures(hass: HomeAssistant, config_entry, mock_cloud) -> None:
    await _setup(hass, config_entry, FakeTask("a_text", TEXT), FakeTask("b_vision", VISION), FakeTask("c_vision", VISION))
    assert _vision_entity(hass) == "ai_task.b_vision"


@pytest.mark.parametrize(("features", "key"), [
    (None, "ai_task_unavailable"),
    (TEXT, "ai_task_no_vision"),
    (ai_task.AITaskEntityFeature.GENERATE_IMAGE, "ai_task_unavailable"),
])
async def test_without_a_usable_entity_the_fallback_says_why(hass: HomeAssistant, config_entry, mock_cloud, features, key) -> None:
    await _setup(hass, config_entry, *([FakeTask("only", features)] if features else []))
    with pytest.raises(HomeAssistantError) as err:
        _vision_entity(hass)
    assert err.value.translation_key == key


async def test_without_the_ai_task_integration_the_scan_says_so(hass: HomeAssistant) -> None:
    with pytest.raises(HomeAssistantError) as err:
        await extract_recipe_from_photo(hass, Context(), _photo())
    assert err.value.translation_key == "ai_task_unavailable"


@pytest.mark.parametrize("answer", [{"title": "Leer", "ingredients": [], "steps": []}, "no json", RuntimeError("model down")])
async def test_an_unusable_answer_fails_and_removes_the_photo(hass: HomeAssistant, config_entry, mock_cloud, answer) -> None:
    vision = FakeTask("vision", VISION, answer)
    await _setup(hass, config_entry, vision, preferred="ai_task.vision")
    with pytest.raises(HomeAssistantError) as err:
        await extract_recipe_from_photo(hass, Context(), _photo(), language="en-US")
    assert err.value.translation_key == "photo_scan_failed"
    assert not vision.seen[0][3].exists()


async def test_the_media_browser_shows_no_photos(hass: HomeAssistant, config_entry, mock_cloud, tmp_path) -> None:
    await _setup(hass, config_entry)
    with offer_photo(hass, tmp_path / "photo.jpg") as content_id:
        assert (await media_source.async_resolve_media(hass, content_id, None)).url == ""
        folder = await media_source.async_browse_media(hass, f"media-source://{DOMAIN}")
        assert folder.children == []
