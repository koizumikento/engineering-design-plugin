# Engineering Design Skills Architecture

## Objective

自然言語要望から、traceable requirements、parametric design artifacts、tool-based checks、evidence-backed handoffを一貫して生成する。スキルは専門家の承認、規格本文、試験、製造工程能力を代替しない。

## Design principles

1. `skills/` is the source of truth.
2. `SKILL.md` keeps only core workflow and routing; detailed knowledge lives in focused `references/`.
3. Facts, requirements, design choices, assumptions, and unresolved items remain distinguishable.
4. Every normative requirement connects to an acceptance criterion, verification method, and evidence.
5. Generic rules of thumb never masquerade as standards or component-specific values.
6. Generated artifacts are independently parsed, measured, or inspected when the toolchain allows it.
7. Missing or unsupported integration data remains `NOT_EVALUATED`, not `PASS`.

## End-to-end flow

```text
request / source artifacts
    -> requirements creation/update: spec-writing
    -> model/change/export/inspect: mechanical-cad
    -> logical circuit/ERC, requested schematic/analysis: circuit-design
    -> placement, routing, DRC and fabrication plots: pcb-design
    -> PCB-enclosure interface checks: integration

Use multiple skills only when the requested work crosses these boundaries.
Sufficient supplied requirements allow implementation without spec-writing.
Each route ends with requested artifacts/evidence and explicit unknowns.
```

Concept work may proceed with visible assumptions. Production, safety, compliance, or irreversible work requires resolution of decisions that materially affect the result.

Implementation requests include execution, necessary inspection, in-scope repair,
and affected revalidation. Inspection-only requests end with findings and preserve
inputs; specification-only requests end with the requirements and open decisions.
Read references for the selected route, not the whole reference collection.

## Skill contracts

### `spec-writing`

Input:

- natural-language need
- existing spec/drawing/datasheet/model when present

Output:

- `specs/<project>-spec.md`
- `specs/<project>-integrated-spec.md`

Required structure:

- document maturity and status
- stable requirement/interface IDs
- source or rationale
- units, conditions, tolerances/limits
- assumptions/TBD/TBR with owner and resolution
- verification matrix

For partial updates, preserve existing IDs, unrelated requirements, and approval
history. Changed requirements need their own review; old approval does not carry
forward automatically. Templates are for new specifications.

### `mechanical-cad`

Input:

- approved spec or internal CAD brief
- prose, reference images, and dimensioned technical drawings
- mating-part source geometry/drawings
- manufacturing and output requirements

Outputs:

- SolidCraft .sc or build123d Python for parts and assemblies
- STEP primary neutral geometry
- purpose-specific STL/3MF/DXF/SVG/PNG
- CAD summary JSON

Prefer SolidCraft for new editable designs when available. Respect explicit
engine choices and preserve existing masters. For MCP inspect the active
document, backend, selection and unsaved state before any change. Live edits
require the intended desktop target. For file work the CLI can edit a copy.

Use `skills/mechanical-cad/references/solidcraft.md` for native modeling.
The `skills/mechanical-cad/scripts/solidcraft_check.py` helper evaluates
a saved .sc and exports a fresh STEP for independent build123d reimport.
It checks closed body count, STEP validity, solid count, world bounds and
specified dimensions. Feature, fit and manufacturing checks remain separate.
Use dedicated project directories for MCP access. Installation and permissions
belong to the host configuration.

For build123d generation or independent STEP inspection use the corresponding
commands below. Read-only inspection does not regenerate the model.

```bash
uv run python scripts/cad_runner.py input.py -o outputs/ --report --fail-on-check
uv run python scripts/cad_inspect.py refs outputs/input.step
uv run python scripts/preview_generator.py outputs/input.step -o outputs/ --view iso
```

Shape validity, dimensions, topology, visible geometry, assembly transform, tolerance stack, and process-specific constraints are separate checks. build123d joints resolve source placement; exported STEP is not assumed to preserve a live constraint.

The isometric example is for a simple part; use `--all-views` for assemblies,
hidden or multi-axis features, and repairs per the snapshot-review reference.

`scripts/cad_inspect.py` is the read-only STEP inspection entrypoint. It
provides `refs`, `measure`, `clearance`, `align`, `frame`, and `diff`; JSON is the canonical
output. Occurrence, solid, face, and edge selectors are local to one artifact
and must be rediscovered after topology changes. `cad_expectations` remains the
source-authored stable contract, while selector-based inspection remains a
separate result.

Before implementation, consolidate inputs, source precedence, coordinate
conventions, assumptions, conflicts, and validation targets into an internal
CAD brief. After visible changes, inspect a STEP-derived preview. Visual
findings remain diagnostic until supported by runner expectations or an
independent measurement. Repair the smallest responsible source section and
rerun failed and dependent checks.

### `circuit-design`

Input:

- electrical requirements and interfaces
- exact component sources when part-specific behavior matters

Outputs:

- SKiDL Python as logical design definition
- BOM, SKiDL ERC and design summary
- KiCad 9/10 schematic/project for review and PCB handoff
- optional netlist and simulation evidence

Run the logical runner for source/BOM/ERC work. Add the exporter and independent
checks only for a requested schematic/handoff; analysis uses the SPICE reference.

```bash
uv run python skills/circuit-design/scripts/skidl_runner.py input.py -o outputs/
uv run python skills/circuit-design/scripts/kicad_sch_export.py input.py -o outputs/
kicad-cli sch erc --exit-code-violations --format json -o outputs/reports/project-kicad-erc.json outputs/kicad/project/project.kicad_sch
```

