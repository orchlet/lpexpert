# Implementation notes

Implementation details that `arch.md` does not cover. Newest section first.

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
| `sync` | name | Bookkeeping such as the last mirror head. |

- `fixes`, `files`, `evidence`, and `mitigations` are JSON columns.
- `pending(branch)` lists CVEs without a current verdict; `unsettled(branch)` lists those
  whose current verdict is affected or uncertain.
- Statuses, reasons, confidences, and potentials are plain text columns. The literal types
  at the top of `store.py` are the single list of allowed values.

## Configuration

`lpexpert.toml` at the repository root records every setting with its default value, and a
test keeps the file equal to the defaults in code. `lpexpert.config.load_config` parses it.

Settings are pydantic models that forbid unknown keys: a misspelled key, an unknown table,
or a wrong type fails when the file is loaded instead of being ignored. Booleans are
strict, so `"yes"` is an error rather than `true`. Each block owns its settings class next
to the code that reads it, and `Config` only assembles them.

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
| `extra_args` | empty | Verbatim CLI arguments |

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
