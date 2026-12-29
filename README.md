<p align="center">
  <img src="docs/logo.gif" width="560" alt="WholeAnswer logo: small squares arrive one by one until the mark is whole">
</p>

<h1 align="center">WholeAnswer: find MCP tools that leave records out</h1>

<p align="center">
  <b>Don't let your AI agent trust half an answer.</b><br>
  WholeAnswer is a free, open-source command-line tool that tests MCP servers<br>
  for lists that were cut short without saying so.<br>
  It asks again, compares the records and shows you the proof.
</p>

<p align="center">
  <img alt="Python 3.12 or newer" src="https://img.shields.io/badge/python-3.12%2B-006a5f?style=flat-square">
  <img alt="Tests MCP servers" src="https://img.shields.io/badge/tests-MCP%20servers-0e292e?style=flat-square">
  <img alt="No AI model or API key" src="https://img.shields.io/badge/AI%20model%20or%20API%20key-not%20needed-2e7d32?style=flat-square">
  <img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-3a3a3a?style=flat-square">
  <img alt="Status: early release" src="https://img.shields.io/badge/status-early%20release-d69e2e?style=flat-square">
</p>

<p align="center">
  <a href="https://supa019.github.io/WholeAnswer/"><b>Website</b></a> ·
  <a href="#get-wholeanswer"><b>Get WholeAnswer</b></a> ·
  <a href="#is-it-for-you">Is it for you?</a> ·
  <a href="#check-a-server">Check a server</a> ·
  <a href="#how-it-decides">How it decides</a> ·
  <a href="#results">Results</a> ·
  <a href="#compared-with-other-tools">Comparison</a> ·
  <a href="#privacy-and-safety">Privacy</a> ·
  <a href="#questions">Questions</a>
</p>

<p align="center">
  <img src="docs/demo.gif" width="100%" alt="An agent reports 20 open tickets when there are 90. WholeAnswer fails the tool, the reply gets a warning, and the same check passes.">
  <br>
  <sub>The conversation is an illustration. The results come from the included demo, and all the records are invented.</sub>
</p>

## Highlights

<table>
  <tr><td nowrap>🔎 <b>Finds what's missing</b></td><td>It asks for more and compares record IDs, so "20 results" can't pass for all 90.</td></tr>
  <tr><td nowrap>🧾 <b>Shows the proof</b></td><td>Every verdict lists its evidence, in the terminal, in HTML and in JSON.</td></tr>
  <tr><td nowrap>🤝 <b>Admits doubt</b></td><td>When it can't be sure, it says CAN'T TELL. Uncertainty never becomes a pass.</td></tr>
  <tr><td nowrap>🚦 <b>Ready for CI</b></td><td>A FAIL exits with code 1, which can stop a bad change before release.</td></tr>
  <tr><td nowrap>🔒 <b>Private</b></td><td>It runs on your computer. No account, and no tool runs until you approve it.</td></tr>
</table>

## Why it matters

You ask an AI agent for every open ticket. A tool returns 20, so the agent tells you there are 20. The server
has 90 and stopped at the first page without saying so. There is no error, so nobody notices.

