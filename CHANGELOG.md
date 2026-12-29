# Changelog

## 0.4.1

- Lists that a Python server wraps as `{"result": {...}}` are now checked. They used to be skipped.

## 0.4.0

- Added `cross_check`, a filtered request that can prove a list is incomplete when a tool
  has no limit or paging input. It caught two more of the ten public bugs.
- The default and maximum number of calls per tool is now 5. Only a cross-check uses the fifth.
- New README, demo video and screenshots.

## 0.3.0

- Added a benchmark of ten public bug reports, `python -m samples.benchmark`.
- Lists that Python servers send as a JSON string are now checked. They used to be skipped.
- A known count now overrules a total that only repeats the page length. It used to give CAN'T TELL.
- Any flag whose name ends in `truncated`, such as `list_truncated`, is recognised.

## 0.2.0

**Verdicts that changed**

- Common field names such as `totalCount`, `nextPageToken`, `hasNextPage` and a cursor
  inside `pagination` are recognised. These replies used to get a false FAIL.
- Text notices such as `[TRUNCATED] Showing 20 of 90` count as a clear warning.
- A total that is too small now leads to FAIL when more IDs turn up. It used to give CAN'T TELL.
- A tool's own total no longer earns PASS without another check, except for an empty list.
- A reply that claims to be complete while records are missing gets FAIL.
- An extra check that fails no longer discards proof already found.

**Added**

- `--strict`, `--version`, `discover --env` and the `env` setting.
- A published maximum limit and pages that start at 0 are read from the tool's schema.
- Six sample tools with their own answer key.

**Changed**

- Configs store the server command as typed, so they work on other computers and in CI.
  Run `discover` again to replace a config made with 0.1.0.
- Tests must start from the first page.

## 0.1.0

First version.
