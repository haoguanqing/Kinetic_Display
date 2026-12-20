# Kinetic Display

Software for a programmable kinetic display: an animation engine, a browser simulator and, later, a USB driver for an eight-actuator prototype. Everything runs natively on macOS and Windows.

- Design guide: [doc/Kinetic_Display_Prototype_EN_revised.md](doc/Kinetic_Display_Prototype_EN_revised.md)
- Milestones and status: [doc/implementation_plan.md](doc/implementation_plan.md)

## Requirements

- Python 3.13 (`.python-version`)
- Node.js 26 LTS (`web/.nvmrc`)

## Python setup and tests

macOS:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pytest
```

Windows (PowerShell):

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest
```

## Web app

From `web/` on either OS (use `npm.cmd` if PowerShell blocks `npm`):

```bash
npm ci
npm run dev
```

`npm run build` type-checks and writes `web/dist`.

## Layout

```text
kinetic/   Python package; engine.py holds the Frame contract, wave effect, phase accumulator and loop
tests/     pytest suite
web/       Vite + TypeScript + Three.js simulator
doc/       design guide and implementation plan (doc/deprecated/ holds the first drafts)
```
