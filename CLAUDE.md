# Proposal Studio (Mamu)

Static webapp for AIA PUBLIC Takaful client proposals, served by Cloudflare Pages from `dist/`. See README.md for the file map.

## Working agreement
- Mamu is learning: explain each step in plain words. Casual, direct tone; Malay and English both fine.
- For code work, use the dev team in `.claude/agents/` and follow `docs/dev-team.md` (handoff blocks, max 3 builder attempts, then ask Mamu). Master copy of the team lives in the `mamuwanos` repo.
- Work on a branch. Cloudflare Pages deploys `main` once connected, so merging to `main` puts it live: only Mamu decides that.

## Hard rules
- No backend. Client data is never stored or sent anywhere (only agent settings in localStorage).
- Product facts, rates and panel lists come only from AIA documents Mamu gives. Never invent or "update" figures.
- No promised returns or guaranteed payouts in any wording; projections stay labelled as illustrations.
- Public repo: never commit client data, secrets or tokens.
- Mamu has no Node on his laptop. Anything he must run happens in the cloud. Keep near-zero dependencies; no paid services.

## Build
Edit `src/`, run `python3 build.py`, commit `dist/` with the change.
