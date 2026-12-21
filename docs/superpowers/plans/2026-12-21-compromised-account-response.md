# Compromised-account response Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** When one member posts the same scam message in 3 or more channels within 60 seconds, Contain times them out, deletes the copies, DMs them recovery steps and alerts moderators.

**Architecture:** Pure-logic core (`fingerprint`, `detector`, `scamdomains`) with no discord imports, a SQLite `store` that keeps only hashes and metadata, a `responder` that takes a small `Actions` protocol so it is testable with fakes, and a thin `bot` module that wires discord.py events to them.

**Tech Stack:** Python 3.12, discord.py >= 2.4, sqlite3 (stdlib), pytest, ruff (line length 100).

**Spec:** `C:\Users\eduol\.claude\flujo\PLAN-discord-bot.md`, items 10, 12, 13, 14 (first bullet only).

## Global Constraints

- Everything user-facing (DMs, alerts, log lines shown to mods) is English only.
- The text of messages is never stored: the SQLite schema has no content column. Only hashes and metadata, kept `RETENTION_DAYS` (default 30).
- Invite permissions integer is exactly `1099511721088`.
- Detection threshold: same author, same fingerprint, at least 3 distinct channels, within 60 seconds.
- Config from env only (`load_config`); no secrets in code, logs or tests.
- Python >= 3.11, `from __future__ import annotations` in every module, `ruff check .` and `pytest` green before each commit.

## Review Focus

- Bot or webhook authors and members with mod permissions must never be actioned (test in Task 5).
- Same text posted 3 times in one channel is spam but not a cross-channel hit; must not trigger (Task 2).
- Messages shorter than 8 normalized characters ("lol", emoji only) must never fingerprint (Task 1).
- Unicode lookalikes and extra whitespace/case must still fingerprint the same (Task 1).
- Discord API failures (Forbidden on timeout, message already deleted) must not abort the remaining actions or crash the handler (Task 5).

---

### Task 1: Message fingerprinting

**Files:**
- Create: `src/contain/fingerprint.py`
- Test: `tests/test_fingerprint.py`

**Interfaces:**
- Produces: `normalize(text: str) -> str`, `fingerprint(text: str) -> str | None` (hex sha256 of the normalized text; `None` if the normalized text is under `MIN_LENGTH`), `MIN_LENGTH: int = 8`, `extract_domains(text: str) -> list[str]` (lowercase hostnames of http/https URLs, `www.` stripped, in order, deduplicated).

- [ ] **Step 1: Write failing tests** in `tests/test_fingerprint.py`:
  `test_same_text_different_case_and_spaces_match` (`"Free  NITRO here"` vs `"free nitro here"` equal), `test_unicode_lookalikes_match` (`"frее nitro"` with Cyrillic `е` equals the Latin one, via NFKC plus a small confusables map for Cyrillic/Greek lookalikes), `test_short_text_returns_none` (`"lol"`, `"👍👍👍"`), `test_different_text_differs`, `test_extract_domains` (`"go https://WWW.Evil.com/x and http://a.io"` → `["evil.com", "a.io"]`).
- [ ] **Step 2:** Run `uv run --python 3.12 --extra dev pytest tests/test_fingerprint.py -q`. Expected: FAIL (module missing).
- [ ] **Step 3: Implement** the four names above in `src/contain/fingerprint.py`. `normalize`: NFKC, casefold, map confusables, collapse whitespace. Use `urllib.parse.urlsplit` plus a regex `https?://\S+` for domains.
- [ ] **Step 4:** Re-run the test file. Expected: 5 passed.
- [ ] **Step 5: Commit** `git add src/contain/fingerprint.py tests/test_fingerprint.py && git commit -m "Add message fingerprinting"`.

### Task 2: Cross-channel spam detector

**Files:**
- Create: `src/contain/detector.py`
- Test: `tests/test_detector.py`

**Interfaces:**
- Consumes: nothing from other tasks (takes the fingerprint string).
- Produces: `@dataclass(frozen=True) class Hit: guild_id: int; user_id: int; fingerprint: str; channel_ids: tuple[int, ...]; message_ids: tuple[tuple[int, int], ...]` (message_ids are `(channel_id, message_id)`); `class SpamDetector: __init__(self, threshold: int = 3, window_seconds: float = 60.0)`; `observe(self, *, guild_id: int, user_id: int, channel_id: int, message_id: int, fingerprint: str, now: float) -> Hit | None`. After a hit is returned, that `(guild, user, fingerprint)` is silenced for the window so the same burst yields one `Hit`. In-memory only, entries older than the window are pruned on every `observe`.

