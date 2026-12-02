# Implementation notes

Implementation details that `arch.md` does not cover. Newest section first.

## Release history

Planned on 2026-12-02, before the code; the bullets say what is in place, and the numbers
follow once it runs.

- **GKI release lists.** The release list of a kernel series is
  `https://source.android.com/static/docs/core/architecture/kernel/gki-<series>-release-builds.json`
  (`android16-6_12`), a document that names each branch with its releases: the tag, the
  date, the commit, and the number of the build that made the kernel. The series is the
  branch name without its year and month. `lpexpert update` reads the list of every
  configured branch into the table `release` and fails when a tag of the list is not at the
  commit the list names in the clone; the fetch comes first, so a release published since
  the last run is found. A branch the list names without releases has none. The site served
  the list as JSON and, hours later, as the page that shows the JSON in a code block, so
  `lpexpert.gki.read` takes both.
- **Where a commit lands.** `Branch` walks the releases of its branch from the newest to
  the oldest and keeps the set of commits of each: the commits between two releases are a
  short range, so each step is one `git rev-list` over that range. A commit that leaves the
  set at a step is in that release and every newer one. A commit that joins the set means
  the branch lost history, which fails the run.
- **The revision of a verdict.** For a CVE, the first release that has every commit of one
  series' fix is the first fixed release; the release before it is the one the verdict is
  made on. With no fixed release, that is the newest release. The first release being
  fixed means the branch was never affected.
- **`prepare()`.** Every CVE without a verdict is judged on its revision: by the history,
  by a verdict that holds from another revision, or by an agent. A verdict stays while its
  revision and the CVE record are the same; when a new release moves the revision of an
  affected verdict, the old one is the first candidate to hold for the new revision.
- **Worktrees.** The agents of a branch work release by release: the worktree is checked
  out at one revision, everything judged there is assessed, and the worktree moves on.

## Command line

| Command | What it does |
| --- | --- |
| `lpexpert` | Update, then analyze. |
| `lpexpert update` | Mirror the list, fetch the clone, read the release lists, reset the worktrees, index new commits. |
| `lpexpert analyze` | Analyze what is open on each branch: the affected verdicts that lack an LPE assessment first, then the CVEs without a verdict, at most `--limit` per branch. |
| `lpexpert analyze --cve ID` | Analyze only the named CVEs, whatever verdict they have. |
| `lpexpert report` | One line per CVE with a column per branch; `--branch`, `--potential`, `--limit`, `--json`. |
| `lpexpert show ID` | A CVE with each branch's verdict, its evidence, and its LPE assessment. |

- `report` lists the CVEs that are affected or uncertain on the chosen branches, the ones
  with the most LPE potential first and the uncertain ones last. A branch's column shows the
  LPE potential, the reason the branch is not affected, or a dash when it has no verdict yet;
  the last column is the first sentence of the verdict. `show` has the whole of it. `--json`
  prints one object per CVE and branch.
- `-c/--config` names the configuration file and `-v/--verbose` shows every agent task.
- Verdicts, orchlet's warnings, and errors go to stderr; `report` and `show` go to stdout.
- The exit status is 1 when an assessment failed or a source could not be updated. A failed
  assessment leaves its CVE without a verdict, and the next run takes it again.
- git needs the proxy on this machine: `HTTPS_PROXY=http://127.0.0.1:7890 lpexpert`.
- Each run keeps its attempts under `<data_dir>/runs/<id>/`: the prompt, the answer, the
  CLI's result object with its usage, and `events.jsonl`.

### `[analysis]` settings

| Key | Default | Meaning |
| --- | --- | --- |
| `concurrency` | `4` | Agents running at once |
| `attempts` | `3` | Tries per agent task, the first included |
| `timeout` | `900` | Seconds per try |

Each agent spends most of its time waiting on the model, so `concurrency` sets the
throughput. A `git log` over the whole history takes 1.2 GB, which bounds how many agents
one machine can run.

## Analysis

`lpexpert.analysis` decides what each branch needs and runs the agents on it.

### What the history settles

`prepare()` goes through a branch's CVEs that have no verdict, and those with an affected or
uncertain one, newest first. It writes a verdict without an agent when one follows from the
history:

