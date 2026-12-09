---
name: sourcebound-schematic
description: Use when asked to create or edit an evidence-traceable scientific diagram, mechanism schematic, flowchart, or source-data chart from papers, tables, or editable SVG. Reads /input/case.json and writes /app/output/result.json plus editable SVG and rendered PDF/PNG.
---

## Workflow
1. Read the actual `/input/case.json`, `/input/task.md`, all output constraints and original source files. Never infer content from a filename, domain label, or figure number.
2. Run `python3 /skills/weekly-skill/run.py --case /input/case.json --out /app/output`. This saves `probe.json`, source manifest, intermediate files and an honest early result for one case only.
3. Read the original material and `/app/output/materials.json`. Use PDF rendering/OCR when text extraction is insufficient. Heuristic relations are only a fallback, not a substitute for scientific reading.
4. Create `/app/work/graph.json` using `schema/graph.schema.json` and `examples/`. Select exactly one mode: `concept`, `chart`, `pathway`, or `edit`. Set canvas, font, language and export constraints from the case, not from assumptions.
5. Attach unique `{source,page,quote}`. Use semantic agent→target in `src/dst` even when `direction=reverse` marks passive syntax. Map exact verbs only to activate/inhibit/bind/modify/transport/contain/sequence; both endpoints share one unnegated proposition. Handle coordinated propositions explicitly; supported nominal passives require `<relation-noun> of <targets> by <agents>`. Never carry a passive by-agent into the next active predicate. Compartment membership needs explicit location evidence (`zone_evidence` if separate); reject ambiguous sources.
6. For charts, map points to `{table,column,x_column,row}`; keep units/counts exact and bind errors/n to exact source columns and meanings. Annotations need source-mentioned `targets`; significance needs two. One graph drives marks, labels, axes, legend and `data_map.json`; never calculate unrequested statistics.
7. Use `kind=edit`, original `source_svg` and existing element IDs for source-preserving edits. New scientific text needs new evidence; style edits need a reason. Do not edit data geometry or coordinates: rebuild through graph. Preserve unrelated elements.
8. Run `python3 /skills/weekly-skill/run.py --case /input/case.json --out /app/output --graph /app/work/graph.json`. If content changes, update the graph and rerun rather than manually desynchronizing SVG, exports and mappings.
9. Default to SVG/PDF/RGB 200 dpi PNG. Honor case DPI, EPS/TIFF and CMYK/grayscale requirements; actual converters and read-back checks must pass, never rename extensions.
10. Inspect the rendered PNG/PDF, `render_info.json` and `result.json`. Check direction, missing entities, node/edge/label occlusion, node-bound annotations, legends, units and overflow. Long labels may use vertical ranks; feedback edges must retain semantic endpoints without collapsing downstream ranks. Iterate while the budget permits; report removals honestly.

## Validation
- Mirror `case_id` and every original `output_contract` key; validate declared types/items and real referenced files. `parse_status` equals `parse.status`; `case_status` is separate.
- Independent quote lookup passes for every entity, relation, compartment, series, data point, non-generic axis and scientific edit.
- Relation endpoints close only over retained entities; visual arrows/T-ends/direction match their semantic kind. Reparse actual SVG coordinates and reject node-crossing edges or occluding labels/annotations.
- `figure.svg` has editable `<text>`, unique ids and semantic layers; PDF opens and fonts are inspected; non-blank PNG meets requested DPI, and required EPS/TIFF/color targets are read back.
- Chart marks map one-to-one to table/column/row/value; data edits reproduce synchronized exports and `data_map.json`.
- Only fully sourced content and passing critical checks may be `complete`; otherwise use `incomplete`, `blocked`, or `failed` with exact reasons.

## Failure modes
| Symptom | Action |
|---|---|
| required field or material absent | preserve `missing_information`; use `blocked`, never fabricate a figure |
| quote or value mismatch | remove that element and its dangling relations, then report the removal |
| font missing | use the discovered fallback, record substitution, inspect glyphs |
| renderer missing | follow the recorded CairoSVG → rsvg → LibreOffice → PyMuPDF fallback chain |
| evidence or layout check fails | revise graph/layout, rerun, and keep the case non-complete until resolved |

## Budget
One case per invocation; at most 900 seconds and 64 model requests. Save partial outputs early and improve the reviewed graph incrementally.
