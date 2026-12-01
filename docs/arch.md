# Architecture

## Goal

Upstream Linux kernel CVEs keep accumulating, and every one must be triaged for the
downstream Android kernel. lpexpert has agents decide, for each upstream CVE, whether the
Android GKI kernels built from the configured ACK branches are affected.

## Terms

| Term | Meaning |
| --- | --- |
| Upstream kernel | Linux kernel |
| Downstream kernel | Android Common Kernel (ACK) |
| GKI kernel | Kernel built from an ACK branch; each release (`rN`) has its own tag |

## Pipeline

1. **Collect.** Read CVE announcements from
   [linux-cve-announce](https://lore.kernel.org/linux-cve-announce/). A record carries the
   CVE ID, title, description, introducing version, affected versions, and patch links.
2. **Prepare kernel trees.** Keep a local ACK clone with one git worktree per branch of
   interest, updated on every start.
3. **Analyze.** For each CVE, agents inspect the worktrees and decide per branch whether it
   is affected. The decision is based on the Android arm64 default configuration, that is,
   the configuration GKI uses.

## Building blocks

| Block | Responsibility |
| --- | --- |
| CVE source | Fetch and parse CVE records |
| Kernel trees | Update the ACK clone and its worktrees |
| Analysis | Orchlet flows that fan CVEs out to agents and collect verdicts |
| Results | Store the verdicts |
| Configuration | Config file for everything user-tunable |
| Logging | Rich console output |

- Orchlet orchestrates the agents, through lpexpert's own Claude backend.
- Large data is stored in a database, not in files.

## Decisions

### Claude backend

`ClaudeBackend` lives in lpexpert and drives the local Claude Code CLI headlessly. The CLI
runs the agent loop and provides the tools; lpexpert owns orchestration, configuration, and
results.

The agent's working directory is its whole world. The Claude Code sandbox is part of the
backend, not an option to remember: Bash runs only the configured git commands, writes
nothing outside the working directory, has no network, and neither Bash nor the file tools
read outside the working directories. Worktrees and whatever else an agent needs are placed
under its working directory.

Every agent task gets a timeout, because the CLI retries silently while the API is
unreachable.

### Configuration

One TOML file, `lpexpert.toml`. Unknown keys and wrong types are errors at load time. Each
block adds its table when it is implemented.

## Open questions

Answer these before implementing the matching block:

- **Results.** Verdict schema, the evidence an agent must cite, database engine, and how
  uncertainty is expressed.
- **CVE source.** Which lore endpoint to read, and how to resume incrementally.
