# Tasks H013

## Evidence

- [x] FR-01 `tests_ha/test_chat.py` (`test_a_forged_history_cannot_add_a_second_speaker`).
- [x] FR-02 `tests_ha/test_chat_relay.py` (`test_an_oversize_relay_message_is_refused_before_the_agent_is_asked`).
- [x] FR-03 `tests_ha/test_chat.py` (`test_a_history_with_wrong_types_or_unknown_roles_is_ignored`, `test_one_long_history_entry_is_cut_to_the_size_cap`), `tests_ha/test_chat_relay.py` (`test_a_history_that_is_not_a_list_is_not_passed_on`).
- [x] FR-04 Options text in both languages and a paragraph in `docs/HOW-IT-WORKS.md`.
- [ ] FR-05 Not done by decision: the history stays in the system prompt. Open for Marcel.

## Files

- custom_components/monsieur_cuisine_cloud/chat_relay.py
- custom_components/monsieur_cuisine_cloud/chat.py
- custom_components/monsieur_cuisine_cloud/strings.json
- custom_components/monsieur_cuisine_cloud/translations/en.json
- custom_components/monsieur_cuisine_cloud/translations/de.json
- docs/HOW-IT-WORKS.md
- tests_ha/test_chat.py
- tests_ha/test_chat_relay.py