- **A complete fix.** The fix commits of one kernel series form a group, because a fix can
  have several commits and half of it fixes nothing. The branch is fixed when it carries
  every commit of at least one group and no other group is only half here. The branch
  carries a commit when the commit is in its history, or a backport in its history names it
  as its source; a citation, a `Fixes:` tag for instance, does not count.
- **A later introduction.** The branch is not affected when every introduction names a later
  series than its own, no affected file is in the tree, and no commit of the branch carries
  or cites a commit that introduced the bug. Of the 2,406 CVEs introduced after 6.12, this
  settles 790 on android16-6.12-2025-09. For 29 of the rest a commit of the branch cites
  the introduction, and one of them, CVE-2026-98928, turned out affected: ACK had backported
  the code the bug is in.

| Branch | Fixed | Not introduced | Left for an agent |
| --- | --- | --- | --- |
| android16-6.12-2025-09 | 8,553 | 790 | 10,635 |
| android16-6.12-2025-12 | 9,286 | 790 | 9,902 |
| android16-6.12-2026-09 | 11,321 | 788 | 7,869 |
| android17-6.18-2026-09 | 11,959 | 250 | 7,769 |

The first pass takes about 20 seconds per branch, most of it writing the verdicts. Later
runs check only the affected and uncertain verdicts against the history and write nothing
unless a fix has landed.

### Verdicts that hold for another branch

The android16 branches are snapshots of one kernel, so most CVEs have the same code on each.
A verdict an agent made on one branch is written for another when every affected file has
the same blob on both and every configuration symbol the verdict cites has the same value in
both GKI configurations. The verdict has to rest on that alone, and on commits the
announcement lists, which the history treats alike on every branch; an agent often cites
the absent fix commit. A verdict that reasons about any other commit is made anew. The
same code under the same configuration is affected the same way. The verdict records
`agent on <branch>` and keeps the session of the agent that made it; its LPE assessment
comes along.

The configuration matters: `CONFIG_TLS` is a module in android16-6.12-2025-12 and absent from
android16-6.12-2026-09. So an affected verdict, and one that blames the configuration, has
to cite a `config` item, and an answer without one is refused.

### Agents

- A triage agent answers with one JSON object: status, reason, confidence, summary, and
  evidence. `Answer` takes the object even from inside a code fence, pydantic builds a
  `Triage` from it, and a check refuses a verdict that contradicts itself: a reason on an
  affected verdict, no reason on a not affected one, no summary, no evidence, or no `config`
  item where the verdict depends on one. A refused answer is a failed attempt, and orchlet
  hands its error to the agent with the next attempt.
- An affected verdict starts a second agent in a fresh session, which judges the
  reachability from an untrusted app, the primitive the bug gives, and the mitigations in the
  tree, and rates the LPE potential high, medium, low, none, or unknown. An app that cannot
  reach the bug makes the rest moot, so that is the first question and the steps stop at the
  first that settles the rating. Low and none are told apart by what a local attacker with
  more access than an app would gain, not by who can reach the bug.
- Both prompts carry what the agent would otherwise read for: the affected files that are in
  the tree, what the history knows about the listed commits, and the whole GKI configuration,
  21 KB. Nothing is built in a worktree, and the prompt says so.
- What the turns of a branch spent is summed from the CLI's result objects and logged.

### The cost of a verdict

The first prompt asked the agent to check five things in turn. For a CVE in a driver that
the tree does not have, the agent took 24 to 27 tool calls, two to three minutes, and
12,000 to 20,000 output tokens; the 36,000 agent verdicts of a first pass were out of reach
at that rate. The prompt now gives what is known already (which affected files are in the
tree, which listed commits the branch carries or cites, the GKI configuration), orders the
steps so that the first one that can settle the verdict does, and says that a dozen tool
calls are enough.

Measured on 2026-12-01, with the effort of the Claude Code settings, `xhigh`:

| Agent | Typical | Slowest seen |
| --- | --- | --- |
| Triage | 40 seconds, 8 tool calls, 3,000 output tokens | 3 minutes, 17 tool calls, 71,000 |
| LPE assessment | 4 minutes, 20 tool calls, 25,000 output tokens | 13 minutes, 31 tool calls, 65,000 |

An agent spends its time thinking, not in its tools: an assessment is some five rounds of
reading with a minute or three of thought between them. Quoting the configuration did not
shorten a typical CVE; it took the one triage that had hunted for a symbol behind three
`select`s from three minutes to one.

