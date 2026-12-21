# AGENTS.md

## Where things are

- Read the [project brief](doc/project_brief.md) first. The end goal is a wall-mounted physical mirror of a person's silhouette, with local person segmentation. The eight-actuator wave is a prototype.
- For hardware discussions, read the [hardware handoff](doc/hardware_handoff.md). It records the SG90 mechanism question, shopping research and untested tile proposals.
- The English [design guide](doc/Kinetic_Display_Prototype_EN_revised.md) is the source of truth for the current prototype. Its scope exclusions apply to that phase. Don't edit or rely on the first drafts in `doc/deprecated/`.
- The [brainstorm](doc/brainstorm.md) records options and questions. An idea there does not establish a requirement or schedule work.
- Milestones, their order and status: `doc/implementation_plan.md`. Don't redefine milestones elsewhere. Update its status table when a milestone lands.
- This repo is software only. Hardware assembly, wiring and calibration happen outside it.

## Rules

- Everything runs natively on macOS and Windows: use `pathlib` and UTF-8, run Python through `python -m`, and add no shell scripts or OS-specific code paths.
- Write tests first for engine, limiter, protocol and driver code. Run them with `.venv/bin/python -m pytest` (Windows: `.\.venv\Scripts\python.exe -m pytest`). Front-end tests run with `npm test` in `web/`.
- Pin exact versions of direct Python dependencies in `requirements.txt`. Commit `web/package-lock.json`.
- The engine knows nothing about Three.js or the controller. Outputs consume `Frame`s.
- Never choose a serial port automatically. Only these move hardware, each with an explicit `--port <port>`: the server started with `--hardware --port <port>`, and the bring-up tools `python -m kinetic.bench` and `python -m kinetic.jog`. Tests use FakeSerial and never open a real port.

## Git workflow

- Commit only on `dev`, never directly on `main`. `dev` is long-lived; don't delete it.
- When work is ready, push `dev`. The repo owner opens the pull request from `dev` into `main` and merges it; agents don't. CI runs on the pull request.
- Merges happen only after CI passes on macOS and Windows, and always with a merge commit. Squash or rebase merges give `main` new commit IDs, so `dev` and `main` would drift apart.
- After a merge, bring `dev` level with `main` before new work: `git fetch origin`, then `git merge --ff-only origin/main` on `dev`.
- The remote uses the SSH host alias `github-hgq-private`, which belongs to a separate GitHub account. Don't sign `gh` or a browser in to GitHub for this repo.
