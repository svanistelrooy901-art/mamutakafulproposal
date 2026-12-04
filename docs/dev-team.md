# Mamu's AI dev team

Six Claude Code subagents that work together on any software project.

| Agent | Use it when | Edits files? | Model |
|---|---|---|---|
| `researcher` | A decision needs outside facts: vendor, pricing, policy, regulation | No | Sonnet |
| `architect` | Anything bigger than a one-file change, before coding | No | Opus |
| `builder` | Writing the code and its tests | Yes | Opus |
| `reviewer` | After every builder attempt: correctness, security, privacy, governance | No | Opus |
| `tester` | After every builder attempt: tests, mutation check, end to end at 390px | No (tests go in the report; builder commits) | Opus |
| `demo` | Mamu needs to see the change before deciding (screenshots + Malay captions) | Only outside the repo | Sonnet |

Models are set by the `model:` line in each agent file (`opus` / `sonnet` = latest of that family). Mamu's choice (4 Dec 2026): Opus where judgment and code quality matter, Sonnet for research and demos to save usage. Change a model by editing that one line, here first, then sync to other repos.

## How to use

In Claude Code, inside a repo that has this `.claude/agents/` folder, give one instruction such as:

> Use the dev team for this: add a product picker to the proposal page. Architect plans, builder builds, then reviewer and tester check it. Show me the plan before building.

## How the team runs (rules for the main Claude session)

The main session is the lead: it hands work to each agent and passes the handoff blocks along. Subagents cannot call each other.

1. **Researcher** (if outside facts are needed) ends with `FINDINGS`. Anything under "Needs owner" goes to Mamu.
2. **Architect** plans and ends with `HANDOFF → builder`. If "Needs Mamu first" is not "none", stop and ask Mamu before building. Small tasks can skip this.
3. **Builder** builds on a branch and ends with `HANDOFF → reviewer + tester`, stating the base commit (attempt 1 of 3).
4. **Reviewer** (`VERDICT`) and **tester** (`RESULT`) check it.
5. Both Ready / Pass → in this order:
   1. If the tester reported new test files, pass their full text to the builder, who commits them and reruns the checks. A test-only commit does not count as a builder attempt. If the checks then fail, go to step 6 as a normal attempt.
   2. Optionally **demo** (`DEMO` folder, lead turns it into a PDF).
   3. Report to Mamu in a few plain lines: what changed, what was tested, what still needs him.
6. Otherwise → send only "Must fix" and "Blocking" items back to the builder as the next attempt, with any new tester test files for the builder to commit in that attempt.

**Lessons from real use (Proposal Studio, Medikal Bayi chatbot):**
- **Retry limit:** at most 3 builder attempts per task. If attempt 3 still fails, stop and tell Mamu what was tried, what fails, and the options. A new decision from Mamu mid-task starts a new task with a fresh count; say so.
- **Owner decisions vs defaults:** "Mamu decided" in any log, ADR or comment means only what Mamu actually said, with date/time. Everything else goes under "Defaults (not owner decisions)". The reviewer checks this every round.
- **User-facing text:** builders never change bot messages, client documents or page copy unless Mamu approved the exact wording. They flag problems instead.
- **Merge rule:** nothing merges to `main` (or any branch that deploys) without Mamu saying "merge" for that branch. "Proceed" or "ok" is not enough. Only the builder pushes, and only a feature branch when the lead asks. Others never push.
- **Shared folder:** reviewer, tester and demo never switch branches or build in the repo folder; they use a `git archive` export in /tmp and delete it after. The lead never runs two agents that switch branches in the same folder at the same time.
- **Reports:** each agent ends with its block and keeps the rest short and plain (Mamu reads Malay/English). List changed files with paths. Never paste secrets.
- **Repo rules win:** each repo's CLAUDE.md / AGENTS.md (stages, safety gates, governance) beats these defaults when they conflict.

Also stop and ask Mamu whenever a fix would break a repo hard rule, add a paid service or new dependency, or change the plan's goal.

## Safety hooks

`.claude/settings.json` turns on two small Python scripts (standard library only, nothing to install) that Claude Code runs automatically. They stop mistakes by code, not just by instructions.

- **`guard_secrets.py`** (before Write / Edit / MultiEdit / Bash): blocks writing secrets files (`.env`, `.env.*`, `.dev.vars`, `*.pem`, `*.key`, `id_rsa*`, `credentials.json`; `.env.example` / `.sample` / `.template` are fine) and blocks text that looks like a real key: private key blocks, GitHub, AWS, Slack, Brevo, Meta/Threads, Stripe live keys, and `api_key/secret/token/password = "<long value>"`. On `git commit` it scans the staged changes the same way (removing a secrets file is allowed); on `git add` it blocks secrets file names. For `git add ... && git commit` in one command it also checks what the add is about to stage. The message names the rule, never the value. Placeholders such as `mamu0000`, `${{ secrets.X }}` and `process.env.X` pass.
- **`post_edit_check.py`** (after Write / Edit / MultiEdit): syntax check of `.json`, `.py`, and `.js/.mjs/.cjs` (only if `node` is installed). If it fails, Claude sees the error and fixes it.

Both **fail open**: if a hook itself breaks or gets odd input, it allows the action, so a hook bug never stops all work. They are a safety net, not a guarantee; keep following the rules. Known limits: git run via `env`, `sudo`, `bash -c` or a script is not seen; `git commit <paths>` without a prior `git add` is not scanned; the generic rule misses unquoted values (e.g. `SECRET_KEY=...` in shell) and `Bearer ...` headers; a Meta/Threads token directly after `/` or `-` is not caught (so base64 is not flagged), and line-wrapped base64 can rarely be flagged; the add pre-scan stops reading new files after about 50 MB or 6 seconds and then allows the commit.

Run their tests from the repo root: `python3 -m unittest discover -s .claude/hooks -p 'test_*.py'`.

## Using the team in other projects

Claude Code reads agents from the repo it is working in. To use the team in another project (for example `mamutakafulproposal`), copy `.claude/agents/`, `.claude/hooks/`, `.claude/settings.json` and `docs/dev-team.md` into that repo (if that repo already has its own `.claude/settings.json`, merge the `hooks` block instead of overwriting). This copy in `mamuwanos` is the master: update it here first, then copy.

Repos whose own governance keeps `mamuwanos` outside their build (for example a repo whose AGENTS.md says so) do not get copies; follow that repo's rules instead.

On a computer with Claude Code installed, the agent files can also go in `~/.claude/agents/` so they work in every project without copying.

## Later

Business agents (WhatsApp chatbot, follow-up, reports) will live elsewhere in mamuwanOS, separate from this dev team.
