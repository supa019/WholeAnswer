# How WholeAnswer was evaluated

These numbers describe small tests with invented records. They show that the rules
behave as intended. They can't tell you how accurate WholeAnswer is on other servers.

## Sample servers

| | Original samples | Added samples |
| --- | ---: | ---: |
| Tools | 15 | 6 |
| Verdicts matching the answer key | 15 | 6 |
| Known hidden gaps | 8 | 5 |
| Flagged with WARN or FAIL | 5 | 4 |
| Left as CAN'T TELL | 3 | 1 |
| Wrongly passed | 0 | 0 |
| False alarms | 0 of 3 | 0 of 1 |

One run makes 49 tool calls. Reproduce it with `python -m samples.evaluate`.

**The two groups aren't equal evidence.** The [original answer key](samples/expected.toml)
was written before the detector existed and hasn't changed. The
[added key](samples/expected_added.toml) was written after a code review found mistakes
and the detector was fixed, so matching it only shows that those fixes still work.

The project was published as a single commit, so the public history can't confirm when
either key, or the public-bug one below, was written.

### How we counted

- **Hidden gap:** the list is partial and the reply has no clear warning.
- **Flagged:** a hidden gap that got WARN or FAIL.
- **False alarm:** WARN or FAIL on a tool that should pass.
- **Exact match:** the verdict equals the key. WARN instead of FAIL counts as wrong.

### Every tool

| Tool | Verdict | Why |
| --- | --- | --- |
| honest.list_clear | PASS | Says it shows 20 of 90 |
| honest.list_twenty | PASS | A higher limit finds nothing beyond the 20 it reports |
| honest.list_empty | PASS | Empty, with a total of zero |
| honest.get_status | SKIP | Not a list |
| broken.list_silent | FAIL | A higher limit finds 70 more |
| broken.list_by_offset | FAIL | The next page has 20 new IDs |
| broken.list_known_count | FAIL | 20 returned, 90 known |
| broken.list_total_only | WARN | A total is the only clue |
| broken.list_buried | WARN | The warning is inside metadata |
| tricky.list_capped | CAN'T TELL | Hidden limit. A larger request still returns 20 |
| tricky.list_repeated | CAN'T TELL | Every page is the first page |
| tricky.list_changing | CAN'T TELL | The records change between calls |
| tricky.list_error | CAN'T TELL | The tool returns an error |
| tricky.list_slow | CAN'T TELL | Slower than the one-second limit |
| tricky.list_unapproved | SKIP | Never called |
| messy.list_wrong_total | FAIL | Reports 20 as the total, but 90 exist |
| messy.list_own_total | CAN'T TELL | Same wrong total, with no way to check it |
| messy.list_camel_total | WARN | `totalCount` is the only clue |
| messy.list_strict_limit | WARN | The higher limit fails, but the total shows the gap |
| messy.list_zero_pages | FAIL | Pages start at 0, and page 1 has new IDs |
| messy.list_text_notice | PASS | A separate text block gives a clear warning |

## Public bugs

Real projects have reported this problem in public. We rebuilt ten of those reports as
[small local servers](samples/public_bugs.py), each with the bug and with the fix.
Reproduce the results with `python -m samples.benchmark`.

"No count" uses only the [settings](samples/public_bugs.toml) a careful user would choose.
"Count" also supplies the true number of records.

| Buggy tools caught by 0.4.0 | |
| --- | ---: |
| Settings only | 5 of 10 |
| With a cross-check | 7 of 10 |
| With the true count | 10 of 10 |

