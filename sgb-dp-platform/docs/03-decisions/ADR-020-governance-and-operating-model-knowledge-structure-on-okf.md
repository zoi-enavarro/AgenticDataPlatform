---
type: ArchitectureDecision
title: "ADR-020: Governance & Operating Model Knowledge Structure on OKF v0.2 (Component Cards, Playbooks, Runbooks)"
status: stable
---

# ADR-020: Governance & Operating Model Knowledge Structure on OKF v0.2 (Component Cards, Playbooks, Runbooks)

## Status
Accepted - 2026-11 (`AB#57242`)

## Deciders
- Nithin Kumara Narayanaswamy Teekaramanaa
- Philip Beyer
- Marina Surendra

## Category
Architecture & Governance / Documentation Standards

## 1. Context

The SOW deliverables D1.1 and D1.2 (CoE Governance Charter and Operating Model, AB#55188, AB#55192) require SGB-SMIT to receive a governance and operating model for the Agentic Data and AI Platform. The target picture is the **Governance & Operating Model blueprint** (layers L1 Consumers, L2 Domain Teams, L3 Data & API Products, L4 Platform & Runtime, six mandatory checkpoints, standard release route, cost lane).

The 30 October 2026 governance alignment agreed to:
- keep the scope pragmatic: document the **simplest possible realization** of each in-scope component following Google best practice, with **no future-scope sections**;
- run a **proposal-comment phase** with named SGB stakeholders instead of an open questioning phase;
- keep the mandatory term "governance framework" while framing the content as a practical blueprint.

Constraints and forces:
1. **Many components, one look.** Roughly 25 components are in scope. Without a fixed structure every author writes a differently shaped document.
2. **Humans and agents read the same knowledge.** Per ADR-007 and ADR-015 (skills-first), agents navigate the platform knowledge graph by progressive disclosure. Governance content must be traversable the same way.
3. **SGB has no Google Workspace licence.** Google Docs cannot be the master or the review channel. Markdown is the master; SGB receives a Word (`.docx`) export.
4. **OKF has moved on.** Google published OKF v0.2 on 2026-07-25 (canonical spec: `GoogleCloudPlatform/knowledge-catalog/okf/SPEC.md`). v0.2 adds `status`, `stale_after`, `generated`, `verified` and `sources`, and replaces `timestamp` with `generated.at`. OKF fixes no type taxonomy, keeps links untyped, and the file path is the permanent concept ID. Our `docs/` bundle still declares v0.1.
5. **"Playbook" and "runbook" are not standardized terms.** AWS Well-Architected (OPS07) uses *playbook* for incident investigation and *runbook* for an outcome-defined procedure. Most practitioner sources use *playbook* for the people and decision flow and *runbook* for the technical how. The proposed handover ADR on branch `feat/adr-014-sow-documentation-handover` (AB#55203) already separates deterministic runbooks from decision playbooks.

## 2. Decision

### 2.1 Three concept types in one OKF sub-bundle

The Governance & Operating Model lives in `docs/04-governance-operating-model/` as part of the existing OKF bundle (ADR-025). It uses exactly three concept types:

| `type` | Answers | Content |
| :--- | :--- | :--- |
| `Component` | *What is it and how do we realize it?* | One box of the blueprint: a role, a capability, or a checkpoint. |
| `Playbook` | *Who does what, in which order, and who decides?* | A people process across several components. Each step names the roles (links to component cards) and links to at most one runbook. |
| `Runbook` | *How exactly is this one step executed?* | One technical procedure with exactly one outcome: inputs, steps, verification, rollback. No business decisions. |

Definitions follow the practitioner usage and are compatible with the runbook/playbook split proposed in AB#55203. Playbooks here cover regular operating processes (for example onboarding a new agent), not only incidents.

### 2.2 Paths are organized by concept type, never by blueprint layer

```text
docs/04-governance-operating-model/
├── index.md                    # reading guide, definitions, component map (no frontmatter, OKF §8)
├── components/<slug>.md       # type: Component
├── playbooks/<slug>.md        # type: Playbook
└── runbooks/<slug>.md         # type: Runbook, only for systems sgb-dp-platform operates
```

The file path is the permanent OKF concept ID. The blueprint layers are still a draft and may change, so the layer is stored as frontmatter (`layer`) and the index groups by layer. Renaming a layer then never breaks a link. Component slugs are lowercase kebab-case nouns (`process-owner`, `token-meters`, `checkpoint-identity`). Playbooks and runbooks follow a strict 1-to-1 verb-first naming convention where the frontmatter `title`, `# Heading`, link text, diagram label (`Runbook: <Title>`), and filename (`<slug>.md`, plus the `skill` folder name on runbooks) match 1-to-1 (for example `govern-company-data.md` ↔ `Govern company data`; `update-cloud-identity-group-membership.md` ↔ `Update Cloud Identity group membership`).

Detailed concepts the cards rely on (for example access control, user interaction tracking, the pro-code collaboration model) live in `docs/02-architecture/concepts/`. Component cards link to them instead of repeating their content (for example `checkpoint-access-control` links to `access-control.md`). There is no separate policies folder: a rule that must hold is stated in the card of the component that enforces it.

**Runbooks live with the system they operate.** A runbook is stored in the repository whose system it changes: IAM groups and platform Terraform in `sgb-dp-platform` (`docs/04-governance-operating-model/runbooks/`), agent deployment and evaluation in `sgb-dp-agents` (`.okf/runbooks/`), and so on. Playbooks and component cards always live in `sgb-dp-platform` and link to runbooks across repositories. This keeps a runbook next to the code it executes, so a change to that code and its runbook land in the same pull request.

### 2.3 Frontmatter: OKF v0.2 families plus four extension keys

Every concept uses the OKF v0.2 fields `type`, `title`, `description`, `tags`, `status`, `generated`, `verified`, `sources` and `stale_after`. They map onto the governance process:

| Field | Meaning in this bundle |
| :--- | :--- |
| `status: draft` | In the proposal-comment phase with SGB. |
| `status: stable` | Signed off by SGB. |
| `generated: {by: <id>, at: ...}` | Contributor who authored/committed the change via Pull Request (whether drafted directly or assisted by an AI agent, accountability is bound to the human PR author). |
| `verified: [{by: <id>, at: ...}]` | Sign-off record by the accountable SGB reviewer. |
| `sources` | The Google best-practice references behind section 2 of a component card, cited per claim with inline links. |
| `stale_after` | Next mandatory review date. |

Only four extension keys are allowed (OKF §4 permits producer extensions):

| Key | Values | Used on |
| :--- | :--- | :--- |
| `kind` | `role`, `capability`, `checkpoint` | Component |
| `layer` | `L1-consumers`, `L2-domain-teams`, `L3-data-api-products`, `L4-platform-runtime`, `checkpoints`, `cross-cutting` | Component |
| `owner_role` | Role name as plain text, e.g. `Platform team` | All three |
| `skill` | Repository path or URL of the agent skill that wraps the runbook | Runbook |

Every concept documented in this bundle is in scope; there is no in-scope flag. Open discussions about a component are recorded inside its card, not in frontmatter or the index.

Until the whole `docs/` bundle is migrated to v0.2, these v0.2 fields are valid v0.1 extension keys, so the bundle stays conformant.

### 2.4 Fixed templates

Authors start from the templates in `.agents/templates/governance/` (`component-card.md`, `playbook.md`, `runbook.md`). Templates sit outside `docs/` so they are not parsed as concepts.

Component card body sections, in order: *What it is*, *Google best practice*, *SGB realization (simplest possible today)*, *Responsibilities*, *Evidence*, *Used in*. There is no future-scope section.

### 2.5 Every runbook is wrapped as an agent skill

Each runbook has one outcome, explicit inputs, numbered steps, a verification check and a rollback, and is wrapped by exactly one agent skill (ADR-015). The pairing is mandatory, so every runbook can be executed by a person or by an agent:
- The skill lives with the other skills in `sgb-dp-agents` (ADR-015) and references the runbook as its single source of truth. Runbook content is never duplicated into the skill.
- The runbook records its skill in the `skill` frontmatter key (repository path or URL, marked `(planned)` while the runbook is `status: draft` until the skill PR is merged in `sgb-dp-agents`).
- A runbook is only set to `status: stable` once its skill exists and has been tested against the runbook's verification step.

### 2.6 Word export for SGB

SGB receives one `.docx` per review round, produced with pandoc from the concepts in the order of `docs/04-governance-operating-model/index.md`. Markdown on `main` stays the single source of truth; review comments are merged back by PR.

## 3. Alternatives Considered

### Alternative 1: One monolithic governance document
- **Advantages**: Simplest export; one file to send.
- **Disadvantages**: Hard to review per topic, messy diffs, agents must load everything.
- **Rejection Rationale**: Contradicts the progressive-disclosure principle of ADR-007.

### Alternative 2: Folders per blueprint layer (`l1-consumers/`, `l2-domain-teams/`, ...)
- **Advantages**: Mirrors the blueprint picture one to one.
- **Disadvantages**: The path is the permanent OKF ID; any change to the draft layer model breaks every link and agent reference.
- **Rejection Rationale**: Layer becomes a frontmatter field and an index grouping instead.

### Alternative 3: Playbooks only, no component cards
- **Advantages**: Fewer documents.
- **Disadvantages**: Capabilities without a natural process (lakehouse, logging, token meters, source systems) have no home; coverage of every blueprint box cannot be shown.
- **Rejection Rationale**: SGB sign-off requires visible coverage per component.

### Alternative 4: Google Docs as master
- **Advantages**: Inline commenting.
- **Rejection Rationale**: SGB has no Google Workspace licence.

## 4. Consequences

### Positive
- Every component, playbook and runbook has the same shape, independent of the author.
- Humans and agents navigate the same graph; every runbook can be executed by an agent through its skill.
- SGB sign-off is recorded in the standard OKF `verified` field, per concept.
- Layer changes in the blueprint do not break links.

### Negative
- Authors must keep frontmatter accurate; there is no validator yet.
- One extra step per review round for the `.docx` export and merging comments back.

### Neutral
- Migrating the rest of `docs/` from v0.1 to v0.2 (replace `timestamp`, remove frontmatter from `index.md`/`log.md` beyond `okf_version`) is a separate work item.
- Alignment with the handover framework in AB#55203: handover packages link to runbooks and playbooks in their OKF bundles instead of copying them.

## Addendum (2026-12, `AB#57242`)
- **Cross-references**: §1(5) refers to [ADR-021](ADR-021-sow-documentation-handover-and-operational-playbook-framework.md) (`RB-XX`/`PB-XX`, `AB#55203`); `docs/04-governance-operating-model/index.md` carries OKF frontmatter per [ADR-025](ADR-025-unified-docs-directory-as-single-okf-bundle.md).
- **Code-repo OKF v0.2 bundles (§2.2)**: Sanctions `docs/` OKF v0.2 bundles (`docs/03-runbooks/`, plus per-agent `fact_sheet.yaml`, `docs/spec.md`, `docs/agent-catalog.md`) in `sgb-dp-agents`, `sgb-dp-mcp`, and `sgb-dp-data-modelling`.
