"""The account choice names languages; the stored values stay (H030)."""
import ast
from pathlib import Path

CONST = Path(__file__).resolve().parents[1] / "custom_components/monsieur_cuisine_cloud/const.py"
VALUES = {
    node.targets[0].id: ast.literal_eval(node.value)
    for node in ast.parse(CONST.read_text()).body
    if isinstance(node, ast.Assign) and isinstance(node.value, ast.Dict)
}


def test_the_choice_names_languages_and_no_country():
    labels = VALUES["REGION_LABELS"]
    assert (labels["DE"], labels["CY"]) == ("Deutsch", "English")
    assert "Cyprus" not in str(labels) and "Deutschland" not in str(labels)


def test_stored_values_and_languages_stay():
    assert set(VALUES["REGION_LABELS"]) == {"DE", "CY", "LOCAL"}
    assert VALUES["LOGIN_LANGUAGES"] == {"CY": "en-CY", "DE": "de-DE"}
    assert VALUES["CLOUD_LANGUAGES"] == {"CY": "en-US", "DE": "de-DE", "LOCAL": "de-DE"}
