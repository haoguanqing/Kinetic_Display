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