- [ ] **Step 1: Write failing tests** in `tests/test_detector.py`: `test_three_channels_within_window_hits` (t=0,10,20, channels 1,2,3, asserts `Hit.channel_ids == (1, 2, 3)` and all three message ids), `test_two_channels_no_hit`, `test_same_channel_three_times_no_hit`, `test_outside_window_no_hit` (t=0, 30, 61 → none), `test_different_users_do_not_combine`, `test_fourth_message_in_burst_does_not_hit_again`, `test_old_entries_are_pruned` (after a long gap the internal state is empty; assert via a `len(detector)` method returning tracked entry count).
- [ ] **Step 2:** Run the file. Expected: FAIL.
- [ ] **Step 3: Implement** `Hit` and `SpamDetector` in `src/contain/detector.py`; key a dict by `(guild_id, user_id, fingerprint)` to a list of `(t, channel_id, message_id)`.
- [ ] **Step 4:** Run the file. Expected: 7 passed.
- [ ] **Step 5: Commit** `git commit -m "Add cross-channel spam detector"` with the two files.

### Task 3: SQLite store without message text

**Files:**
- Create: `src/contain/store.py`
- Test: `tests/test_store.py`

**Interfaces:**
- Consumes: `Hit` from Task 2.
- Produces: `class Store: __init__(self, path: str)` (`":memory:"` allowed), `record_incident(self, hit: Hit, *, action: str, created_at: float) -> int` (returns row id), `purge_older_than(self, *, now: float, retention_days: int) -> int` (rows deleted), `list_incidents(self, guild_id: int) -> list[dict]` (keys `id, guild_id, user_id, fingerprint, channel_ids, action, created_at`), `columns(self) -> list[str]` (incident table column names, used by the privacy test). Table `incidents(id INTEGER PRIMARY KEY, guild_id INTEGER, user_id INTEGER, fingerprint TEXT, channel_ids TEXT, action TEXT, created_at REAL)`; `channel_ids` is comma-joined ints.

- [ ] **Step 1: Write failing tests**: `test_record_and_list_roundtrip`; `test_schema_has_no_content_column` (asserts `set(store.columns()) == {"id","guild_id","user_id","fingerprint","channel_ids","action","created_at"}`); `test_no_row_contains_original_text` (build a fingerprint from `"free nitro at evil.com"`, record an incident, dump every row of every table with `iterdump`, assert neither the text nor `"evil.com"` appears); `test_purge_removes_only_old_rows` (30-day retention, rows at day 0 and day 29, now = day 31 → only the day-0 row removed); `test_purge_with_retention_1_keeps_today`.
- [ ] **Step 2:** Run the file. Expected: FAIL.
- [ ] **Step 3: Implement** `Store` with `sqlite3.connect(path)`, schema created in `__init__`, parameterized queries only.
- [ ] **Step 4:** Run the file. Expected: 5 passed.
- [ ] **Step 5: Commit** `git commit -m "Add incident store with 30-day retention"`.

### Task 4: Scam domain check

**Files:**
- Create: `src/contain/scamdomains.py` (the seed list lives in the module as a frozenset)
- Test: `tests/test_scamdomains.py`

**Interfaces:**
- Consumes: `extract_domains` from Task 1.
- Produces: `SEED_DOMAINS: frozenset[str]` (at least `discord-nitro.gift`, `discordgift.site`, `steamcommunnity.com`, `dlscord.gift`), `is_scam_domain(domain: str, extra: frozenset[str] = frozenset()) -> bool` (match on exact domain or any parent domain, e.g. `x.discordgift.site` matches), `scam_domains_in(text: str, extra: frozenset[str] = frozenset()) -> list[str]`.

- [ ] **Step 1: Write failing tests**: exact match, subdomain match, `discord.com` and `steamcommunity.com` NOT matched, `notdiscordgift.site` NOT matched (suffix must align on a dot), `scam_domains_in("hey https://dlscord.gift/a")` → `["dlscord.gift"]`.
- [ ] **Step 2:** Run the file. Expected: FAIL.
- [ ] **Step 3: Implement** with a dot-aligned parent walk (`a.b.c` → `b.c` → `c`).
- [ ] **Step 4:** Run the file. Expected: 5 passed.
- [ ] **Step 5: Commit** `git commit -m "Add scam domain matching"`.

### Task 5: Responder with injectable actions

**Files:**
- Create: `src/contain/responder.py`
- Test: `tests/test_responder.py`