The assessments are the cost of a first pass. How many CVEs turn out affected is not known
yet: the fourteen triaged so far were chosen by hand, and eight are affected. If one in
three is, the four branches need about ten thousand assessments, 700 agent hours; at
`concurrency = 4` that is a week. Each agent is a 200 MB process that mostly waits, so a
larger `concurrency` shortens it in proportion.

The effort is the other lever, and lpexpert leaves it to the CLI: `[claude] extra_args =
["--effort", "medium"]` made one assessment take 3 minutes and 11,500 output tokens instead
of 9.5 minutes and 45,000, and rate it low where `xhigh` rated none, having stopped before
the SELinux class that decides whether an app may open the socket.

At one effort the reasoning holds from run to run while the rating of a borderline CVE may
not: CVE-2026-100015 was rated none four times and low twice, each time because the race
leaks only zeroed headroom and SELinux decides who reaches it. Read the summary of a low or
unknown rating before acting on its label.

### Flow

orchlet runs one flow per invocation. It walks the configured branches in order, calls
`prepare()` for each, and maps an `assess` flow over the work: the triage agent, the verdict
written, then for an affected verdict the LPE agent and its assessment. Members settle
independently; a failed one is logged with its CVE and counted, and the command exits with 1.

A run that stops after the verdict and before the assessment, or an assessment that fails,
leaves an affected verdict without one. The next run takes these first, before any CVE
without a verdict, and runs only the assessment for them.

orchlet fingerprints what a flow or task receives, so a flow gets data only: `Plan` carries
the backend and the settings, and `assess` builds the agent definitions from them.

## Kernel trees

`lpexpert.kernel` keeps the ACK clone and tells what each branch's history holds.

- **Clone.** An empty bare repository at `<data_dir>/ack/common.git` is created and fetched
  with explicit refspecs: the configured branches and their tags. `git clone` would first
  fetch every branch of ACK. Each worktree sits next to it, named after its branch, and an
  update resets it to the tip and removes everything that is not tracked.
- **Commit-graph.** Every update writes one. Without it, walking the history takes about
  25 seconds and 1.2 GB; with it, 8 seconds. The agents' `git log` and `git blame` gain from
  it too. Writing is incremental, and takes under a second when nothing changed.
- **Backport index.** `git log --grep=[0-9a-f]{11,40}` reads only the commits whose message
  names a commit, and each hash of 11 or more digits that is not a plain number is stored
  as written, with the commit that names it. A name is a backport when it has the form
  `(cherry picked from commit X)`, `commit X upstream.`, or `[ Upstream commit X ]`; anything
  else, such as a `Fixes:` tag, only cites the commit. The difference matters: a backport of
  a fix is the fix, a `Fixes:` tag that names it is not. A first index of a branch reads
  about 400,000 commits and takes 45 seconds; later updates read only the new commits, and
  a branch whose tip no longer descends from the indexed one is read whole again.
- **Rows are shared.** The `backport` table has no branch column. Whether a row belongs to
  a branch is decided when it is used, by the set of the branch's commits, so a commit shared
  by branches is stored once and rows of vanished commits do no harm.
- **`Branch`.** Building one costs about 6 seconds: the set of commits (`git rev-list`), the
  files (`git ls-tree`), and the rows whose commit is in that set, bucketed by the first 11
  digits of the named hash. Announcements from 2024 abbreviate hashes, so a lookup first
  expands abbreviations with one `git cat-file --batch-check`, then matches a name by prefix.

`lpexpert.toml` names the branches under `[kernel]`. The first clone of the four branches is
4.6 GB, and each worktree adds 1.7 GB.

## CVE source

`lpexpert.lore` mirrors the list and turns its messages into CVE records.

- **Endpoint.** `https://lore.kernel.org/linux-cve-announce/0` is the archive's git epoch.
  It is the only interface that is both complete and incremental: the Atom feed stops at
  25 entries and does not page; pages, raw messages, and search feeds sit behind a bot
  check; the IMAP port is closed. The mirror is a bare clone, and a sync is one fetch.
- **Layout.** The history is linear and every commit adds one file, `m`, that holds one
  message. New announcements are the commits after the head recorded in the `sync` table.
  One `git cat-file --batch` reads them; loading all 20,000 takes about ten seconds. A
  recorded head that is no longer an ancestor means the archive was rewritten, and
  everything is loaded again.
