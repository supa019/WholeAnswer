# Code walkthrough

The package has about 900 lines. Read it in the order of one request.

## Follow one request

1. **[cli.py](wholeanswer/cli.py)** reads the command. `run_checks` connects, lists the
   tools, checks your settings against each approved tool, and then tests them.
2. **[config.py](wholeanswer/config.py)** writes the starter file and validates it later.
   `identity` is a checksum that catches an accidental switch of server. It doesn't
   prove that a server is safe.
3. **[server.py](wholeanswer/server.py)** starts the server as a child process (stdio) or
   connects to one on this computer (HTTP). `catalogue` follows every page of the tool list.
4. **[detector.py](wholeanswer/detector.py)** has the two functions that matter most.
   `check_tool` spends up to five calls: normal, higher limit, next page, cross-check, repeat.
   `decide` turns what came back into a verdict.
5. **[response.py](wholeanswer/response.py)** shrinks each reply to a `Page`: the set of
   IDs, the total, and whether there was a warning. Nothing else is kept.
6. **[report.py](wholeanswer/report.py)** picks the public fields once, in `make_report`.
   The terminal, JSON and HTML outputs all use that same data.

## Design choices

**Why compare IDs instead of counting?** Two pages of 20 could be 40 records or the
same 20 twice. If page one is {A, B} and page two is {B, C}, only C is new.

**Why repeat the first call?** If the data changes during the test, a new ID might be
a new record rather than a hidden one. A different repeat gives CAN'T TELL.

**Why keep "is it incomplete?" separate from "did it say so?"** Returning one page is
fine. Hiding it is the bug.

**Why can new IDs overrule the total?** Seeing 90 IDs is a fact. "total: 20" is only
the server's claim.

**Why doesn't a failed extra check stop the test?** A server may refuse a limit of 100
while its own total already proves the gap. `probe` records the failure and carries on.

**Why are error messages vague?** Real errors can contain tokens or records. Fixed
messages can't leak them.

**Why can a cross-check fail a tool but never pass it?** One new ID proves a gap. No new
IDs could mean the list is complete, or that the filter missed what was hidden.

## Samples

| File | Purpose |
| --- | --- |
| [honest.py](samples/honest.py), [broken.py](samples/broken.py), [tricky.py](samples/tricky.py) | The 15 original tools |
| [messy.py](samples/messy.py) | Six everyday habits found in a later review |
| [data.py](samples/data.py) | 90 invented records |
| [approvals.toml](samples/approvals.toml) | What a user would configure |
| [expected.toml](samples/expected.toml), [expected_added.toml](samples/expected_added.toml) | Answer keys, which the detector never reads |
| [evaluate.py](samples/evaluate.py) | Runs every sample, then opens the keys and counts |
| [public_bugs.py](samples/public_bugs.py), [public_bugs.toml](samples/public_bugs.toml) | Ten public bugs, before and after their fixes, with sources and settings |
| [expected_public.toml](samples/expected_public.toml) | The true state of those lists |
| [benchmark.py](samples/benchmark.py) | Runs the ten bugs and scores the verdicts |
| [demo.py](samples/demo.py), [demo_server.py](samples/demo_server.py) | The before-and-after demo |
| [site.py](samples/site.py) | Copies two reports into the website |

## Tests

| File | Checks |
| --- | --- |
| [test_detector.py](tests/test_detector.py) | Every rule, using small invented replies |
| [test_integration.py](tests/test_integration.py) | All 21 verdicts against live sample servers |
| [test_samples.py](tests/test_samples.py) | That the sample servers behave as described |
| [test_cli.py](tests/test_cli.py) | The installed command, exit codes and moving a config |
| [test_discovery.py](tests/test_discovery.py) | The tool list, settings and environment variables |
| [test_http.py](tests/test_http.py) | A server over local HTTP |
| [test_reports.py](tests/test_reports.py) | Privacy, HTML escaping and the demo |
| [test_benchmark.py](tests/test_benchmark.py) | The published benchmark verdicts, including the misses |
| [test_evaluation.py](tests/test_evaluation.py) | The scoring arithmetic |

## Website

[docs/](docs) is a static GitHub Pages site. After changing the reports, run
`samples.demo`, `samples.evaluate` and `samples.site`, then review the changes.
Everything in that folder is public.
