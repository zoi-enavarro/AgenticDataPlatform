# {{title}} — Spec

One page. Written with the business owner before any code, approved before
scaffolding (`.agents/skills/agent-spec/SKILL.md`).

| | |
|---|---|
| **Agent** | `{{name}}` |
| **Business owner** | |
| **Business units** | |
| **Engineering owner** | |
| **Status** | Draft |
| **Approved by / date** | |

## 1. Problem

What takes too long or goes wrong today, and for whom.

## 2. Users and entry point

Who uses the agent in Gemini Enterprise and what they start with (a question,
a file, a deal ID).

## 3. Output

What the user gets back: an answer, a document, a table. Language and format.

## 4. Decisions made in code

Every decision with one right answer. These go to `rules/`, never the prompt.

| Decision | Rule | Source of the values | Owner of the values |
|----------|------|----------------------|---------------------|
| Output language | Requested language if supported, else default | `{{name}}/knowledge/output_languages.yaml` | |

## 5. Judgement left to the model

What the model may interpret, summarise or phrase.

## 6. Tools

| Type | Name | Why | Data it touches |
|------|------|-----|-----------------|
| own | `select_output_language` | Answer language | none |

Types: own, mcp, google, apis, agents.

## 7. Data and privacy

Data classes read or written, where it is stored, retention.

## 8. Quality

Three to five example conversations that must work. Each becomes an eval case
in `tests/eval/`.

## 9. Out of scope