- **Parsing.** The `email` module handles CRLF line endings and quoted-printable bodies.
  Subjects match `CVE-YYYY-NNNN: <title>` or `REJECTED: CVE-YYYY-NNNN: <title>`; anything
  else, such as the list's test messages, is ignored. Sections are found by their
  underlined headings. Version lines come in three shapes: `Issue introduced in X with
  commit A and fixed in Y with commit B`, `Fixed in Y with commit B`, and `Issue introduced
  in X with commit A`. Announcements from 2024 abbreviate commits to 11 or 12 hex digits,
  so the parser keeps them as written and git resolves them later. A `Severity` section,
  when present, stays part of the description.
- **Network.** From this machine lore serves git at about 13 KB/s directly and about
  2.5 MB/s through the local proxy. git reads the proxy from `http.proxy` or `HTTPS_PROXY`
  as usual.
- `tests/fixtures` holds six real announcements, one per format, and drives the parser
  tests.

`data_dir` (default `data`) is resolved relative to the config file and holds the mirror
in `lore/`.

## Storage

`lpexpert.store` owns the SQLite file, `<data_dir>/lpexpert.db`, and the records kept in
it. A connection is opened per call, so any thread may use the store.

| Table | One row per | Notes |
| --- | --- | --- |
| `cve` | CVE | The latest announcement wins. `digest` is the SHA-256 of that announcement. |
| `verdict` | CVE and branch | Current only while `cve_digest` equals the CVE's `digest`. |
| `lpe` | affected CVE and branch | Dropped whenever its verdict is written again. |
| `backport` | Named commit and a commit that names it | Built from the ACK clone, see *Kernel trees*. |
| `sync` | name | Bookkeeping: the last mirror head, the indexed tip of each branch, the schema version. |

- `fixes`, `files`, `evidence`, and `mitigations` are JSON columns.
- `pending(branch)` lists CVEs without a current verdict; `unsettled(branch)` lists those
  whose current verdict is affected or uncertain.
- Statuses, reasons, confidences, and potentials are plain text columns. The literal types
  at the top of `store.py` are the single list of allowed values.
- The schema version is stored in the file. One written under another version is refused
  rather than misread; there are no migrations, the file is still cheap to rebuild.

## Configuration

`lpexpert.toml` at the repository root records every setting with its default value, and a
test keeps the file equal to the defaults in code. `lpexpert.config.load_config` parses it.

Settings are pydantic models that forbid unknown keys: a misspelled key, an unknown table,
or a wrong type fails when the file is loaded instead of being ignored. Booleans are
strict, so `"yes"` is an error rather than `true`. Each block owns its settings class next
to the code that reads it, and `Config` only assembles them.

| Section | Holds |
| --- | --- |
| `[claude]` | How the agent CLI is called, see the table under *Claude backend*. |
| `[analysis]` | How the agents run, see the table under *Command line*. |
| `[kernel]` | `url` of ACK and the `branches` to triage. |
| `[lore]` | `url` of the archive's git epoch. |

## Claude backend

`lpexpert.claude.ClaudeBackend` is an orchlet `AgentBackend` that drives the local Claude
Code CLI in print mode (`claude -p`). The CLI supplies the agent loop and its built-in
tools, and lpexpert takes no Python dependency for it: the Agent SDK would pull in `mcp`,
and the native CLI is what the user's settings and login already target.

Process handling stays with orchlet. Each turn wraps a `CommandBackend` (prompt on stdin,
output on stdout), which keeps cancellation, the process-group kill, and the attempt
artifacts (`stdout.log`, `launch.json`, ...) in one place.

### Command line

| Flags | Why |
| --- | --- |
| `-p --output-format json` | One result object on stdout. `stream-json` was rejected: it interleaves hundreds of `thinking_tokens` frames per turn. |
| `--session-id <uuid4>` or `--resume <id>` | The backend picks the ID, so a killed process leaves a traceable session. `FixedSession` resumes one, every other attempt starts fresh. |
| `--permission-prompts none --permission-mode <mode>` | Nothing can wait for a person. |
| `--setting-sources user` | The user's settings (login, model) and nothing from the working directory. |
| `--strict-mcp-config` | No MCP servers. |
| `--tools`, `--allowedTools` | The agent's tool surface. |
| `--settings <sandbox>` | Confinement, see below. |
| `--no-session-persistence` | Unless `transcripts` is on: the CLI would keep each session on disk. |
| `extra_args` | Go right after `-p`: `--tools` and `--allowedTools` are variadic and would swallow a positional argument placed after them. |