**Interfaces:**
- Consumes: `Hit` (Task 2), `Store` (Task 3).
- Produces: `class Actions(Protocol)` with async methods `timeout(guild_id: int, user_id: int, minutes: int) -> None`, `delete_message(channel_id: int, message_id: int) -> None`, `dm(user_id: int, text: str) -> None`, `alert(guild_id: int, text: str) -> None`; constants `TIMEOUT_MINUTES = 60`, `RECOVERY_DM: str` (English; mentions changing the password, logging out of all devices, enabling 2FA, and that the server team has not banned them); `async def respond(hit: Hit, *, actions: Actions, store: Store, now: float) -> str` returning the action label stored (`"timeout+delete"`, or `"partial"` if any step raised). Each step is wrapped so one failure (any `Exception`) does not skip the rest; the alert always runs last and lists which steps failed. `def is_exempt(*, is_bot: bool, is_webhook: bool, can_moderate: bool) -> bool` true if any flag is true.

- [ ] **Step 1: Write failing tests** with a `FakeActions` recording calls: `test_full_response_calls_everything` (1 timeout of 60 min, 3 deletes, 1 DM equal to `RECOVERY_DM`, 1 alert, incident stored with `"timeout+delete"`); `test_forbidden_timeout_still_deletes_and_alerts` (timeout raises, deletes and alert still happen, label `"partial"`, alert text names the failed step); `test_already_deleted_message_does_not_abort`; `test_dm_closed_does_not_abort`; `test_recovery_dm_mentions_password_2fa_and_logout` (substring asserts, case-insensitive); `test_is_exempt_truth_table` (bot, webhook, mod each exempt; none → not exempt).
- [ ] **Step 2:** Run the file. Expected: FAIL.
- [ ] **Step 3: Implement** `Actions`, constants, `is_exempt` and `respond`; order: timeout, deletes, DM, store, alert.
- [ ] **Step 4:** Run the file. Expected: 6 passed.
- [ ] **Step 5: Commit** `git commit -m "Add responder with failure-tolerant actions"`.

### Task 6: Wire it into the bot, permissions constant and docs

**Files:**
- Create: `src/contain/bot.py`, `src/contain/permissions.py`
- Modify: `src/contain/__main__.py`, `README.md`, `CHANGELOG.md`
- Test: `tests/test_permissions.py`, `tests/test_bot_wiring.py`

**Interfaces:**
- Consumes: `fingerprint`, `SpamDetector`, `Store`, `respond`, `is_exempt`, `Actions`, `Config`.
- Produces: `INVITE_PERMISSIONS: int = 1099511721088` and `def invite_url(client_id: int) -> str` (`https://discord.com/oauth2/authorize?client_id=<id>&scope=bot%20applications.commands&permissions=1099511721088`); `class DiscordActions` implementing `Actions` over a `discord.Client`; `async def handle_message(*, detector, store, actions, config, now, guild_id, channel_id, message_id, user_id, content, is_bot, is_webhook, can_moderate) -> Hit | None` (pure of discord types so it is testable: skips exempt authors, fingerprints content, runs detector, calls `respond` on a hit); `def build_client(config: Config) -> discord.Client` registering `on_message` and a daily purge task via `store.purge_older_than`.

- [ ] **Step 1: Write failing tests.** `tests/test_permissions.py`: `test_permissions_integer_is_exact` (`INVITE_PERMISSIONS == 1099511721088`), `test_permissions_are_the_documented_flags` (equals `discord.Permissions(view_audit_log=True, view_channel=True, moderate_members=True, send_messages=True, manage_messages=True, embed_links=True, read_message_history=True).value`), `test_invite_url_contains_the_integer`. `tests/test_bot_wiring.py` with fakes: `test_three_channel_burst_triggers_response`, `test_bot_author_is_ignored`, `test_moderator_author_is_ignored`, `test_short_message_is_ignored`, `test_nothing_is_persisted_for_normal_messages` (store has zero incidents and no row contains the text after 20 benign messages).
- [ ] **Step 2:** Run both files. Expected: FAIL.
- [ ] **Step 3: Implement** `permissions.py`, `bot.py` and update `__main__.py` to use `build_client`; request the privileged `message_content` intent (needed to fingerprint, text is hashed in memory and never persisted) and replace the old "does not read message content" comment with that explanation. `DiscordActions.timeout` uses `Member.timeout(timedelta(minutes=...))`.
- [ ] **Step 4:** Run `uv run --python 3.12 --extra dev pytest -q` and `ruff check .`. Expected: all tests pass, ruff clean.
- [ ] **Step 5: Docs.** In `README.md` add a short "How detection works" section (hash only, in memory, 3 channels in 60 s, what Contain does, the Message Content intent and why) and mention it in `CHANGELOG.md` under Unreleased. Run humanizer on the README paragraph before committing.
- [ ] **Step 6: Commit** `git commit -m "Wire compromised-account response into the bot"`.

---

## Notes for the human

- `message_content` is a privileged intent: it must be switched on in the Developer Portal for Contain (a toggle Edu flips; it needs no verification below 100 servers).
- Not in this plan: `/incident` timeline (Task for the next plan), honeypot, profile rule, MD for AutoMod blocks, FAQ copy checks.
