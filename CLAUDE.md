@AGENTS.md

## Checks before saying a change is done

- Check (must pass; show the command and its output): `bash scripts/check.sh`
- Test quality: `bash scripts/test-guard.sh` (flags weakened tests, and new mocks to look at by hand)
- If a test, fixture or the check looks wrong, stop, write it up in `TEST_ISSUES.md` and ask. Never edit, skip or delete one to get a pass.
- Work with several pieces is listed in `docs/STATUS.md`.
