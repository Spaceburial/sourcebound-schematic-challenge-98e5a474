# Attempts — challenge-98e5a474

## Official submissions

| Attempt ID | Package SHA-256 | Status | Evaluator comments |
|---|---|---|---|
| 151985 (first formal call, 1/3 used) | `305af303d58aa8bb8cb124e75fa13b221b175fcf71bf5413baed6e76b9920272` | Final score **72.3333/100**; `outcome=partial`, `scoreIsFinal=true`, `harbor_errors=0` | “Received and graded in full. Solid — refine for a more complete and rigorous solution.” Public record exposes no per-rubric breakdown, `execLog`, or runtime probe. |

Only actual Playground responses will be added here after submission; no result is estimated from local tests.

## Local acceptance before initial release

- 59 adversarial and normal-case assertions passed.
- Real PDF, inline CSV and JSON, chart, pathway and source-preserving SVG edit paths were exercised.
- Clean ZIP extraction produced `complete` reviewed concept and chart examples with actual SVG, PDF and 200 dpi PNG exports.
- Release conversation-record trace: 35 usable events; final Playground `submit --dry-run` succeeded without creating an attempt before formal submission.
- Public repository for this challenge: https://github.com/Spaceburial/sourcebound-schematic-challenge-98e5a474

## Second-version local acceptance (not yet submitted)

- 106 assertions passed: 47 targeted second-version assertions and all 59 original regressions.
- Coordinated objects and passive agents were checked against explicit counterexamples. `src/dst` retain semantic agent/target direction; reverse evidence now requires passive syntax and a supported `by` agent.
- Real 300 dpi CMYK PDF/PNG/EPS/LZW-TIFF and 144 dpi grayscale PDF/PNG/EPS/TIFF exports were read back. PDF content tokens, embedded raster colors and EPS page color resources were inspected rather than trusting extensions.
- Mixed unknown formats, negative DPI, JSON Schema annotations and wrong-color EPS content produce explicit failures or incomplete status. Degraded raster DPI metadata repair was tested without pixel changes.
- A clean copy installed as the official `weekly-skill` path completed chart, reviewed-concept and 300 dpi CMYK publication cases. `result.json` and `graph.json` schema validation passed, all critical checks passed, and the actual CMYK preview was inspected. The clean-output schema check also exposed and fixed the supported row `source`/`evidence` alias mismatch without dropping per-point evidence requirements.
- No second attempt has been created and no second score is known. Two formal submission opportunities remain after attempt 151985.
