#!/usr/bin/env python3
"""Generate one source-bound editable figure and its evidence/verification record."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
sys.dont_write_bytecode = True
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
GENERATED_FILENAMES = ("result.json", "probe.json", "materials.json", "brief.json", "graph.json", "render_info.json", "entities.json", "relations.json", "evidence.json", "data_map.json", "annotation_check.json", "figure.svg", "figure.pdf", "figure.png", "figure.eps", "figure.tiff", "figure.tif")
_ACTIVE: dict[str, Any] = {}
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from lib.caseio import dump_json, load_case, materials_manifest, read_json
from lib.edits import apply_source_edit
from lib.evidence import resolve_evidence
from lib.export import export_figure
from lib.fonts import FontManager, needs_cjk
from lib.graph import _cell, _find_record, _same_value, build_graph, raw_graph_from_case
from lib.svg import render_figure
from lib.verify import annotation_checks, critical_pass, verify_exports, verify_svg
from probe import probe_environment


def missing(field: str, reason: str) -> dict[str, str]:
    return {"field": field, "reason": reason}


def base_result(bundle: dict[str, Any]) -> dict[str, Any]:
    return {
        "case_id": bundle["case_id"],
        "parse": bundle["parse"],
        "case_status": "blocked" if bundle["parse"]["status"] == "failed" else "incomplete",
        "artifact": {"editable_source": missing("artifact.editable_source", "figure has not been generated"), "exports": [], "preview": missing("artifact.preview", "rendered preview has not been generated")},
        "evidence": [],
        "sources": [],
        "verification": [],
        "change_log": [],
        "missing_information": list(bundle["missing_information"]),
        "uncertainty": [],
        "summary": "Input parsed; source-valid figure generation is pending.",
    }


def source_manifest(bundle: dict[str, Any]) -> list[dict[str, Any]]:
    return [{"id": source.get("id"), "name": source.get("name"), "kind": source.get("kind"), "version": source.get("version"), "sha256": source.get("sha256"), "origin": source.get("origin"), "page_count": len(source.get("pages", []))} for source in bundle.get("sources", [])]


def requested_font(bundle: dict[str, Any], raw: dict[str, Any] | None) -> str:
    case = bundle.get("case", {})
    export = case.get("export") if isinstance(case.get("export"), dict) else {}
    constraints = case.get("constraints") if isinstance(case.get("constraints"), dict) else {}
    for container in (raw or {}, export, constraints, case):
        for key in ("font_family", "font", "typeface"):
            if isinstance(container.get(key), str) and container[key].strip():
                return container[key].strip()
    return "DejaVu Sans"


def requested_exports(bundle: dict[str, Any], raw: dict[str, Any] | None) -> tuple[dict[str, Any], list[dict[str, str]]]:
    graph = raw or {}
    case = bundle.get("case", {})
    output = case.get("output") if isinstance(case.get("output"), dict) else {}
    contract = bundle.get("contract") if isinstance(bundle.get("contract"), dict) else None
    contract_exports = None
    if contract:
        candidate = contract.get("export", contract.get("constraints"))
        if isinstance(candidate, dict):
            contract_exports = candidate
        else:
            literal_keys = {"png_dpi", "raster_dpi", "resolution_dpi", "formats", "file_formats", "required_formats", "color_space", "colour_space", "color_mode", "colour_mode"}
            contract_exports = {key: contract[key] for key in literal_keys if key in contract and not isinstance(contract[key], (dict, list))} or None
    containers = [graph.get("export"), graph.get("constraints"), case.get("constraints"), case.get("export"), output.get("export"), contract_exports]
    dpi_values: list[Any] = []
    format_values: list[Any] = []
    color_values: list[Any] = []

    def visit(value: Any, depth: int = 0) -> None:
        if depth > 6 or not isinstance(value, dict):
            return
        schema_keys = {"properties", "$schema", "items", "required", "enum", "minimum", "maximum", "minItems", "maxItems", "fields"}
        if schema_keys & set(value) or value.get("type") in {"object", "array", "string", "integer", "number", "boolean", "null"}:
            return
        for key, item in value.items():
            normalized = str(key).casefold().replace("-", "_")
            if normalized == "properties":
                continue
            if normalized in ("dpi", "png_dpi", "raster_dpi", "resolution_dpi"):
                dpi_values.append(item)
            elif normalized in ("format", "formats", "export_format", "export_formats", "file_formats", "required_formats", "exports", "extensions"):
                format_values.append(item)
            elif normalized in ("color_space", "colour_space", "color_mode", "colour_mode"):
                color_values.append(item)
            if isinstance(item, dict):
                visit(item, depth + 1)
            elif isinstance(item, list):
                for child in item:
                    visit(child, depth + 1)

    for container in containers:
        visit(container)
    issues: list[dict[str, str]] = []
    png_dpi = 200
    if dpi_values:
        raw_dpi = dpi_values[-1]
        try:
            matched = re.search(r"[+-]?\d+(?:\.\d+)?", str(raw_dpi))
            numeric = float(matched.group()) if matched else float("nan")
            if not numeric.is_integer() or not 72 <= numeric <= 1200:
                raise ValueError
            png_dpi = int(numeric)
        except (ValueError, TypeError):
            issues.append({"field": "export.png_dpi", "reason": f"Requested DPI must be an integer from 72 to 1200; received {raw_dpi!r}"})
    required_formats = {"svg", "pdf", "png"}
    for value in format_values:
        for leaf in value if isinstance(value, list) else [value]:
            text = str(leaf)
            pattern = r"(?i)(?<![a-z])(svg|pdf|png|eps|tiff|tif)(?![a-z])"
            found = re.findall(pattern, text)
            remainder = re.sub(pattern, " ", text)
            wrappers = {"dpi", "rgb", "cmyk", "gray", "grey", "grayscale", "greyscale", "at", "and", "or", "with", "file", "files", "figure", "format", "formats", "export", "exports", "output", "outputs", "resolution", "preview", "image", "application", "raster", "vector"}
            unsupported = sorted({word for word in re.findall(r"[A-Za-z][A-Za-z0-9_.-]*", remainder) if word.casefold() not in wrappers})
            if unsupported or (not found and text.strip()):
                issues.append({"field": "export.formats", "reason": f"Unsupported requested export format in {text[:200]!r}: {', '.join(unsupported) or 'no supported target'}"})
            for item in found:
                required_formats.add("tiff" if item.casefold() == "tif" else item.casefold())
    color_space = "rgb"
    if color_values:
        requested = str(color_values[-1]).strip().casefold()
        aliases = {"rgb": "rgb", "srgb": "rgb", "devicergb": "rgb", "cmyk": "cmyk", "devicecmyk": "cmyk", "gray": "grayscale", "grey": "grayscale", "greyscale": "grayscale", "grayscale": "grayscale", "devicegray": "grayscale", "devicegrey": "grayscale"}
        if requested not in aliases:
            issues.append({"field": "export.color_space", "reason": f"Unsupported color space {requested!r}; supported targets are rgb, grayscale and cmyk"})
            color_space = requested or "unknown"
        else:
            color_space = aliases[requested]
    return {"png_dpi": png_dpi, "formats": sorted(required_formats), "color_space": color_space}, issues


def _schema_violations(value: Any, schema: Any, path: str, root_schema: dict[str, Any], depth: int = 0) -> list[str]:
    if depth > 8 or not isinstance(schema, dict):
        return []
    reference = schema.get("$ref")
    if isinstance(reference, str) and reference.startswith("#/"):
        target: Any = root_schema
        for token in reference[2:].split("/"):
            if not isinstance(target, dict):
                return []
            target = target.get(token.replace("~1", "/").replace("~0", "~"))
        return _schema_violations(value, target, path, root_schema, depth + 1)
    expected = schema.get("type")
    types = expected if isinstance(expected, list) else [expected] if isinstance(expected, str) else []
    python_types = {"object": dict, "array": list, "string": str, "number": (int, float), "integer": int, "boolean": bool, "null": type(None)}
    if types and not any(kind in python_types and isinstance(value, python_types[kind]) and (kind not in ("integer", "number") or not isinstance(value, bool)) for kind in types):
        return [f"{path}: expected {expected!r}, got {type(value).__name__}"]
    if "enum" in schema and value not in schema["enum"]:
        return [f"{path}: value is outside the declared enum"]
    for constraint in ("allOf",):
        for branch in schema.get(constraint, []):
            failure = _schema_violations(value, branch, path, root_schema, depth + 1)
            if failure:
                return failure
    for constraint in ("anyOf", "oneOf"):
        branches = schema.get(constraint, [])
        if branches and not any(not _schema_violations(value, branch, path, root_schema, depth + 1) for branch in branches):
            return [f"{path}: no {constraint} branch matches"]
    if isinstance(value, str):
        if "minLength" in schema and len(value) < schema["minLength"] or "maxLength" in schema and len(value) > schema["maxLength"]:
            return [f"{path}: string length is outside declared bounds"]
        if schema.get("pattern") and not re.search(schema["pattern"], value):
            return [f"{path}: string does not match the declared pattern"]
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"] or "maximum" in schema and value > schema["maximum"]:
            return [f"{path}: number is outside declared bounds"]
    if isinstance(value, dict):
        for field in schema.get("required", []):
            if field not in value:
                return [f"{path}: required property {field!r} is missing"]
        for key, subschema in (schema.get("properties") or {}).items():
            if key in value:
                violations = _schema_violations(value[key], subschema, f"{path}.{key}", root_schema, depth + 1)
                if violations:
                    return violations
    if isinstance(value, list):
        if "minItems" in schema and len(value) < schema["minItems"] or "maxItems" in schema and len(value) > schema["maxItems"]:
            return [f"{path}: array length is outside declared bounds"]
        if schema.get("items"):
            for index, item in enumerate(value):
                violations = _schema_violations(item, schema["items"], f"{path}[{index}]", root_schema, depth + 1)
                if violations:
                    return violations
    return []


def validate_result_contract(result: dict[str, Any], bundle: dict[str, Any], out: Path) -> list[dict[str, str]]:
    contract = bundle.get("contract")
    problems: list[str] = []
    if isinstance(contract, dict):
        if "properties" in contract:
            schema = contract
        elif "fields" in contract and isinstance(contract["fields"], (dict, list)):
            fields = contract["fields"]
            schema = {"type": "object", "required": fields if isinstance(fields, list) else list(fields), "properties": fields if isinstance(fields, dict) else {}}
        else:
            schema = {"type": "object", "required": list(contract), "properties": contract}
        problems.extend(_schema_violations(result, schema, "output_contract", schema))
    file_fields = {"editable_source", "editable_file", "source_file", "source_svg", "svg", "eps", "tiff", "tif", "exports", "export_files", "rendered_exports", "pdf", "png", "preview", "rendered_preview", "preview_png", "source_map", "data_map", "graph", "editable_graph", "render_info", "entities", "entity_table", "relations", "relation_table", "brief", "materials", "annotation_check", "probe", "result", "result_file"}
    for field in bundle.get("contract_fields", []):
        key = field.strip().casefold().replace("-", "_").replace(" ", "_")
        if key not in file_fields and "export" not in key:
            continue
        values = result.get(field) if isinstance(result.get(field), list) else [result.get(field)]
        for value in values:
            if not isinstance(value, str):
                problems.append(f"output_contract.{field}: missing nonempty file reference")
                continue
            path = Path(value)
            if path.is_absolute() or path.name != value or not (out / value).is_file() or (out / value).stat().st_size == 0:
                problems.append(f"output_contract.{field}: referenced file is absent, empty or outside the output directory: {value}")
    return [{"field": "output_contract.content", "reason": problem} for problem in problems]


def normalize_workorder(value: str | None) -> str | None:
    mapping = {"schematic": "concept", "concept": "concept", "chart": "chart", "pathway": "pathway", "edit": "edit", "source_value_chart": "chart", "biological_mechanism_pathway": "pathway", "editable_relationship_schematic": None}
    return mapping.get(value, value) if value else None


def supplied_graph_path(path_value: str, bundle: dict[str, Any]) -> Path:
    path = Path(path_value)
    if path.is_absolute():
        return path
    existing = path.resolve()
    return existing if existing.is_file() else (Path(bundle["case_dir"]) / path).resolve()


def read_supplied_graph(path_value: str | None, bundle: dict[str, Any]) -> tuple[dict[str, Any] | None, list[dict[str, str]]]:
    if not path_value:
        return None, []
    path = supplied_graph_path(path_value, bundle)
    try:
        value = read_json(path)
        if not isinstance(value, dict):
            raise ValueError("graph root must be a JSON object")
        return value, []
    except Exception as exc:
        return None, [missing("graph", f"Cannot read supplied graph {path}: {type(exc).__name__}: {exc}")]


def mirror_contract(result: dict[str, Any], bundle: dict[str, Any], graph: dict[str, Any], render_info: dict[str, Any]) -> None:
    artifact = result["artifact"]
    aliases = {
        "editable_source": artifact.get("editable_source"), "editable_file": artifact.get("editable_source"), "source_file": artifact.get("editable_source"), "source_svg": artifact.get("editable_source"), "svg": artifact.get("editable_source"),
        "exports": artifact.get("exports"), "export_files": artifact.get("exports"), "rendered_exports": artifact.get("exports"), "pdf": "figure.pdf" if "figure.pdf" in artifact.get("exports", []) else None, "png": "figure.png" if "figure.png" in artifact.get("exports", []) else None,
        "preview": artifact.get("preview"), "rendered_preview": artifact.get("preview"), "preview_png": "figure.png" if "figure.png" in artifact.get("exports", []) else None,
        "eps": "figure.eps" if "figure.eps" in artifact.get("exports", []) else None, "tiff": "figure.tiff" if "figure.tiff" in artifact.get("exports", []) else None, "tif": "figure.tiff" if "figure.tiff" in artifact.get("exports", []) else None,
        "png_dpi": (artifact.get("export_requirements") or {}).get("png_dpi"), "color_space": artifact.get("pdf_color_space"),
        "artifacts": artifact, "artifact_files": artifact, "figure": artifact,
        "entities": "entities.json", "entity_table": "entities.json", "relations": "relations.json", "relation_table": "relations.json", "graph": "graph.json", "editable_graph": "graph.json", "brief": "brief.json", "materials": "materials.json",
        "render_info": "render_info.json", "data_map": "data_map.json" if graph.get("kind") == "chart" else "evidence.json", "source_map": "data_map.json" if graph.get("kind") == "chart" else "evidence.json", "annotation_check": "annotation_check.json", "probe": "probe.json",
        "result": "result.json", "result_file": "result.json",
    }
    for field in bundle.get("contract_fields", []):
        if field in result:
            continue
        key = field.strip().casefold().replace("-", "_").replace(" ", "_")
        if key == "parse_status":
            result[field] = result["parse"]["status"]
            continue
        value = aliases.get(key)
        if value is None and any(token in key for token in ("editable", "source_file", "source_svg")):
            value = artifact.get("editable_source")
        if value is None and any(token in key for token in ("preview", "rendered_image", "rendered_png")):
            value = artifact.get("preview")
        if value is None and "export" in key:
            value = artifact.get("exports")
        if value is None and any(token in key for token in ("provenance", "sources", "source_records")):
            value = result["sources"]
        if value is None and any(token in key for token in ("verification", "validation", "checks")):
            value = result["verification"]
        if value is None and any(token in key for token in ("changes", "modifications", "change_records")):
            value = result["change_log"]
        if value is None and "evidence" in key:
            value = result["evidence"]
        if value is None and "uncertainty" in key:
            value = result["uncertainty"]
        if value is None and "status" in key:
            value = result["case_status"]
        if value is None and "summary" in key:
            value = result["summary"]
        if value is None and "missing" in key:
            value = result["missing_information"]
        if value is None:
            reason = f"No source-derived runtime value corresponds to contract field {field!r}"
            value = {"missing_information": missing(field, reason)}
            result["missing_information"].append(missing(field, reason))
        result[field] = value


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", required=True, help="one case.json; never a multi-case batch")
    parser.add_argument("--out", required=True, help="case output directory, normally /app/output")
    parser.add_argument("--graph", help="optional agent-reviewed graph JSON conforming to schema/graph.schema.json")
    parser.add_argument("--workorder", choices=("schematic", "chart", "pathway", "edit"), help="override workorder inference")
    args = parser.parse_args(argv)
    started = time.monotonic()
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    _ACTIVE.clear()
    bundle = load_case(args.case)
    raw_graph, supplied_errors = read_supplied_graph(args.graph, bundle)

    # Resolve and read every declared input before touching any known old output.
    protected_paths = {Path(args.case).resolve()}
    if args.graph:
        protected_paths.add(supplied_graph_path(args.graph, bundle))
    for source in bundle.get("sources", []):
        if source.get("origin") and Path(str(source["origin"])).is_absolute():
            protected_paths.add(Path(str(source["origin"])).resolve())
    for filename in GENERATED_FILENAMES:
        stale = out / filename
        if stale.is_file() and not stale.is_symlink() and stale.resolve() not in protected_paths:
            stale.unlink()

    probe_environment(out)
    result = base_result(bundle)
    _ACTIVE.update({"out": out, "bundle": bundle, "result": result})
    dump_json(out / "result.json", result)
    dump_json(out / "materials.json", materials_manifest(bundle))
    result["missing_information"].extend(supplied_errors)
    workorder = normalize_workorder(args.workorder or bundle.get("case", {}).get("workorder"))
    export_requirements, export_issues = requested_exports(bundle, raw_graph or raw_graph_from_case(bundle))
    result["missing_information"].extend(export_issues)
    brief = {
        "case_id": bundle["case_id"],
        "task": bundle["task"],
        "workorder": workorder or "inferred_from_actual_materials",
        "output_contract_fields": bundle["contract_fields"],
        "source_versions": source_manifest(bundle),
        "requested_font": requested_font(bundle, raw_graph or raw_graph_from_case(bundle)),
        "exports": export_requirements,
        "single_case": True,
    }
    dump_json(out / "brief.json", brief)

    case_graph = raw_graph_from_case(bundle) if raw_graph is None else None
    raw_for_build = dict(raw_graph or case_graph) if (raw_graph or case_graph) else None
    if raw_for_build is not None and workorder:
        raw_for_build["kind"] = workorder
    graph, graph_issues, uncertainty, evidence_rows = build_graph(bundle, raw_for_build, workorder)
    if raw_for_build is not None and graph.get("kind") == "edit":
        for key in ("source_svg", "editable_source", "operations"):
            if key in raw_for_build:
                graph[key] = raw_for_build[key]
    result["missing_information"].extend(graph_issues)
    result["uncertainty"].extend(uncertainty)
    brief["resolved_workorder"] = graph.get("kind")
    dump_json(out / "brief.json", brief)
    dump_json(out / "graph.json", graph)
    dump_json(out / "entities.json", graph.get("nodes", []))
    dump_json(out / "relations.json", graph.get("edges", []))
    dump_json(out / "evidence.json", evidence_rows)
    _ACTIVE.update({"graph": graph, "render_info": render_info if "render_info" in locals() else {}})

    render_info: dict[str, Any] = {"width": graph.get("width", 1200), "height": graph.get("height", 800), "layout": [], "data_map": [], "warnings": []}
    _ACTIVE["render_info"] = render_info
    font = FontManager(brief["requested_font"], needs_cjk(graph, bundle["task"]))
    edit_checks: list[dict[str, Any]] = []
    has_content = bool(graph.get("series")) if graph.get("kind") == "chart" else bool(graph.get("nodes")) or graph.get("kind") == "edit"
    if has_content and not supplied_errors:
        if graph.get("kind") == "edit":
            render_info, changes, edit_evidence, edit_checks, edit_issues, edit_uncertainty = apply_source_edit(graph, bundle, out)
            result["change_log"].extend(changes)
            evidence_rows.extend(edit_evidence)
            result["missing_information"].extend(edit_issues)
            result["uncertainty"].extend(edit_uncertainty)
        else:
            render_info, _ = render_figure(graph, out, font, ROOT / "templates")
            graph["layout"] = render_info.get("layout", [])
            result["change_log"].append({"file": "figure.svg", "change": "generated from normalized source-bound graph", "reason": "deterministic layout and data/relationship mapping"})
            if graph["kind"] == "chart":
                dump_json(out / "data_map.json", render_info.get("data_map", []))
                dump_json(out / "annotation_check.json", annotation_checks(graph, render_info))
    else:
        result["uncertainty"].append("No scientifically valid figure was drawn because no source-valid graph content was available.")

    dump_json(out / "graph.json", graph)
    dump_json(out / "entities.json", graph.get("nodes", []))
    dump_json(out / "relations.json", graph.get("edges", []))
    dump_json(out / "evidence.json", evidence_rows)
    if graph.get("kind") == "chart" and not (out / "data_map.json").exists():
        dump_json(out / "data_map.json", [])
        dump_json(out / "annotation_check.json", annotation_checks(graph, render_info))

    if (out / "figure.svg").is_file():
        artifact, export_checks = export_figure(out / "figure.svg", out, brief["exports"])
        verification = []
        verification.extend(edit_checks)
        verification.extend(export_checks)
        verification.extend(verify_svg(out, graph, render_info, font))
        verification.extend(verify_exports(out, render_info, brief["exports"]))
        if graph.get("kind") == "chart":
            if render_info.get("palette_check"):
                verification.append(render_info["palette_check"])
            for check in annotation_checks(graph, render_info):
                verification.append({"check": f"chart annotation: {check['check']}", **{key: value for key, value in check.items() if key != "check"}})
        if render_info.get("unrendered_error_points"):
            result["missing_information"].append(missing("series.error_label", "Error values lacking explicit meanings were not rendered as error bars"))
        if not result["change_log"]:
            result["change_log"].append({"file": "figure.svg", "change": "opened for verification", "reason": "no source edit was applied"})
    else:
        artifact = {"editable_source": missing("artifact.editable_source", "no source-valid figure generated"), "exports": [], "preview": missing("artifact.preview", "no rendered figure generated"), "pdf_method": None, "png_method": None, "png_dpi": None}
        verification = [{"check": "editable SVG exists", "result": "fail", "detail": "no source-valid graph content or readable edit source"}, {"check": "PDF opens and has a page", "result": "fail", "detail": "not generated"}, {"check": "PNG is non-blank", "result": "fail", "detail": "not generated"}]

    evidence_failures = []
    exact_count = 0
    for item in evidence_rows:
        checked = resolve_evidence(item, bundle)
        if not checked.get("valid"):
            evidence_failures.append(item.get("element_id"))
        exact_count += int(bool(checked.get("exact")))
    generic_axis_labels = {"value", "values", "x", "y", "category", "categories", "数值", "类别"}
    sourced_axes = [axis for axis in graph.get("axes", {}).values() if str(axis.get("label", "")).casefold() not in generic_axis_labels and axis.get("evidence")]
    points = [point for series in graph.get("series", []) for point in series.get("rows", [])]
    error_points = [point for point in points if point.get("err") is not None]
    error_series = [series for series in graph.get("series", []) if any(point.get("err") is not None for point in series.get("rows", []))]
    zoned_nodes = [node for node in graph.get("nodes", []) if node.get("zone")]
    n_points = [point for point in points if point.get("n") is not None]
    expected_evidence = len(graph.get("nodes", [])) + len(graph.get("edges", [])) + len(graph.get("zones", [])) + len(zoned_nodes) + len(graph.get("series", [])) + len(points) + len(error_points) + len(error_series) + len(n_points) + len(graph.get("annotations", [])) + len(sourced_axes)
    if graph.get("kind") == "edit":
        expected_evidence = len([change for change in result["change_log"] if change.get("evidence")])
    graph_point_ids = {point["id"] for point in points}
    evidence_point_ids = {item.get("element_id") for item in evidence_rows if item.get("element_type") == "data"}
    ids_aligned = graph_point_ids == evidence_point_ids
    evidence_ok = not evidence_failures and ids_aligned and len(evidence_rows) >= expected_evidence and (expected_evidence > 0 or graph.get("kind") == "edit")
    verification.append({"check": "every scientific element has source-located verbatim evidence", "result": "pass" if evidence_ok else "fail", "expected": expected_evidence, "evidence_items": len(evidence_rows), "exact_quote_hits": exact_count, "failures": evidence_failures, "graph_data_ids": sorted(graph_point_ids), "evidence_data_ids": sorted(evidence_point_ids)})
    if graph.get("kind") == "chart":
        mapped = render_info.get("data_map", [])
        mapping_failures = []
        by_id: dict[str, list[dict[str, Any]]] = {}
        for row in mapped:
            by_id.setdefault(str(row.get("mark")), []).append(row)
        for point in points:
            candidates = by_id.get(point["id"], [])
            if len(candidates) != 1:
                mapping_failures.append(f"{point['id']}: mapped {len(candidates)} times")
                continue
            row = candidates[0]
            table, record = _find_record(point["evidence"], bundle)
            if table is None or record is None:
                mapping_failures.append(f"{point['id']}: source record missing")
                continue
            actual_y = _cell(record, point["column"])
            actual_x = _cell(record, point["x_column"])
            if row.get("table") != table["id"] or str(row.get("row")) != str(record["row"]) or row.get("column") != point["column"] or row.get("x_column") != point["x_column"] or not _same_value(row.get("value"), actual_y) or not _same_value(row.get("x"), actual_x):
                mapping_failures.append(f"{point['id']}: table/row/column/x/y mismatch")
            if point.get("err") is not None:
                actual_error = _cell(record, point["error_column"])
                if row.get("error_column") != point["error_column"] or not _same_value(row.get("error"), actual_error):
                    mapping_failures.append(f"{point['id']}: error mapping mismatch")
        if len(mapped) != len(points):
            mapping_failures.append(f"mapped count {len(mapped)} != point count {len(points)}")
        mapping_ok = not mapping_failures
        verification.append({"check": "every rendered data mark maps to table/column/row/value", "result": "pass" if mapping_ok else "fail", "mapped": len(mapped), "failures": mapping_failures[:30]})

    result["artifact"] = artifact
    dump_json(out / "render_info.json", render_info)
    result["evidence"] = evidence_rows
    result["sources"] = source_manifest(bundle)
    result["verification"] = verification
    result["uncertainty"].extend(render_info.get("warnings", []))
    result["uncertainty"] = list(dict.fromkeys(str(item) for item in result["uncertainty"]))
    result["summary"] = {"workorder": graph.get("kind"), "entities": len(graph.get("nodes", [])), "relations": len(graph.get("edges", [])), "series": len(graph.get("series", [])), "data_points": sum(len(item.get("rows", [])) for item in graph.get("series", [])), "editable_svg": (out / "figure.svg").is_file(), "pdf": (out / "figure.pdf").is_file(), "png": (out / "figure.png").is_file(), "elapsed_seconds": round(time.monotonic() - started, 3)}

    mirror_contract(result, bundle, graph, render_info)
    contract_issues = validate_result_contract(result, bundle, out)
    result["missing_information"].extend(contract_issues)
    verification.append({"check": "declared output_contract field types and file references", "result": "pass" if not contract_issues else "fail", "issues": contract_issues})
    required_input_failure = any(item["field"] in ("case", "case_id", "output_contract", "materials", "graph") for item in result["missing_information"])
    has_figure = (out / "figure.svg").is_file()
    has_exports = (out / "figure.pdf").is_file() and (out / "figure.png").is_file()
    if bundle["parse"]["status"] == "failed" or not has_figure or (required_input_failure and not has_figure):
        result["case_status"] = "blocked"
    elif required_input_failure or bundle["parse"]["status"] != "ok" or graph_issues or result["missing_information"] or result["uncertainty"] or not has_exports or not critical_pass(verification) or not evidence_ok:
        result["case_status"] = "incomplete"
    else:
        result["case_status"] = "complete"
    # Re-mirror status-derived aliases after final status determination.
    for field in bundle.get("contract_fields", []):
        key = field.strip().casefold().replace("-", "_").replace(" ", "_")
        if key == "parse_status":
            result[field] = result["parse"]["status"]
        elif "status" in key:
            result[field] = result["case_status"]
        elif "summary" in key:
            result[field] = result["summary"]
        elif "uncertainty" in key:
            result[field] = result["uncertainty"]
        elif "missing" in key:
            result[field] = result["missing_information"]
    dump_json(out / "result.json", result)
    print(json.dumps({"case_id": result["case_id"], "case_status": result["case_status"], "parse_status": result["parse"]["status"], "artifact": result["artifact"], "elapsed_seconds": result["summary"]["elapsed_seconds"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise
    except Exception as exc:
        # Last-resort controlled failure: preserve actual case identity, IR and dynamic contract.
        output = Path("unknown")
        try:
            output = _ACTIVE.get("out") or (Path(sys.argv[sys.argv.index("--out") + 1]).resolve() if "--out" in sys.argv else Path("/app/output"))
            output = Path(output)
            output.mkdir(parents=True, exist_ok=True)
            bundle = _ACTIVE.get("bundle")
            failure = _ACTIVE.get("result") or {"case_id": bundle["case_id"] if bundle else "unresolved_case_id", "parse": {"status": "failed", "notes": []}, "artifact": {"editable_source": missing("artifact.editable_source", "runtime stopped"), "exports": [], "preview": missing("artifact.preview", "runtime stopped")}, "evidence": [], "sources": [], "change_log": [], "missing_information": [], "uncertainty": []}
            failure["case_status"] = "failed"
            failure.setdefault("verification", []).append({"check": "runtime", "result": "fail", "detail": f"{type(exc).__name__}: {exc}"})
            failure.setdefault("missing_information", []).append(missing("runtime", f"{type(exc).__name__}: {exc}"))
            failure.setdefault("uncertainty", []).append("Execution stopped before completion; retained artifacts may be partial.")
            failure["summary"] = {"status": "failed", "error": f"{type(exc).__name__}: {exc}"}
            graph = _ACTIVE.get("graph")
            if graph is not None:
                dump_json(output / "graph.json", graph)
                dump_json(output / "entities.json", graph.get("nodes", []))
                dump_json(output / "relations.json", graph.get("edges", []))
            if bundle is not None:
                mirror_contract(failure, bundle, graph or {}, _ACTIVE.get("render_info") or {})
            dump_json(output / "result.json", failure)
            print(json.dumps({"case_id": failure.get("case_id"), "case_status": "failed", "error": f"{type(exc).__name__}: {exc}"}, ensure_ascii=False))
        except Exception:
            print(f"Controlled failure before result.json could be written: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise SystemExit(0)
