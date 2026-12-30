# Plan

- `lidl_export.py`: `store.export_first` names the requested recipe; `lidl_skipped` holds skipped account recipes; `lidlExportRetryMs` holds the end of a pause. `is_waiting` says what still has to be written, `is_due` adds the pause.
- `chat_relay.py`: set `export_first` and await `async_refresh`, which waits for a running refresh.
- `mcbridge/payload.py`: `clip`. `firebase_sync.py` and `cooking_panel.py` use it for every text they send.
- `coordinator.py`: warn once about a refused sync.
- `cooking_panel.py`: optional account for the kitchen sensors. The sidebar page still follows all accounts.
- `service/smart_service.py`: connect, then open with retries on a refusal.
