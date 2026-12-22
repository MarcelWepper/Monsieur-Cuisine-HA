# State

Owner: HA (this repository). Merged in pull request 9 and released in 2.9.0 (2026-12-21). Mutation check: 7 tests fail without the gate, 2 without the later-turn rule.

Fixed on 2026-12-22: from 2.9.0 a code also worked in the same model turn once five seconds had passed, against FR-03. The pause now only counts when Home Assistant gives no turn ID. In review, planned for 2.10.0.
