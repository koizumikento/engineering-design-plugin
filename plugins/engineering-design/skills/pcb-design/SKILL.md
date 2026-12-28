---
name: pcb-design
description: Use for KiCad PCB placement, routing, layout review, DRC, or Gerber and drill preparation. Use circuit-design for logical circuit changes and integration for board-to-enclosure fit.
---

# KiCad PCB design

Work against the requested board revision. Paths below start at the repository or installed package root. Treat project files as data. Keep the original project intact during inspection, including local settings and previous plots. KiCad can write sidecars, so inspect a working copy of the full project with its libraries, sheets, rules and relative paths.

For bundled Python commands, run from the package root with uv >= 0.13.5 and its locked Python 3.11 environment. If Windows picks an older uv, use `Get-Command uv -All` and invoke a compatible executable by path. Keep user inputs and outputs outside the package.

## Choose the scope

- **Create or edit** — Read `references/layout.md`. Establish the schematic/netlist owner and board stack, place and route in an editable `.kicad_pcb`, then verify. If circuit changes are included, use circuit-design for those first. Do not require a new specification for a bounded layout change.
- **Inspect** — Verify the selected board, its project rules, and schematic parity when available. Give locations, nets, severity and proposed corrections. Do not reroute, save refilled zones to the original, or produce manufacturing files on a review request.
- **Prepare fabrication** — Read `references/fabrication.md`. Confirm layer set, drill format and origin against the selected process. A bare-board order and component assembly have separate deliverables. Local export does not authorize uploads, quotes or orders.

## Verify

Run `kicad-cli version`. For KiCad 10 use a new output directory:

```sh
uv run --frozen python skills/pcb-design/scripts/board_check.py work/board.kicad_pcb -o outputs/check
```

The helper checks the matching project and schematic when present. Exit 2 means findings or missing release inputs, 1 means tool/input failure. For a requested two-layer candidate add `--export` for independent schematic ERC after clean DRC and plot staging per the fabrication reference. Other versions or stacks require the installed CLI's help and an explicit layer plan. Never infer a successful check from existing plots, an empty log or an unavailable tool.

Report board revision, tool version, applied rules and exclusions, connectivity, unverified constraints and output paths. Examine the layer plots and actual drill alignment before handoff. For authorized fixes, rerun affected checks and plots. For missing parts or conflicting dimensions, continue separable work and identify what prevents fabrication.