This has been reported in real projects. One tool told an agent that a patient with 51 or more medications
[had 50 in total](https://github.com/CharmHealth/charm-mcp-server/pull/46). Another agent saw
[30 of 241 follow-ups](https://github.com/WingedGuardian/GENesis-AGI/issues/1591) and called a tracked item
untracked.

The Model Context Protocol (MCP) is the standard way agents call tools like these. WholeAnswer takes the
agent's place and checks the tools first. **Returning part of a list is fine. Hiding it is the bug.**

## Get WholeAnswer

You need Python 3.12 or newer. Download or clone this repository, open a terminal in its folder and run:

**Windows PowerShell**

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
python -m samples.demo
```

**macOS or Linux**

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m samples.demo
```

The demo tests one tool twice, before and after its fix. The first run gets **FAIL** and the second gets
**PASS**. Open `reports/demo/demo.html` to compare them.

<details>
<summary><b>PowerShell blocks the activation script</b></summary>

Skip that line. Use `.\.venv\Scripts\python.exe` instead of `python`, and
`.\.venv\Scripts\wholeanswer.exe` instead of `wholeanswer`.
</details>

## Is it for you?

| Who | When it helps |
| --- | --- |
| **MCP server authors** | Checking that your list tools admit when there is more |
| **AI agent developers** | Testing a server before your agent relies on it |
| **QA and platform teams** | Catching a hidden cut in CI, with a report to share |

**Look elsewhere if you**

- want a general MCP debugger or a security scanner. See [other tools](#compared-with-other-tools)
- need to test a server on another computer. WholeAnswer only connects to local ones
- have tools that return lists as plain text, or records without IDs. There is nothing to compare

## Features

<table>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/images/terminal.png" width="100%" alt="Terminal showing a FAIL verdict with 70 missing records and a suggested fix"><br>
      <sub><b>Clear verdicts:</b> what was missing and how to fix it.</sub>
    </td>
    <td width="50%" valign="top">
      <img src="docs/images/report.png" width="100%" alt="WholeAnswer HTML report with counts for each verdict and the evidence for a failed tool"><br>
      <sub><b>Reports:</b> one HTML page to open or share, plus JSON.</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/images/fix.png" width="100%" alt="Demo report comparing the same tool before and after its fix"><br>
      <sub><b>Before and after:</b> prove that a fix worked.</sub>
    </td>
    <td width="50%" valign="top">
      <img src="docs/images/config.png" width="100%" alt="Config file with one approved tool and one that is switched off"><br>
      <sub><b>You are in control:</b> every tool starts switched off.</sub>
    </td>
  </tr>
</table>

## Check a server

> [!IMPORTANT]
> Only test servers you trust. Even listing the tools starts the server, and a config file can start programs,
> so review one as you would review code.

**1. List the tools.** This calls none of them. Everything after `--` is the command that starts the server.

```sh
wholeanswer discover -- python -m samples.broken
```

It writes `wholeanswer.toml` with every tool switched off and never overwrites a file. For a server already
running on this computer, use `wholeanswer discover --url http://127.0.0.1:8000/mcp`.

**2. Approve a tool.** Change `approved` to `true` for the one you want to test.

```toml
[tools."list_silent"]
approved = true
items_key = "items"
limit_arg = "limit"
```

**3. Test it.**

```sh
wholeanswer test wholeanswer.toml --report-dir reports/first
```

You should see 1 FAIL, 4 SKIP and 3 calls. The folder holds the same result as HTML and JSON.

<details>
<summary><b>All settings</b></summary>

| Setting | What it does |
| --- | --- |
| `arguments` | Inputs the tool needs, such as `{ state = "open" }`. They stay the same on every call. |
| `items_key`, `id_key` | The field holding the list and the field holding each record's unique ID (`id` by default). |
| `limit_arg`, `larger_limit` | The input that sets the page size, and the bigger value to try (100 by default). A maximum published by the tool is respected. |
| `offset_arg`, `page_arg` or `cursor_arg` | The input that asks for the next page. Choose one, and start from the first page. |
| `expected_count` | The true number of records, if you know it from somewhere else. Count the same inputs and filters, because a wrong count can cause a false FAIL. This is the strongest check. |
| `cross_check` | A filter to try as a second look. See below. |
| `env` | Names of environment variables the server needs, such as `["MY_TOKEN"]`. Values stay in your shell. `discover --env MY_TOKEN` adds this for you. |
| `timeout`, `max_calls` | Seconds per call (5) and calls per tool (2 to 5). |

`env`, `timeout` and `max_calls` go above `[tools]`. The rest go under a tool.

**Server in another Python environment?** `python` means the Python that runs WholeAnswer. Use the full path to
the other environment's Python instead.

**Server command with extra arguments?** They might be private, so they are not saved. Repeat the full command
after `--` when you run `test`.
</details>

<details>
<summary><b>Cross-check a tool that has no limit or pages</b></summary>

Some tools give you no way to ask for more, but a filter can still give them away. If "all questions" returns 5
and "questions about billing" returns one that wasn't among them, the first list was incomplete.

```toml
cross_check = { tag = "billing" }
```

- **Pick a filter that only narrows the list.** If a tool leaves out archived records on purpose, asking for
  archived ones finds "new" records and gives a false FAIL.
- **Finding nothing new proves nothing.** The filter may have missed the hidden records, or the tool may filter
  after cutting the list. It never earns a PASS.
</details>

<details>
<summary><b>Use it in GitHub Actions</b></summary>

Commit a reviewed `wholeanswer.toml` and add these steps to a job that already installs your server.

```yaml
- run: python -m pip install git+https://github.com/supa019/WholeAnswer
- run: wholeanswer test wholeanswer.toml --strict
```

With `--strict`, every approved tool must get PASS. Without it, only a FAIL stops the job, so a server that
crashes or can't be judged still exits with 0. Don't put secrets in `arguments`.
</details>

## How it decides

WholeAnswer makes up to five calls to a tool. It repeats the first one at the end to make sure the data didn't
change during the test. Any of these proves that a list was incomplete:

1. A larger limit returns more IDs and keeps all the original ones.
2. The next page contains an ID that the first page didn't.
3. A filtered request returns an ID that the full list didn't.
4. The reply reports a total larger than the number of records returned.
5. A count you know is larger than the number returned.

| Verdict | Meaning | Exit code |
| --- | --- | ---: |
| ✅ **PASS** | A check found nothing missing, or the reply clearly says the list is partial. | 0 |
| ⚠️ **WARN** | Records are missing and the clue is weak, such as a total with no warning. | 0 |
| ❌ **FAIL** | Records are missing and the reply doesn't say so, or wrongly claims to be complete. | 1 |
| ❔ **CAN'T TELL** | The evidence is missing, unstable or contradictory. | 0 |
| ⏭️ **SKIP** | The tool isn't approved or doesn't return a list. | 0 |

Setup errors exit with 2.

**To fix a tool,** add something like this beside the list.

```json
{ "total": 90, "truncated": true, "warning": "Incomplete list. Showing 20 of 90." }
```

<details>
<summary><b>Details worth knowing</b></summary>

- **A page with exactly 20 records proves nothing by itself.**
- **A tool's own total isn't enough for a PASS.** Some servers report the page length as the total, so a list
  with records also needs a limit, page or known count to back it up.
- **A total that is too small is a finding.** If more IDs turn up, the reply was wrong.
- **A failed extra check doesn't erase other proof.** It is listed in the evidence.
- **Asking for 5 records and getting 5 can still FAIL.** The tool should say there are more.
</details>

## Results

### Two real bugs, reported with tested fixes

We found, reproduced and reported missing-results bugs in two open-source MCP projects. Both had the same cause:
the tool cut the list first and filtered it afterwards, so older matches disappeared.

| Project | We asked for | The tool said | Really there | Report |
| --- | --- | ---: | ---: | --- |
| [Sugar](https://github.com/roboticforce/sugar) 3.11.4 | Bug-fix tasks | 0 | 5 | [#215](https://github.com/roboticforce/sugar/issues/215) |
| [AI Team OS](https://github.com/CronusL-1141/AI-company) 1.19.0 | One team's decisions | 0 | 5 | [#15](https://github.com/CronusL-1141/AI-company/issues/15) |

We found them by reading the code, and WholeAnswer confirmed both. The records were invented and nothing was
deleted: they were only missing from the answer. Each report includes a suggested fix and a test.

**Follow-up:** another developer opened a [pull request for AI Team OS](https://github.com/CronusL-1141/AI-company/pull/16)
using the fix we suggested. We tested it, and the tool returned all 5 decisions. On 29 December 2026 the pull request
and both reports were open and waiting for the maintainers.

### Ten public bugs, rebuilt

<p align="center">
  <img src="docs/images/benchmark.png" width="100%" alt="Ten rebuilt bugs. Basic settings caught 5, a cross-check caught 7 and the true count caught 10.">
</p>

We rebuilt ten public bug reports as small local servers, each with the bug and with its fix.

| Ten buggy tools | Caught | Uncertain | Wrong passes |
| --- | ---: | ---: | ---: |
| Limit and paging settings only | 5 | 4 | 1 |
| With a cross-check | 7 | 2 | 1 |
| With the true count supplied | 10 | 0 | 0 |

**Read these numbers with care.** They are copies we wrote, with invented records, and we didn't run the
original projects. The first run caught 5 with settings only and 8 with a count. It exposed three faults in
WholeAnswer, which we fixed, so the 10 is not an independent score. On the ten fixed tools there was one false
alarm.

<details>
<summary><b>Our own sample tools, and two official servers</b></summary>

| Sample tools | Hidden gaps flagged | Left uncertain | Wrong passes |
| --- | ---: | ---: | ---: |
| 15 with answers written before the detector | 5 of 8 | 3 | 0 |
| 6 added after a code review | 4 of 5 | 1 | 0 |

With version 0.1.0 and invented data, both tools tested from
[Memory 2.2.4](https://github.com/modelcontextprotocol/servers/tree/main/src/memory) passed. Both from
[Filesystem 2.6.0](https://github.com/modelcontextprotocol/servers/tree/main/src/filesystem) got CAN'T TELL
because they return plain text. A separate check found nothing missing in either.
</details>

[See every case, its source and the mistakes we left in](EVALUATION.md).

## Limits

- **A consistent lie looks true.** If a server always caps its list and always reports the capped number as the
  total, only a count you know yourself can expose it.
- **Records need IDs.** Each one needs a unique text or whole-number ID, in structured output or a single block
  of JSON.
- **Warnings are matched by name and wording.** Common field names and English phrases are recognised. An
  unusual one may be missed.
- **One extra page is tried**, not every page.

## Compared with other tools

WholeAnswer does one job: **it finds records that a list tool left out without saying so.** It works well next to
these tools, which do other jobs:

| You want to | Use |
| --- | --- |
| **Find records missing from a list** | **WholeAnswer** |
| Explore a server and call its tools by hand | [MCP Inspector][in] |
| Check that a server follows the MCP protocol | [MCP Conformance][co] |
| Debug a server and test it with AI models | [MCPJam][mj] |
| Check tool descriptions and find lists with no limit | [Master Tester][mt] |
| Catch breaking changes between versions | [Testbench][tb] |

<sub>Based on each project's README on 28 December 2026. None of the five mentioned comparing record IDs to find
missing ones. WholeAnswer is not affiliated with them. If something is wrong, please open an issue.</sub>

[in]: https://github.com/modelcontextprotocol/inspector
[co]: https://github.com/modelcontextprotocol/conformance
[mj]: https://github.com/MCPJam/inspector
[mt]: https://github.com/simplymanas/mcp-master-tester
[tb]: https://github.com/mcp-testbench/mcp-testbench

## Privacy and safety

- **You choose what runs.** A server's own "read-only" label never counts as your approval.
- **Reports leave your data out.** They hold tool names, counts and evidence, never records, IDs or server errors.
- **WholeAnswer sends nothing anywhere else.** The server you test can still use the network and your files, so
  test with data that is safe to use.
- **Only local servers.** Web addresses outside your own computer are refused.

## Questions

<details>
<summary><b>Does it use AI?</b></summary>

No. It uses fixed rules, so the same replies always get the same verdict. You don't need a model or an API key.
</details>

<details>
<summary><b>Why can a partial list pass?</b></summary>

Returning one page at a time is good design. The problem is hiding it. A clear warning lets the agent ask for the
rest.
</details>

<details>
<summary><b>I got CAN'T TELL. What can I do?</b></summary>

Give it another way to check. Set a limit or paging input if the tool has one, add a cross-check, or supply the
true count with `expected_count`.
</details>

<details>
<summary><b>Can it change my data?</b></summary>

It only calls tools you approve, up to five times each. If you approve a tool that changes data, it will change
data, so approve only tools that read.
</details>

<details>
<summary><b>Does it work with servers that aren't written in Python?</b></summary>

It should. It talks to the server through MCP, over stdio or local HTTP. So far it has been run on our Python
samples, two official JavaScript servers and two other open-source Python projects.
</details>

## Status

Version 0.4.1 is an early release, tested with Python 3.12 on Windows and Linux. Reports are welcome.

## Help and development

Found a problem or have an idea? Open an issue with your `wholeanswer --version`, a small invented reply and the
verdict you expected. The package is about 1,000 lines of Python: [how the code works](WALKTHROUGH.md),
[how it was evaluated](EVALUATION.md) and the [changelog](CHANGELOG.md).

```sh
python -m pytest -q
python -m samples.evaluate
python -m samples.benchmark
```

## License

[MIT](LICENSE)
