# H030 The account choice shows only Deutsch and English

Status: planned for 2.11.1.

## Scope

Marcel wants no country names such as "(Cyprus)" in the account choice, only German or English (2026-12-30). Only the names on screen and in the docs change.

## User Scenarios & Testing

### 1. Choosing the account (Priority: P1)

Given a person who adds or reconfigures the integration, when the account choice opens, then it offers Deutsch, English and the Local Kitchen, without a country name.

### 2. An existing English account (Priority: P1)

Given an entry with the stored region `CY`, when it loads or signs in again, then it still uses `CY`, `en-CY` and `en-US`.

## Edge cases

- English signs in with Lidl's Cyprus profile. A German account needs Deutsch even if Home Assistant is in English, so the dialog says so.

## Out of scope

- Other Lidl countries, and the stored values.

## Requirements

- FR-01 The choice shows "Deutsch" and "English" and no country name. The Local Kitchen stays.
- FR-02 The stored values `DE`, `CY` and `LOCAL` and their sign-in and cloud languages do not change.
- FR-03 The dialog's texts and the docs speak of the account's language and tell a German account to use Deutsch.

## Success criteria

- SC-01 The new test and the existing sign-in tests pass.