SKiDL 2.3.0 native `generate_schematic()` is the default. `--kicad-version`
selects 9 (default) or 10; source libraries must match. The bounded old exporter
is opt-in with `--backend compatibility` and supports KiCad 9 only. No silent
fallback is allowed. Independent KiCad ERC, connectivity/BOM comparison, and
visual review remain necessary; unavailable checks are `NOT_EVALUATED`.
See `skills/circuit-design/references/kicad-workflow.md`. ERC errors in the logical
runner preserve reports and exit with code 2.

### `pcb-design`

Use the approved schematic, project libraries, board outline, stack, constraints
and component drawings for physical board work. Preserve the editable board,
verify pad mapping, refill zones and check project rules, unconnected items and
schematic parity. Keep original files intact for read-only requests.

```bash
uv run --frozen python skills/pcb-design/scripts/board_check.py work/board.kicad_pcb -o outputs/check
```

The KiCad 10 helper writes a report in a fresh directory. A missing schematic
leaves parity unevaluated. Exit 2 indicates findings or missing export inputs.
Tool or data failure must not produce a candidate. For requested fabrication,
`--export` requires a same-stem project and schematic, no reported findings from DRC, parity or schematic ERC,
two copper layers, both masks and legends, a profile and metric drill hits.
Check the candidate visually, including drill alignment, exclusions and vendor
requirements. Automated checks cannot authorize fabrication.

### `integration`

Input:

- integrated spec and interface table
- PCB/enclosure/component geometry and revisions when available
- acceptance thresholds from requirements

Output:

- `outputs/<project>-integration-report.md`

Text screening:

```bash
uv run python scripts/integration_checker.py specs/project-integrated-spec.md -o outputs/ --json --fail-on-fail
```

The checker accepts decimal millimetres with optional mm suffix, dimensions
separated by x or ×, and comma-separated coordinate pairs. Use separate fields
for tolerances. A one-to-one hole match within tolerance is conditional on
the shared coordinate frame. It checks nominal dimensions, including upper
and lower component clearances. Missing lower-side height is not assumed zero.
Static 3D solid minimum-gap/interference is available through
`scripts/cad_inspect.py clearance` on a common-frame STEP assembly. It uses true
shape distance and volumetric intersection, not reference-point distance. See
`skills/integration/references/geometry-checks.md` and
`examples/pcb-enclosure-clearance/src/clearance_assembly.py`. Dynamic/service
envelopes, worst-case tolerance, thermal, EMC/ESD, vibration, ingress, and compliance
still require additional methods.

## Artifact ownership

| Artifact | Role |
|---|---|
| specification Markdown | requirements/interface baseline |
| SolidCraft .sc | editable native timeline and parameters |
| build123d Python | parametric mechanical definition |
| STEP | neutral mechanical exchange and integration geometry |
| SKiDL Python | logical circuit definition |
| KiCad schematic/project | readable ECAD review and PCB handoff |
| KiCad PCB | editable physical layout and source for fabrication plots |
| STL/3MF/DXF/SVG/PNG | purpose-specific derivatives |
| JSON/CSV/plots/reports | verification evidence with stated scope |

Do not edit two supposed sources of truth independently. If generated KiCad or CAD exchange data becomes the editable master, record the transition and reverse-flow plan.

## Reference policy

- Prefer current official documentation, manufacturer datasheets/models, standards bodies, and approved process guides.
- Record version/revision and retrieval date for unstable sources.
- Do not copy paid standards tables into the repo.
- Label calculations and inferences separately from source facts.
- Cite exact MPN documentation for pinout, footprint, thermal, stability, opening, and mating geometry.

Current source families used by references include build123d 0.12.0 documentation,
SKiDL 2.3.0 documentation, KiCad 9/10 docs, ngspice/PySpice docs, NASA Systems
Engineering Handbook, and JSA/IEC official standards catalogs. Stable web aliases
must be checked against the installed runtime and fixed release sources.

## Plugin packaging

```text
.agents/plugins/marketplace.json
  source.path -> ./plugins/engineering-design

plugins/engineering-design/.codex-plugin/plugin.json
  skills -> ./skills/
```

`skills/` remains the authoring source of truth. Codex installs only the selected
plugin directory into its versioned cache, so the release package must be
self-contained. `scripts/sync_codex_plugin_package.py` copies the skills,
runtime scripts, templates, and Python dependency files into
`plugins/engineering-design/`; generated copies must not be edited directly.

Plugin metadata is presentation/install information only. Operational instructions stay in `skills/*/SKILL.md`; UI metadata stays in `skills/*/agents/openai.yaml`.

## Validation

Each skill also owns `evals/evals.json` with representative and boundary prompts,
observable assertions, and input-file references. The release validator checks
this corpus; actual old/new behavior comparisons follow [skill evaluation](skill-evaluation.md).

During edits, validate changed references, routing metadata, and affected behavior
cases. Run relevant helper entrypoints/tests for changed workflows; rerun failed
and dependent checks after repairs. Do not repeat unaffected validation without
new evidence. Preserve unsupported checks as not evaluated.

Before release, run the complete existing gate:

1. run `uv sync --frozen` and `uv sync --frozen --project pocs/build123d-migration`;
2. run `uv run python scripts/sync_codex_plugin_package.py`;
3. run `uv run python scripts/validate_release.py`;
4. run `uv run python -m unittest discover -s tests`;
5. compile changed Python scripts;
6. execute affected helper entrypoints against representative examples;
7. inspect generated reports/artifacts;
8. review `git diff` for unintended copied workflow logic.

The repository-local release validator is the CI source of truth for all five
skill folders, relative Markdown links, plugin 2.4.0 manifests, marketplace
sources, and exact synchronization of the packaged runtime files. It does not depend
on a local Codex installation. GitHub Actions uses only `contents: read`,
installs the frozen Python 3.11 environment, and runs the same validator and
unit-test suite on pull requests and pushes to `main`.
