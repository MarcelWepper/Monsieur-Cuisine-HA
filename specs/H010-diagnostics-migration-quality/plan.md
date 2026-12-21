# Plan

`__init__.py` registers actions and sets up and unloads entries, `migration.py` raises old entries to the current version, `diagnostics.py` redacts. `quality_scale.yaml` records Home Assistant's rules per integration. `mypy.ini` sets `strict = True`. CI runs pytest, tests_ha with a 95 % coverage gate, mypy, hassfest, HACS validation and the browser jobs.

Before a release proposal: run unit, tests_ha and mypy on the frozen tree (constitution II).
