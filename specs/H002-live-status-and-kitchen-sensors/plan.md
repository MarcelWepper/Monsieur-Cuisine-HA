# Plan

`coordinator.py` polls the account and runs the live stream. The `mcbridge/` decoder turns TLV, JSON and MC3/MC30 frames into one status. `kitchen_store.py` and the sensors derive state, step and notifications. Connection evidence picks the freshest signal between push, poll and explicit disconnect.

Tests feed recorded frames and sequences, so no Smart is needed. Standby behaviour was observed live and is not asserted.