### Sandbox

The Bash allowlist alone is not confinement. Claude Code matches command prefixes and
cannot see options: with `Bash(git log:*)` allowed, `git log --output=<file>` writes a file
anywhere and `git grep --open-files-in-pager=<cmd>` runs a command. Both were reproduced
before the sandbox was enabled, which is also why `git grep` is not in the default
allowlist.

The backend therefore passes `sandbox.enabled` together with
`permissions.blockReadsOutsideWorkingDirectories`, and builds only after
`claude sandbox status` reports the sandbox effective: the CLI accepts these settings even
where it cannot honour them.

Verified with CLI 2.1.332 and bubblewrap 0.9.0:

| Probe run by the agent | Outcome |
| --- | --- |
| `git log --output=<file>` in `/tmp` or the home directory | `Read-only file system` |
| `git log --output=<file>` in the working directory | Written |
| `curl https://lore.kernel.org/` (allowlisted for the probe) | `deny network-outbound` |
| `head /etc/hostname` (allowlisted for the probe) | Denied |
| Read and Glob outside the working directory | Denied |

What remains is the working directory itself, which stays writable.

On Linux the sandbox needs `bubblewrap` and `socat`. Ubuntu 24.04 additionally needs an
AppArmor profile that grants `bwrap` user namespaces; its other container tools ship with
the same template.

### Results and failures

- The task's text is the CLI's `result` field, handed to orchlet's codec unchanged.
- A turn failed when the exit code is nonzero, `is_error` is set, or stdout holds no result
  object. `subtype` stays `"success"` on API errors and must not decide anything.
  `BackendError` carries stdout, stderr, the exit code, the session ID, and the CLI's error
  text.
- Denied tool calls become `permission_denied` runtime events carrying the tool name and
  input.
- Set a `timeout` on every agent task. While the API is unreachable the CLI retries
  silently, with nothing on stdout or stderr.
- Claude Code keeps each session under its own project directory, subject to its
  `cleanupPeriodDays`.

### `[claude]` settings

| Key | Default | Meaning |
| --- | --- | --- |
| `model` | unset | Passed as `--model`; the CLI default otherwise |
| `tools` | `Read`, `Grep`, `Glob`, `Bash` | Built-in tools the agent gets |
| `permission_mode` | `dontAsk` | Claude Code permission mode |
| `allowed_tools` | read-only git commands | Claude Code allow rules |
| `sandbox` | `true` | Confinement above, including the startup check |
| `transcripts` | `false` | Keep each agent session under `~/.claude/projects`, about 0.5 MB, for `claude --resume <id>` |
| `extra_args` | empty | Verbatim CLI arguments, for instance `--effort medium` or `--bare` |

`--bare` leaves out hooks, plugins, auto-memory, and `CLAUDE.md` discovery, and reads
neither OAuth nor the keychain: it needs `ANTHROPIC_API_KEY` or an `apiKeyHelper`, which
`ANTHROPIC_AUTH_TOKEN` in the user's settings also satisfies.

Settings are pydantic models with unknown keys forbidden, so a misspelled key fails where
the settings are built rather than being ignored.

## Project setup

- Python 3.14 or newer. The virtual environment lives in `.venv` and the package is
  installed editable with pip.
- Packaging: hatchling with a src layout and a `py.typed` marker.
- `orchlet` is not on PyPI, so `pyproject.toml` declares it as a `file://` direct
  reference to its local checkout. If the checkout moves, update the path there and in
  `.pre-commit-config.yaml`.
- Pyright runs in strict mode. The configuration in `pyproject.toml` is also what Pylance
  uses once `.venv` is selected as the interpreter.
- Tests use `unittest` and live in `tests/`.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
pre-commit install

ruff check .
ruff format --check .
pyright --warnings
python -m unittest discover -s tests -v
```

- After changing orchlet, re-run the install command. pip rebuilds it from the checkout.
- Every commit runs `ruff format`, `ruff check`, and `pyright --warnings` through
  pre-commit, each in an isolated environment with pinned versions. Keep the hook
  dependencies aligned with `pyproject.toml`.
