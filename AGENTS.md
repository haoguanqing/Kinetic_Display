# AGENTS.md

## Where things are

- Design and requirements: `doc/Kinetic_Display_Prototype_EN_revised.md` ("the guide"). The English guide is the source of truth. `doc/deprecated/` holds the first drafts; don't edit or rely on them.
- Milestones, their order and status: `doc/implementation_plan.md`. Don't redefine milestones elsewhere. Update its status table when a milestone lands.
- This repo is software only. Hardware assembly, wiring and calibration happen outside it.

## Rules

- Everything runs natively on macOS and Windows: use `pathlib` and UTF-8, run Python through `python -m`, and add no shell scripts or OS-specific code paths.
- Write tests first for engine, limiter, protocol and driver code. Run them with `.venv/bin/python -m pytest` (Windows: `.\.venv\Scripts\python.exe -m pytest`).
- Pin exact versions of direct Python dependencies in `requirements.txt`. Commit `web/package-lock.json`.
- The engine knows nothing about Three.js or the controller. Outputs consume `Frame`s.
- Never choose a serial port automatically. Nothing moves hardware unless the server was started with `--hardware --port <port>`.

## Git workflow

- Commit only on `dev`, never directly on `main`. `dev` is long-lived; don't delete it.
- When work is ready, push `dev` and open a pull request from `dev` into `main`. CI runs on the pull request.
- Merge only after CI passes on macOS and Windows, and always with a merge commit (`gh pr merge --merge`). Squash or rebase merges give `main` new commit IDs, so `dev` and `main` would drift apart.
- After merging, bring `dev` level with `main`: `git fetch origin`, then `git merge --ff-only origin/main` on `dev`, then push `dev`.
- The remote uses the SSH host alias `github-hgq-private`, so `gh` can't work out the repo from it. Pass `--repo haoguanqing/Kinetic_Display` to every `gh` command.
