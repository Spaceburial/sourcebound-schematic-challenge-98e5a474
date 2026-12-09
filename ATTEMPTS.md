# Attempts — challenge-98e5a474

## Official submissions

| Attempt ID | Package SHA-256 | Status | Evaluator comments |
|---|---|---|---|
| 151985 (first formal call, 1/3 used) | `305af303d58aa8bb8cb124e75fa13b221b175fcf71bf5413baed6e76b9920272` | Final score **72.3333/100**; `outcome=partial`, `scoreIsFinal=true`, `harbor_errors=0` | “Received and graded in full. Solid — refine for a more complete and rigorous solution.” Public record exposes no per-rubric breakdown, `execLog`, or runtime probe. |
| 152159 (second formal call, 2/3 used) | `449cb913919fd1cd1f2a03acc1254c7768b33e8b2cc77fe5985df2cb58c66fba` | Final score **66.6667/100**; `outcome=partial`, `scoreIsFinal=true`, `harbor_errors=0` | “Received and graded in full. Solid — refine for a more complete and rigorous solution.” Score decreased by 5.6666 points from attempt 151985. Public record exposes no per-rubric cause, `execLog`, or runtime probe. |

Only actual Playground responses will be added here after submission; no result is estimated from local tests.

## Local acceptance before initial release

- 59 adversarial and normal-case assertions passed.
- Real PDF, inline CSV and JSON, chart, pathway and source-preserving SVG edit paths were exercised.
- Clean ZIP extraction produced `complete` reviewed concept and chart examples with actual SVG, PDF and 200 dpi PNG exports.
- Release conversation-record trace: 35 usable events; final Playground `submit --dry-run` succeeded without creating an attempt before formal submission.
- Public repository for this challenge: https://github.com/Spaceburial/sourcebound-schematic-challenge-98e5a474

## Second-version local acceptance and submission

- 106 assertions passed: 47 targeted second-version assertions and all 59 original regressions.
- Coordinated objects and passive agents were checked against explicit counterexamples. `src/dst` retain semantic agent/target direction; reverse evidence now requires passive syntax and a supported `by` agent.
- Real 300 dpi CMYK PDF/PNG/EPS/LZW-TIFF and 144 dpi grayscale PDF/PNG/EPS/TIFF exports were read back. PDF content tokens, embedded raster colors and EPS page color resources were inspected rather than trusting extensions.
- Mixed unknown formats, negative DPI, JSON Schema annotations and wrong-color EPS content produce explicit failures or incomplete status. Degraded raster DPI metadata repair was tested without pixel changes.
- A clean copy installed as the official `weekly-skill` path completed chart, reviewed-concept and 300 dpi CMYK publication cases. `result.json` and `graph.json` schema validation passed, all critical checks passed, and the actual CMYK preview was inspected. The clean-output schema check also exposed and fixed the supported row `source`/`evidence` alias mismatch without dropping per-point evidence requirements.
- Attempt 152159 was formally submitted after these checks, using 2/3 available calls. Its final score is 66.6667, as recorded above; its public record does not provide a cause for the decrease. One formal opportunity remains reserved for a separately validated change. The validated ARM retains the pre-submission snapshot of this status note.
- Repository-first order: source commit `56be333d578485894d1cf69d5072b5fa4061a889` was published and anonymously verified before attempt 152159 was created at 2026-12-09T10:34:35Z. Any subsequent formal call must likewise occur only after its intended repository state has been committed and verified.

## Third-version local acceptance before the final attempt

- **175/175 assertions passed**: all 59 original cases, all 47 second-version regressions, and 69 new contract, relation, layout, rendering and source-edit checks.
- Coordinated subjects/objects, plural predicates, relative auxiliary clauses, mixed passive/active propositions and strict nominal passives were checked for both false rejection and false acceptance. Ambiguous automatic subjects with passive by-agent spans are not converted into entities or causal edges.
- Inline JSON row tables have one table ID. Declared contract `required/type/items` and file references are checked; non-chart `source_map` resolves to real `evidence.json`, and `parse_status` mirrors `parse.status` rather than the overall task status.
- A clean `/skills/weekly-skill` installation with 26 files completed six cases: chart, reviewed concept, 300 dpi CMYK publication exports, source-preserving SVG edit, long-label vertical feedback and node annotations. Both normalized graph and result schemas validated for every case; all critical checks passed. Long-label feedback and node-annotation PNGs were also inspected visually.
- Cycle ranking, measured rank/compartment packing, cross-node edge routing, label placement and actual node-bound annotation rendering were separately verified. Unspecified annotation coordinates are omitted rather than emitted as schema-invalid nulls. A valid SVG viewBox restores edit aspect ratio, and explicit group deletion accounts for all descendant ids.
- The controlled-failure fixture was changed to an actually malformed viewBox after valid viewBox repair made its previous malformed-width input recoverable; its assertion remains a controlled-failure assertion. Separate fixtures test valid viewBox recovery and group deletion.
- This candidate has **not** been formally submitted. Its GitHub commit and third trace/ARM must be separately generated and verified. The remaining third formal call is reserved until those steps succeed; no score or runtime outcome is estimated here.
