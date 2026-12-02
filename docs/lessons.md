# Lessons

- A test run hung for minutes: the harness had handed the command an open socket as stdin,
  and a probe that read it to the end never returned. Give every subprocess that takes no
  input `stdin=DEVNULL`, and redirect stdin when running tests.
- A validated-looking config loader accepted everything: `TypeAdapter(Annotated[Dataclass,
  ConfigDict(extra="forbid")])` type-checks, but pydantic 2.14 neither applies the config
  to plain dataclasses nor accepts dicts for them in strict mode. A test with a misspelled
  key caught it; `BaseModel` with `model_config` is the form that works.
- A "read-only" Bash allowlist was not read-only: Claude Code matches command prefixes, so
  `git log --output=<file>` wrote files and `git grep --open-files-in-pager=<cmd>` ran
  commands while every rule said read-only. Probe a security property from inside the agent,
  with an attack-shaped command, before relying on it.
- `! <command>` inside a Claude Code session has no TTY, so `sudo` cannot ask for a password
  and nothing happens. Ask for it to be run in a real terminal instead.
- `Import "orchlet" could not be resolved` from the Pyright CLI although `.venv` is
  correct: the CLI resolves imports through `python3` on `PATH`, not through the
  interpreter that launched it. Activate the venv first, or pass `--pythonpath`.
- A git command without a repository runs in whatever directory the process has, which for
  lpexpert is its own checkout: `git remote add origin <url>` meant for a fresh clone went
  to the project's repository and failed only because that one already had an `origin`. A
  test that starts from nothing caught it. Give every git call its repository, through
  `lpexpert.git`.
- A rule that sounds right can be too loose on real data: "a commit of the branch names X,
  so the branch carries X" made a `Fixes:` tag count as a fix, and would have re-run the
  agent for every affected CVE at each start. State a rule by what it must guarantee, then
  write the test for the case where the loose reading breaks that.
- A real run on code Pyright has not passed is a wasted run. It had already reported the
  `UnboundLocalError` (a local named after a module-level function) that killed the first
  four agent tasks. Run the checks before spending agents, not after.
- orchlet compares what a flow or a task receives by fingerprinting it, so a flow may only
  receive data. Handing it the agent definitions aborted the runtime; the definitions are
  built inside the flow from the backend and the settings instead.
- An option that names things narrows. `--cve ID` added the CVE to everything that was open
  instead of analyzing it alone, and queued ten thousand agent runs; it was stopped after
  42 seconds.
- Measure one real agent run before building around it. The first prompt made a CVE in a
  driver the tree does not have take 24 to 27 tool calls, and at that rate the first pass
  was out of reach. Facts that are known before the agent starts are cheaper than any
  instruction to be thorough.
- A rich table cell parses square brackets as markup, and a CVE summary is full of them:
  `[with brackets]` vanished from the report. Hand the cell a `Text`.
- Python's `re` accepts only fixed-width look-behind, also when each alternative has its
  own fixed width; put the alternation in a normal group.
- An agent's effort comes from the user's Claude Code settings, not from the code that runs
  it: the same prompt thought for nine minutes at `xhigh` and three at `medium`, and reached
  a shallower conclusion. Measure a prompt at the effort that will be in force, and name the
  effort with every cost figure.
- SQL in a string is unchecked until it runs: a column named `commit` made every statement
  on its table fail, and neither the type checker nor the linter saw it. The test that
  opens the store did.
- A site can change the shape of what it serves within hours: the GKI release list came as
  JSON in the morning and wrapped in its page later, with the same URL and status. Find the
  data by what marks it, and keep a sample of each shape in a test.
- A walk multiplies a lookup. Where a commit lands was worked out again for every release of
  every CVE, two million queries, with an uncached `git show` at each step; 300 CVEs looked
  instant in a profile and 20,000 crawled for minutes. Profile at the full size before trusting
  a loop, and cache what it asks for again and again.
- `set - dict.keys()` builds a set of every key first. With 110,000 cached spellings that cost
  more than the lookup itself; test membership element by element.
- A module rewritten in one go lost two details a diff would have shown, a table alias and the
  default of `min()`, and the tests caught both. Run them after each rewrite, not after the
  batch.
- `pkill -f` ended the shell that ran it, twice: the pattern was in that shell's own command
  line. Kill by the pid a program has written down.
- Two definitions that both fit make a rating wander between runs. "Reachable by privileged
  code only" sat under none while "only with access an app lacks" sat under low, so one CVE
  came out either way; separate ratings by one question at a time.
- A rule without a directory is the whole disk. `Write` in the allowlist let an agent create
  a file anywhere its user could, on the host: the file tools are not sandboxed, only Bash
  is. Name the directory in the rule (`Write(//<dir>/**)`), and probe each new tool from
  inside the agent before the first real run.
- A script an agent may run is a program it can replace, and a compiler is a program runner
  (`-fplugin`, `-wrapper`, `-specs`). Neither belongs in a sandbox that shares a user with
  the host. Let the agent create files and have the harness act on them.
- A file to poll needs a wait, and the CLI blocks a standalone `sleep` past a few seconds.
  A conversation of turns, each ending in a request, needed nothing the backend did not
  already have.
- A pointer the agent can rewrite is configuration it controls. The `.git` file of a linked
  worktree names the git directory, and the configuration there can make `git diff` run a
  program. Walk the attack through by hand first: it showed what the probes had to aim at,
  and that two layers, the sandbox and the file tools, each refuse `.git`.
- `session=None` handed to orchlet is not "no session": an agent definition then fails with
  "requires a session policy". The default is `FreshSession()`, and a later turn passes
  `FixedSession(id)`.
- Run a hello world through the whole path before building the rest of it. The first exploit,
  a static glibc binary, died at once as an app: the seccomp filter of an app kills it at the
  `rseq` its start calls for. A probe that printed each syscall before making it named the
  one in a single run.
