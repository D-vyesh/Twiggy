## Summary
<!-- Briefly describe what changes are being promoted from staging to main -->

## Pre-Merge Verification (`staging` -> `main`)
- [ ] `backend-ci` and `frontend-ci` GitHub Actions checks are green
- [ ] Staging / preview deployment is live and verified with zero console or server errors
- [ ] `/health` returns `status: "ok"` with expected restaurant (`120`) and dish (`3000`) counts
- [ ] End-to-end smoke check passed (core UI / API / `/mcp` changes)
- [ ] No secrets (`.env`, API keys, tokens) or local-only files are included in the diff
- [ ] `frontend/vercel.json` and backend env configs do not mix staging URLs into production

> **Merge reminder:** Use **Create a merge commit** (not squash-merge) when merging `staging` into `main`.
