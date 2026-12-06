## Summary
<!-- Briefly describe what changed and why. -->

Closes #<issue-number>

## Harbor & RLVR QA Checklist
- [ ] `python scripts/audit_tasks.py --fix-lf` passes with 0 errors
- [ ] `python -m pytest -v tests/` passes locally
- [ ] GitHub Actions `static-audit` and `docker-null-oracle-gate` checks are green
- [ ] No API keys, `.env` files, or verifier leaks inside `instruction.md` / `Dockerfile`
