# Local fabrication handoff

For a KiCad 10 two-copper-layer board with both masks, both legends, plated or non-plated holes and a matching project/schematic, run in an isolated copy:

```sh
uv run --frozen python skills/pcb-design/scripts/board_check.py work/board.kicad_pcb -o outputs/fab-01 --export
```

After clean DRC and schematic parity, the preset checks KiCad ERC across all sheets. It stops on any reported finding (including warnings or exclusions), missing project or schematic, or incomplete output. The candidate uses Gerber X2, absolute origin and metric Excellon. Inspect both DRC and ERC JSON reports for ignored checks and local rule settings. Do not disable checks to obtain an archive. For different stacks, intentional omissions, accepted waivers or vendor requirements, use a reviewed layer list and the version-specific `kicad-cli pcb export gerbers --help` and `pcb export drill --help`. Record the differences. Include every internal copper layer in stack order.

1. Reopen the fresh plots and drill files together in a Gerber viewer. Compare board bounds, origin, orientation, inner cutouts, slots, drill count, plated vs non-plated features and mask openings to the editable board. Inspect silk clipping and bottom-side text. Verify matching layer functions and drill units. A file inventory cannot establish geometry or fabrication approval.
2. Cross-check vendor capability, stack, finish, tolerances, impedance and any special processes with the agreed revision. For enclosure review export STEP using the same datum and verify component model coverage.
3. After review, package only the requested fresh plots and drills from the candidate folder. Keep reports and source separate. Include Gerber job files only if supported. Supply paste/stencil data, BOM, pick-and-place and rotation/side checks only for the requested assembly scope. Never include stale exports or send files externally without authorization.

[KiCad CLI](https://docs.kicad.org/10.0/en/cli/cli.html)