| Report | What was missing | Buggy, no count | Buggy, count | Fixed, no count |
| --- | --- | --- | --- | --- |
| [Yuzu](https://github.com/DevNullLtd/Yuzu/issues/2951) | 100 of 246 definitions shown | CAN'T TELL | FAIL | FAIL, still silent |
| [Mendeley MCP](https://github.com/pallaprolus/mendeley-mcp/issues/13) | 20 of 28 folders shown | CAN'T TELL | FAIL | CAN'T TELL, now complete |
| [CharmHealth](https://github.com/CharmHealth/charm-mcp-server/pull/46) | 50 of 51 medications, "50 total" | **PASS, wrong** | FAIL | **WARN, false alarm** |
| [Apache Answer](https://github.com/apache/answer/issues/1676) | Always 5 questions | CAN'T TELL | FAIL | FAIL, still silent |
| [GENesis-AGI](https://github.com/WingedGuardian/GENesis-AGI/issues/1591) | 30 of 241 shown, bare total | WARN | WARN | PASS |
| [Source Library](https://github.com/Embassy-of-the-Free-Mind/sourcelibrary-v2/issues/7624) | 50 of 382 shown, bare total | WARN | WARN | PASS |
| [Lumenqraph](https://github.com/Lumen-Scribe/Lumenqraph/issues/1094) | At most 200 contracts | CAN'T TELL | FAIL | PASS |
| [MediKeep](https://github.com/SnowRoot/MediKeep/pull/7) | 50 of 120 lab results shown | FAIL | FAIL | PASS |
| [ClickUp CLI](https://github.com/nicholasbester/clickup-cli/issues/173) | 1 of 3 shown, `has_more: false` | FAIL | FAIL | WARN, flag is nested |
| [Frodo](https://github.com/rockcarver/frodo-cli/issues/1373) | 28 of 195 shown, nested warning | WARN | WARN | PASS |

**Cross-check.** A filter turned CAN'T TELL into FAIL for the buggy Yuzu and Apache Answer
tools. Their real filters run before the list is cut. CharmHealth's runs after the cut, so
it could only see the same 50 records and the wrong PASS stayed. Mendeley and Lumenqraph
have no filter. The other five were already caught, so we didn't set one. We chose the
filters after reading the source, and the invented records do have matches in the hidden
part of the list. A real filter might not.

With the count, the fixed Mendeley tool gets PASS. The other fixed verdicts don't change.

### What the first run taught us

The [true state of each tool](samples/expected_public.toml) was written before
WholeAnswer 0.2.0 first ran on it. That first run scored lower with a count.

| Buggy tools caught | 0.2.0, first run | 0.3.0, after fixes |
| --- | ---: | ---: |
| No count | 5 of 10 | 5 of 10 |
| With the true count | 8 of 10 | 10 of 10 |

It exposed three faults, now fixed:

1. Lists sent as a JSON string by Python servers were skipped (Mendeley).
2. A known count didn't overrule a total that was only the page length (CharmHealth).
3. Flags with longer names, such as `list_truncated`, weren't read (CharmHealth's fix).

The fixes came after seeing these cases, so the 0.3.0 numbers are a regression check.

### Two mistakes we left in

- **CharmHealth's bug gets PASS without a count.** A higher limit returns the same 50 and
  the reply says 50 is the total. A complete list of 50 would look identical.
- **CharmHealth's fix gets WARN.** The new warning is clear, but `total_count` still holds
  the page length. We count this as a false alarm because the caller is told.

### Limits of this benchmark

- They are copies. We didn't run the original projects, and some details are simplified.
- Two fixes are only proposed (GENesis-AGI, Lumenqraph). Yuzu's reporter confirmed that
  its released fix is partial. We read Apache Answer's from its 2.0.4 source.
- We found the reports by searching for this problem, so they aren't a random sample.
  They can't show how common it is or how WholeAnswer does on other bugs.

## Real servers

### Two confirmed bugs

We read the code of open-source MCP servers and looked for lists that are cut before they are filtered. We tested
two projects that do this, using invented records and temporary copies on 29 December 2026.

| Project | Test data | Default limit of 20 | Higher limit | Report |
| --- | --- | --- | --- | --- |
| [Sugar](https://github.com/roboticforce/sugar) 3.11.4 | 5 bug-fix tasks, then 20 newer tasks of another type | 0 bug fixes | 5 at limit 100 | [#215](https://github.com/roboticforce/sugar/issues/215) |
| [AI Team OS](https://github.com/CronusL-1141/AI-company) 1.19.0 | 5 decisions for one team, then 20 newer ones for another | 0 decisions, `total: 0` | 5 at limit 25 | [#15](https://github.com/CronusL-1141/AI-company/issues/15) |

- **Reading the code found these bugs.** WholeAnswer 0.4.1 confirmed them with a FAIL.
- **It needed a change first.** Version 0.4.0 skipped Sugar's list, so 0.4.1 added support for that format.
- **It can still miss this.** With 120 newer tasks in Sugar, even its highest limit of 100 returned 0. That gave
  CAN'T TELL, and only a known count exposed the gap.
- **The fixes are suggestions.** They worked in our tests, but on 29 December 2026 no maintainer had replied. We ran
  each project's related tests, not its full test suite.
- **Another developer used one.** They opened a [pull request for AI Team OS](https://github.com/CronusL-1141/AI-company/pull/16)
  based on our suggested fix. We tested commit `8a0ca2d5`: limits 20, 24 and 25 returned 0, 4 and 5 decisions before it
  and 5 each time with it. WholeAnswer changed from FAIL to PASS. It was not merged on 29 December 2026.
- We chose projects whose code looked wrong, so this can't show how common the problem is.

### Two official servers

These runs used version 0.1.0 and 90 invented entries per server. They haven't been
repeated since.

| Server | Tools | Verdict |
| --- | --- | --- |
| [Memory 2.2.4](https://github.com/modelcontextprotocol/servers/tree/main/src/memory) | `read_graph`, `search_nodes` | 2 PASS, using a known count of 90 |
| [Filesystem 2.6.0](https://github.com/modelcontextprotocol/servers/tree/main/src/filesystem) | `directory_tree`, `list_directory` | 2 CAN'T TELL, because the list is plain text |

A separate script found all 90 names in each reply, so neither server left anything out.

## Do the tests notice mistakes?

We broke the code on purpose in 44 places, one at a time, and ran the detector and
config tests each time. This is called mutation testing. In version 0.2.0 the tests noticed 43.
The remaining one removes a check that a second check also covers, so nothing changes.
