# Plan

Rewrite the outdated docstrings, copy `translations/en.json` to `strings.json` and delete the unused helpers together with their test lines. Raise the Home Assistant version of the `relay-browser` job with the package versions that Home Assistant 2026.11.3 pins in its component manifests. Move the unit-test packages into `requirements_test.txt`. Static tests guard the strings, the pins and the removed references.
