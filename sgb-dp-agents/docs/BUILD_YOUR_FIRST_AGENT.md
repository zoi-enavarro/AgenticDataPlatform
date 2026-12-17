---
type: TechnicalConcept
title: "Build Your First Agent"
status: stable
---

# Build your first agent

You build an agent by chatting. Open Claude Code or Antigravity, say what
agent you want, and answer its questions. It runs every command, shows you
the results, and stops for your approval after each phase. You never need a
terminal.

Background on the design: `sgb-dp-platform` architecture documentation and
`docs/architecture/09_agent_factory.md`. How the repo is laid out:
[STRUCTURE.md](STRUCTURE.md).

---

## 1. Before you start

Install **Claude Code** or **Antigravity**. That is the only thing you install
yourself; the tool installs anything else it needs (Git, uv, the Google Cloud
CLI) after asking you.

You need access to the Azure DevOps project `SGBSMIT Agentic Data and AI
Platform` and to the Google Cloud project `ssg-prj-agents-dev`. If you don't
have it, ask the platform team.

## 2. Start the chat

**If you don't have the repo yet**, open the tool in an empty folder and say:

> Clone the sgb-dp-agents repo from Azure DevOps project SGBSMIT Agentic Data
> and AI Platform, then help me build my first agent.

**If you have it**, open the `sgb-dp-agents` folder in the tool and say what
you want, for example:

> I want to build an agent that tells SCM planners which supplier contact to
> escalate to when a delivery is late.

In Claude Code, `/build-agent` does the same.

## 3. What the chat looks like

The tool works through seven phases. Each ends with a word you type when
you're happy. Anything else you type means "change something".

| Phase | The tool | You | You type |
|-------|----------|-----|----------|
| 0 Setup | Checks your laptop and installs what's missing | Sign in when a browser window opens | `YES` |
| 1 Design | Asks what the agent should do, then proposes the whole design in one message | Correct it; name the business owner and the real values for each rule | `CONFIRMED` |
| 2 Build | Creates the branch (asks your department, for `<department>/<name>`) and the agent, writes rules, tools, prompt and tests, checks everything | Read the summary of what it built | `YES` |
| 3 Try | Sends the example questions to your agent and shows you its answers | Say which answers are wrong | `PLAYGROUND_OK` |
| 4 Evaluate | Runs the quality evaluation and fixes failures | Read the result | `EVAL_PASS` |
| 5 Pull request | Drafts the commit and pull request, then commits, pushes and opens it | Give the work item number; approve | `YES` |
| 6 Deploy to dev (optional) | Asks for anything still missing, explains what it will do, deploys to `ssg-prj-agents-dev` and lists the agent in the Gemini Enterprise dev app for your group | Answer its questions; approve | `YES` |

If you stop halfway, open the tool again and say "continue building
`<agent name>`". It finds where you left off.

## 4. What stays with you

- **Signing in.** When the tool needs Google Cloud access, a browser window
  opens and you sign in with your `@sgb-smit.group` account. The tool never
  sees your password.
- **Decisions.** The design, the rule values and every approval are yours.
  The tool proposes; you decide.
- **The platform team.** Some things are not automated yet: the agent's
  service account, network access and your deploy rights. In Phase 6 the
  tool writes the request for you to send. Listing the agent in Gemini
  Enterprise and sharing it with your group is done by the tool.
- **Answers.** Whenever the tool is missing something (a group, a value, a
  link), it asks you in the chat. It never guesses.

## 5. What the tool makes sure of

- Every agent is created from the same template, one agent per branch, named
  `<department>/<agent-name>`. Adding a feature to an agent that already
  shipped uses its own temporary branch, `<department>/<agent-name>/feature-
  <feature-name>`, deleted once its pull request merges to `main`.
- **The model judges, code decides.** Thresholds, approvers and other values
  with one right answer become tested Python rules, never prompt text.
- Nothing goes to a pull request until all checks pass, and nothing is
  deployed until the quality evaluation passes.
- Live agents used by business users are protected; the tool cannot deploy
  over them, and it never deploys to production.

## If something goes wrong

Tell the tool what you see, in your own words. It knows the common problems
and how to fix them.

| More detail | File |
|-------------|------|
| How the repo fits together | [STRUCTURE.md](STRUCTURE.md) |
| The phases and their skills | `.agents/skills/README.md` |
| The rules the tool follows | `AGENTS.md` |
