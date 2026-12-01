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

- Orchlet orchestrates the agents. The agent is Claude for now.
- Large data is stored in a database, not in files.

## Open questions

Answer these before implementing the matching block:

- **Claude backend.** Orchlet ships only `CodexBackend` and `CommandBackend`. Claude needs
  an `AgentBackend` subclass or the Claude CLI behind `CommandBackend`; decide where it
  lives.
- **Configuration.** File format, and the configurable items (branches, kernel checkout
  location, concurrency, ...).
- **Results.** Verdict schema, the evidence an agent must cite, database engine, and how
  uncertainty is expressed.
- **CVE source.** Which lore endpoint to read, and how to resume incrementally.
