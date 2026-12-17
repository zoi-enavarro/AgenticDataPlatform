---
type: ArchitectureDecision
title: "ADR-025: Unified docs/ Directory as the Single OKF Knowledge Bundle"
status: stable
---

# ADR-025: Unified docs/ Directory as the Single OKF Knowledge Bundle

## Status
Accepted - 2026-11 (`AB#57242`)

Amends [ADR-007](ADR-007-open-knowledge-format-and-repository-architecture.md) (location of the OKF bundle).

## Deciders
- Nithin Kumara Narayanaswamy Teekaramanaa

## Category
Architecture & Governance / Documentation Standards

## 1. Context

ADR-007 placed the Open Knowledge Format (OKF) bundle in a dedicated `okf/` directory next to `docs/` (arc42 dossier, ADRs, governance runbooks). In practice this created two documentation homes with overlapping content: governance policies existed in both `docs/governance/` and `okf/governance/`, architecture concepts in both `docs/architecture/` and `okf/architecture/`, and authors had to decide case by case where a document belongs. Links crossed between the two trees, and agents traversing `okf/index.md` did not see the arc42 dossier or the ADRs as part of the knowledge graph.

## 2. Decision

1. **One directory, numbered like a handbook.** `docs/` is the single OKF knowledge bundle of `sgb-dp-platform`. The `okf/` directory is removed, and `docs/` is organized into five numbered areas in reading order. Each area answers one question:

   | Folder | Question | Content |
   | :--- | :--- | :--- |
   | `01-overview/` | What is this platform, and what do the terms mean? | Two-pager, glossary |
   | `02-architecture/` | How is it built? | arc42 chapters 01–11; `concepts/` with one technical concept per file |
   | `03-decisions/` | Why did we decide it? | ADRs and their register |
   | `04-governance-operating-model/` | How is it run? | Component cards, playbooks, runbooks (ADR-020) |
   | `05-standards/` | How do we write it? | OKF authoring rules, corporate identity |

   `docs/index.md` (bundle root) and `docs/log.md` stay at the top. The glossary defines every term used in the bundle, including component, checkpoint, playbook, runbook, and agent skill; arc42 chapter 12 points to it. Folders are organized by the question they answer, never by topic (there are no `agents/` or `data/` folders), so every document has exactly one obvious home.
2. **Every document is a concept.** Every `.md` file under `docs/` other than `index.md` and `log.md` carries OKF frontmatter with at least `type` and `title`. Added types:

   | `type` | Used for |
   | :--- | :--- |
   | `ArchitectureDecision` | ADRs in `docs/03-decisions/` |
   | `ArchitectureChapter` | arc42 chapters in `docs/02-architecture/` |
   | `Reference` | Registers, overviews, and the glossary |

   ADR status maps to OKF `status`: Proposed is `draft`, Accepted is `stable`, Superseded or Deprecated is `deprecated`.
3. **Links follow the move.** All links inside this repository are rewritten when files move. Other repositories that link into `docs/` (`sgb-dp-data-modelling` README, `sgb-dp-mcp` `AGENTS.md`) are updated in the same delivery. Because OKF uses the file path as concept ID, the numbered folders are part of each ID; areas are not renumbered later, new areas are appended.
4. **Non-concept material lives outside `docs/`.** Authoring templates move to `.agents/templates/` so they are not parsed as concepts. Images and their editable sources live in an `assets/` folder next to the concept that uses them.
5. **Two sanctioned bundle patterns across SGB repositories.** The bundle location follows what the repository's documentation is for:

   | Pattern | Used in | Bundle root | Content | Maintained by |
   | :--- | :--- | :--- | :--- | :--- |
   | Knowledge-base repository | `sgb-dp-platform` | `docs/` | The documentation itself is the deliverable: architecture, ADRs, governance and operating model, standards | People, reviewed by PR, exported for SGB |
   | Code repository | `sgb-dp-agents` (and any repository that adopts agent knowledge notes) | `.okf/` at the repository root and `agents/<name>/.okf/` per agent | Notes that describe the code: tool and MCP contracts, schemas, flows, eval rules, backlog | Coding agents through the `okf-update` skill, enforced by `agent_check.py` |

   In a code repository, `docs/` keeps human documentation (specs, guides, reports, diagrams) and is not an OKF bundle. Every repository names its bundle root in its `AGENTS.md`, so agents always know where to start. Code repositories link to platform knowledge in `sgb-dp-platform/docs/` instead of copying it.

## 3. Alternatives Considered

### Alternative 1: Keep `docs/` and `okf/` separate (status quo)
- **Rejection Rationale**: Two homes for the same kind of knowledge, duplicated folders, and an incomplete knowledge graph for agents.

### Alternative 2: `docs/` as the bundle in every repository
- **Advantages**: One convention for every repository.
- **Rejection Rationale**: In code repositories the split between `.okf/` (agent-maintained notes that change with every code change) and `docs/` (human documentation with mixed file types) separates two audiences and lifecycles and is enforced by CI. Moving it would cause churn across three repositories without removing any duplication.

### Alternative 3: Move everything into `okf/`
- **Advantages**: Matches the original ADR-007 directory name.
- **Rejection Rationale**: `docs/` is the conventional location for humans and tooling.

### Alternative 4: Unnumbered folders, keeping `docs/adrs/` and `docs/architecture/`
- **Advantages**: No external links change.
- **Rejection Rationale**: Without a reading order, new readers and the Word export have no obvious path through the material. The external links affected are few (two repositories) and are fixed once.

### Alternative 5: One folder per OKF concept type (`concepts/`, `policies/`, `components/`, ...)
- **Advantages**: Folder equals type, easy to filter for agents.
- **Rejection Rationale**: Spreads the governance model over several top-level folders and gives no reading order. Agents filter by the `type` frontmatter field instead.

## 4. Consequences

### Positive
- One place to read and write documentation; agents traverse the complete graph from `docs/index.md`.
- Every document is typed, so agents can filter by concept type.

### Negative
- Open branches that edit files under `okf/` must rebase and move their changes to `docs/`.
- External links to `sgb-dp-platform/okf/...`, `docs/adrs/` and `docs/architecture/` (in `sgb-dp-mcp/AGENTS.md` and the `sgb-dp-data-modelling` README) must be updated.
- Agents moving between repositories meet two bundle patterns; the bundle root named in each `AGENTS.md` mitigates this.

### Neutral
- The migration of all frontmatter to OKF v0.2 (replace `timestamp` with `generated`, frontmatter rules for `index.md` and `log.md`) remains a separate work item, as stated in ADR-020.

## Addendum (2026-12, `AB#57242`): Sanctioned Code-Repo `docs/` OKF v0.2 Bundles
Amends §2.5: `sgb-dp-agents`, `sgb-dp-mcp`, and `sgb-dp-data-modelling` are sanctioned to use unified `docs/` OKF v0.2 bundles (`docs/index.md`, `docs/03-runbooks/`, plus per-agent `fact_sheet.yaml` + `docs/spec.md` in `sgb-dp-agents`, replacing retired `.okf/` under `AB#55203`). `sgb-dp-data-modelling` forbids `.okf/` via CI tests.

## Addendum (2026-12, `AB#57242`): Deterministic Docs & ADR Validation Gate
PRs touching `docs/**` and `docs/03-decisions/**` trigger `$0` deterministic checks for valid OKF YAML frontmatter, complete `.agents/templates/adr-template.md` sections, zero broken relative markdown links (including cross-repo references), superseded-ADR citation consistency, and AI harness byte-budget compliance ([ADR-027](ADR-027-deterministic-gate-parity-and-lean-harness-governance.md)).
