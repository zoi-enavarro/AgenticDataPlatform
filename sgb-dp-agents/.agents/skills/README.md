# Skills

Skills teach AI coding tools (Claude Code, Cursor, Antigravity) how we do one
job in this repo. This folder is the source of truth: Antigravity and Cursor
read it directly, and Claude Code reads it through the symlink `.claude/skills`
-> `../.agents/skills`.

## Skills in this repo

| Phase | Skill | Use it to | Gate |
|-------|-------|-----------|------|
| all | [`build-agent`](build-agent/SKILL.md) | Guide a developer through phases 0 to 6 | — |
| 0 | [`setup-check`](setup-check/SKILL.md) | Check tools and credentials with `tasks.py doctor` | `YES` |
| 1 | [`agent-spec`](agent-spec/SKILL.md) | Design interview; writes `docs/spec.md` and `agent.yaml` | `CONFIRMED` |
| 2 | [`scaffold-agent`](scaffold-agent/SKILL.md) | Rules, knowledge, prompt, tests and eval cases from the spec | — |
| 2 | [`add-tool`](add-tool/SKILL.md) | Add one tool: own function, MCP, Google, company API or A2A agent | — |
| 2 | [`okf-update`](okf-update/SKILL.md) | Retired: agent metadata now lives in `fact_sheet.yaml` and `docs/spec.md` | — |
| 2 | [`verify-agent`](verify-agent/SKILL.md) | Run `tasks.py check` and fix each failure | `YES` |
| 3 | [`run-locally`](run-locally/SKILL.md) | Unit tests and the local ADK playground | `PLAYGROUND_OK` |
| 4 | [`evaluate-agent`](evaluate-agent/SKILL.md) | Run `tasks.py eval` against the quality thresholds | `EVAL_PASS` |
| 4 | [`eval-report`](eval-report/SKILL.md) | Zoi-style Word report of an eval run (verdict, scores, every case) | — |
| 5 | [`pr-ready`](pr-ready/SKILL.md) | Final checks and a drafted commit message and PR description | — |
| 5 | [`code-review`](code-review/SKILL.md) | Two-axis autonomous PR review (`standards_reviewer` + `spec_reviewer`) and domain rules (`custom/rules.md`) | `CLEAR_PASS` |
| 6 | [`deploy-agent`](deploy-agent/SKILL.md) | Deploy to `ssg-prj-agents-dev` and publish in the Gemini Enterprise dev app | `YES` |
| any | [`agent-registry`](agent-registry/SKILL.md) | Inspect and explain agents, A2A cards, and MCP servers in Google Cloud Agent Registry (`ssg-prj-agents-dev` & `ssg-prj-agents-prod`) | — |
| any | [`troubleshooting`](troubleshooting/SKILL.md) | Fix an error before retrying | — |
| any | [`capture-pattern`](capture-pattern/SKILL.md) | Promote a tool integration that just proved out into the shared `add-tool` reference | — |

Root `AGENTS.md` tells the coding tool to start `build-agent` whenever someone
wants an agent, so developers only need to say what they want.

## Adding or changing a skill

1. Create or edit `.agents/skills/<skill-name>/SKILL.md`. It must start with
   frontmatter containing `name: <skill-name>` and a `description` that says
   when the skill should be used.
2. Check it:

       uv run tasks.py check-skills

There is nothing to sync: `.claude/skills` is a symlink to this folder. CI runs
`check-skills` and fails if a skill is malformed or if `.claude/skills` stops
being that symlink.

## Writing a skill

Use the same headings in every skill: **When to use**, **Steps**, **Check**,
**Done**, **Never**. Keep `SKILL.md` short, and put long reference material in
extra files inside the skill folder that `SKILL.md` points to.

When one skill builds on another, point to the other skill by its path, for
example "follow `.agents/skills/okf-update/SKILL.md`", so every tool can find
it.

Nesting goes one level deep only: a parent skill such as `build-agent` calls
others, and the skills it calls do not call further skills. Every step is a
command to run or a file to edit, not advice.
