# Mamu's AI dev team

Four Claude Code subagents that work together on any software project.

| Agent | Role | Edits code? |
|---|---|---|
| `architect` | Plans the work before coding | No |
| `builder` | Writes the code and its tests | Yes |
| `reviewer` | Checks correctness, security, privacy, simplicity | No |
| `tester` | Runs and adds tests, tries the feature end to end | Tests only |

## How to use

In Claude Code, inside a repo that has this `.claude/agents/` folder, give one instruction such as:

> Use the dev team for this: add a product picker to the proposal page. Architect plans, builder builds, then reviewer and tester check it. Show me the plan before building.

Claude Code hands each part to the right agent and reports back.

## How the team runs (rules for the main Claude session)

The main session is the lead: it hands work to each agent and passes the handoff blocks along. Subagents cannot call each other.

1. **Architect** plans and ends with `HANDOFF → builder`. If it lists anything under "Needs Mamu first", stop and ask Mamu before building. Small tasks can skip this step.
2. **Builder** builds and ends with `HANDOFF → reviewer + tester` (attempt 1 of 3).
3. **Reviewer** and **tester** check it. Each ends with a verdict block.
4. Both say Ready / Pass → report to Mamu in a few lines: what changed, what was tested, what still needs him.
5. Otherwise → send only the "Must fix" and "Failed" items back to the builder as the next attempt.

**Retry limit:** at most 3 builder attempts per task. If attempt 3 still fails review or tests, stop. Tell Mamu what was tried, what still fails, and the options. Never keep looping.

Also stop and ask Mamu at any point when a fix would break a hard rule in the repo's CLAUDE.md, add a paid service or new dependency, or change the plan's goal.

## Using the team in other projects

Claude Code reads agents from the repo it is working in. To use the team in another project (for example `mamutakafulproposal`), copy this `.claude/agents/` folder into that repo. This folder in `mamuwanos` is the master copy: update it here first, then copy.

On a computer with Claude Code installed, the files can also go in `~/.claude/agents/` so they work in every project without copying.

## Later

Business agents (WhatsApp chatbot, follow-up, reports) will live elsewhere in mamuwanOS, separate from this dev team.
