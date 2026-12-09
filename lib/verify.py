"""Independent structural, evidence, layout, and export verification."""
from __future__ import annotations

import math
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from .evidence import label_supported


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _run(command: list[str], timeout: int = 45) -> tuple[int, str]:
    try:
        proc = subprocess.run(command, capture_output=True, timeout=timeout, check=False)
        return proc.returncode, (proc.stdout + proc.stderr).decode("utf-8", errors="replace")
    except (OSError, subprocess.SubprocessError) as exc:
        return 127, f"{type(exc).__name__}: {exc}"


def verify_svg(out: str | Path, graph: dict[str, Any], render_info: dict[str, Any], fonts: Any) -> list[dict[str, Any]]:
    output = Path(out)
    path = output / "figure.svg"
    checks: list[dict[str, Any]] = []
    if not path.is_file():
        return [{"check": "editable SVG exists", "result": "fail", "detail": "figure.svg missing"}]
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError as exc:
        return [{"check": "editable SVG XML parses", "result": "fail", "detail": str(exc)}]
    elements = list(root.iter())
    texts = [element for element in elements if _local(element.tag) == "text"]
    groups = {element.attrib.get("id") for element in elements if _local(element.tag) == "g"}
    id_values = [element.attrib.get("id") for element in elements if element.attrib.get("id")]
    ids = set(id_values)
    duplicate_ids = sorted({value for value in id_values if id_values.count(value) > 1})
    checks.append({"check": "SVG element ids are unique", "result": "pass" if not duplicate_ids else "fail", "duplicates": duplicate_ids})
    expected_layers = {"layer-data-marks", "layer-axes", "layer-legend"} if graph.get("kind") == "chart" else {"layer-edges", "layer-nodes", "layer-labels"}
    if graph.get("kind") != "edit":
        checks.append({"check": "SVG required editable layers", "result": "pass" if expected_layers <= groups else "fail", "missing": sorted(expected_layers - groups)})
    expected_text = len(graph.get("nodes", [])) + len(graph.get("edges", [])) + len(graph.get("series", []))
    checks.extend([
        {"check": "editable SVG XML parses", "result": "pass"},
        {"check": "scientific labels remain SVG text not paths", "result": "pass" if len(texts) >= expected_text else "fail", "text_elements": len(texts), "minimum_expected": expected_text},
    ])
    if graph.get("kind") != "edit":
        missing_nodes = [f"node-{node['id']}" for node in graph.get("nodes", []) if f"node-{node['id']}" not in ids]
        missing_edges = [f"edge-{edge['id']}" for edge in graph.get("edges", []) if f"edge-{edge['id']}" not in ids]
        # Renderer sanitizes XML IDs; check sanitized equivalents as a fallback.
        if missing_nodes or missing_edges:
            from .svg import xid
            missing_nodes = [f"node-{node['id']}" for node in graph.get("nodes", []) if f"node-{xid(node['id'])}" not in ids]
            missing_edges = [f"edge-{edge['id']}" for edge in graph.get("edges", []) if f"edge-{xid(edge['id'])}" not in ids]
        checks.append({"check": "every retained entity and relation has an SVG id", "result": "pass" if not missing_nodes and not missing_edges else "fail", "missing_entities": missing_nodes, "missing_edges": missing_edges})
        endpoint_errors = [edge["id"] for edge in graph.get("edges", []) if edge["src"] not in {node["id"] for node in graph.get("nodes", [])} or edge["dst"] not in {node["id"] for node in graph.get("nodes", [])} or edge["kind"] not in {"activate", "inhibit", "bind", "modify", "transport", "contain", "sequence"}]
        checks.append({"check": "relation endpoint closure and allowed semantics", "result": "pass" if not endpoint_errors else "fail", "closure": 1.0 if not endpoint_errors else 0.0, "errors": endpoint_errors})
        semantic_errors = []
        for edge in graph.get("edges", []):
            from .svg import xid
            group = next((element for element in elements if element.attrib.get("id") == f"relation-{xid(edge['id'])}"), None)
            path = next((element for element in group.iter() if _local(element.tag) == "path"), None) if group is not None else None
            markers = " ".join(path.attrib.values()) if path is not None else ""
            expected = "marker-inhibit" if edge["kind"] == "inhibit" else "marker-arrow-start" if edge["kind"] == "bind" else "marker-modify" if edge["kind"] == "modify" else "stroke-dasharray" if edge["kind"] == "transport" else "marker-contain" if edge["kind"] == "contain" else "marker-arrow"
            if expected not in (markers + (path.attrib.get("stroke-dasharray", "") if path is not None else "")) and not (expected == "stroke-dasharray" and path is not None and "stroke-dasharray" in path.attrib):
                semantic_errors.append(edge["id"])
        checks.append({"check": "edge visual semantics match relation kinds", "result": "pass" if not semantic_errors else "fail", "errors": semantic_errors})

    if graph.get("kind") == "chart":
        expected_error_ids = {f"error-{point['id']}" for series in graph.get("series", []) for point in series.get("rows", []) if point.get("err") is not None}
        actual_error_ids = {element.attrib["id"] for element in root.iter() if _local(element.tag) == "path" and element.attrib.get("id", "").startswith("error-")}
        missing_errors = sorted(expected_error_ids - actual_error_ids)
        unexpected_errors = sorted(actual_error_ids - expected_error_ids)
        render_info["error_bars_expected"] = len(expected_error_ids)
        render_info["error_bars_rendered"] = len(actual_error_ids & expected_error_ids)
        checks.append({"check": "source error bars have distinct rendered SVG geometry", "result": "pass" if not missing_errors and not unexpected_errors else "fail", "expected_ids": sorted(expected_error_ids), "rendered_ids": sorted(actual_error_ids), "missing": missing_errors, "unexpected": unexpected_errors})
        expected_error_labels = sorted({str(point["error_label"]) for series in graph.get("series", []) for point in series.get("rows", []) if point.get("err") is not None and point.get("error_label")})
        svg_text_values = [" ".join("".join(element.itertext()).split()) for element in texts]
        missing_error_legend = [label for label in expected_error_labels if not any(f"Error: {label}" in value for value in svg_text_values)]
        checks.append({"check": "error-bar meaning is visible in the legend", "result": "not_applicable" if not expected_error_labels else "pass" if not missing_error_legend else "fail", "expected": expected_error_labels, "missing": missing_error_legend})
        bounds = render_info.get("plot_bounds") or {}
        mark_outside = []
        bar_boxes = []
        data_layer = next((element for element in elements if element.attrib.get("id") == "layer-data-marks"), None)
        if data_layer is not None:
            for element in data_layer.iter():
                tag = _local(element.tag)
                try:
                    if tag == "rect" and str(element.attrib.get("id", "")).startswith("bar-"):
                        x, y = float(element.attrib["x"]), float(element.attrib["y"])
                        w, h = float(element.attrib["width"]), float(element.attrib["height"])
                        bar_boxes.append((element.attrib.get("id", ""), x, y, w, h))
                        inside = x >= bounds.get("left", 0) - 1 and y >= bounds.get("top", 0) - 1 and x + w <= bounds.get("right", 10**9) + 1 and y + h <= bounds.get("bottom", 10**9) + 1
                        if not inside:
                            mark_outside.append(element.attrib.get("id"))
                    elif tag == "circle":
                        x, y, radius = float(element.attrib["cx"]), float(element.attrib["cy"]), float(element.attrib["r"])
                        inside = x - radius >= bounds.get("left", 0) - 1 and y - radius >= bounds.get("top", 0) - 1 and x + radius <= bounds.get("right", 10**9) + 1 and y + radius <= bounds.get("bottom", 10**9) + 1
                        if not inside:
                            mark_outside.append(element.attrib.get("id"))
                except (KeyError, ValueError, TypeError):
                    mark_outside.append(element.attrib.get("id", tag))
        bar_overlaps = []
        for index, first in enumerate(bar_boxes):
            first_id, first_x, first_y, first_w, first_h = first
            for second in bar_boxes[index + 1:]:
                second_id, second_x, second_y, second_w, second_h = second
                overlap_x = min(first_x + first_w, second_x + second_w) - max(first_x, second_x)
                overlap_y = min(first_y + first_h, second_y + second_h) - max(first_y, second_y)
                if overlap_x > 1 and overlap_y > 1:
                    bar_overlaps.append([first_id, second_id, {"width": overlap_x, "height": overlap_y}])
        checks.append({"check": "bar marks do not occlude other bars", "result": "pass" if not bar_overlaps else "fail", "overlaps": bar_overlaps})
        checks.append({"check": "chart data marks remain within plot bounds", "result": "pass" if not mark_outside else "fail", "outside": mark_outside, "plot_bounds": bounds})

    boxes = render_info.get("layout") or []
    width, height = render_info.get("width", graph.get("width", 0)), render_info.get("height", graph.get("height", 0))
    outside = [box["id"] for box in boxes if box["x"] < -0.5 or box["y"] < -0.5 or box["x"] + box["w"] > width + 0.5 or box["y"] + box["h"] > height + 0.5]
    overlaps = []
    for index, first in enumerate(boxes):
        for second in boxes[index + 1:]:
            overlap_x = min(first["x"] + first["w"], second["x"] + second["w"]) - max(first["x"], second["x"])
            overlap_y = min(first["y"] + first["h"], second["y"] + second["h"]) - max(first["y"], second["y"])
            if overlap_x > 1 and overlap_y > 1:
                overlaps.append([first["id"], second["id"]])
    if graph.get("kind") != "chart":
        checks.extend([
            {"check": "node boxes remain inside canvas", "result": "pass" if not outside else "fail", "outside": outside},
            {"check": "node boxes do not overlap", "result": "pass" if not overlaps else "fail", "overlaps": overlaps},
        ])
    overflow = []
    for box in boxes:
        for line in box.get("lines", []):
            if fonts.measure(line, 20) > box["w"] - 12:
                overflow.append(box["id"])
    if boxes:
        checks.append({"check": "node label text fits measured boxes", "result": "pass" if not overflow else "fail", "overflow": sorted(set(overflow))})
    if graph.get("kind") == "edit":
        families = sorted({attribute for element in elements for key, attribute in element.attrib.items() if key == "font-family"})
        contains_cjk = any(any(ord(char) > 0x2E7F for char in "".join(element.itertext())) for element in texts)
        source_font_reports = []
        for family in families:
            probe = fonts.__class__(family, contains_cjk)
            source_font_reports.append(probe.report())
        checks.append({"check": "edited SVG source fonts covered", "result": "warning" if any(report["warnings"] for report in source_font_reports) else "pass", "families": families, "reports": source_font_reports})
    checks.append({"check": "font selection and substitution recorded", "result": "warning" if fonts.warnings else "pass", **fonts.report()})
    return checks


def verify_exports(out: str | Path, render_info: dict[str, Any]) -> list[dict[str, Any]]:
    output = Path(out)
    pdf, png = output / "figure.pdf", output / "figure.png"
    checks = []
    if pdf.is_file() and pdf.stat().st_size > 500:
        detail = {"bytes": pdf.stat().st_size}
        try:
            from pypdf import PdfReader  # type: ignore
            reader = PdfReader(str(pdf))
            detail["pages"] = len(reader.pages)
            ok = len(reader.pages) >= 1
        except Exception as exc:
            ok, detail["parser"] = False, f"{type(exc).__name__}: {exc}"
        checks.append({"check": "PDF opens and has a page", "result": "pass" if ok else "fail", **detail})
        if shutil.which("pdffonts"):
            code, text = _run(["pdffonts", str(pdf)])
            rows = [line for line in text.splitlines() if re.search(r"\s+(yes|no)\s+(yes|no)\s+(yes|no)\s+\d+\s+\d+\s*$", line)]
            not_embedded = [line for line in rows if not re.search(r"\s+yes\s+(?:yes|no)\s+(?:yes|no)\s+\d+\s+\d+\s*$", line)]
            checks.append({"check": "PDF font embedding", "result": "pass" if rows and not not_embedded else "warning" if not rows else "fail", "font_rows": rows, "not_embedded": not_embedded})
        else:
            checks.append({"check": "PDF font embedding", "result": "unavailable", "detail": "pdffonts command not installed"})
    else:
        checks.append({"check": "PDF opens and has a page", "result": "fail", "detail": "figure.pdf missing or empty"})
    if png.is_file() and png.stat().st_size >= 1024:
        try:
            from PIL import Image, ImageStat  # type: ignore
            with Image.open(png) as image:
                converted = image.convert("L")
                extrema = converted.getextrema()
                stat = ImageStat.Stat(converted)
                aspect = image.width / image.height
                expected = render_info.get("width", 1) / render_info.get("height", 1)
                nonblank = extrema[1] - extrema[0] > 25 and stat.stddev[0] > 2
                aspect_ok = abs(aspect - expected) / expected < 0.03
                checks.extend([
                    {"check": "PNG is non-blank", "result": "pass" if nonblank else "fail", "bytes": png.stat().st_size, "dimensions": [image.width, image.height], "grayscale_extrema": list(extrema), "stddev": stat.stddev[0]},
                    {"check": "PNG aspect ratio matches editable source", "result": "pass" if aspect_ok else "warning", "actual": aspect, "expected": expected},
                ])
        except Exception as exc:
            checks.append({"check": "PNG is non-blank", "result": "warning", "detail": f"PIL inspection unavailable: {type(exc).__name__}: {exc}", "bytes": png.stat().st_size})
    else:
        checks.append({"check": "PNG is non-blank", "result": "fail", "detail": "figure.png missing or smaller than 1 KiB"})
    return checks


def annotation_checks(graph: dict[str, Any], render_info: dict[str, Any]) -> list[dict[str, Any]]:
    if graph.get("kind") != "chart":
        return []
    series = graph.get("series", [])
    mapped = render_info.get("data_map", [])
    errors = render_info.get("unrendered_error_points", [])
    has_n = any(point.get("n") is not None for item in series for point in item["rows"])
    annotations = graph.get("annotations", [])
    generic = {"value", "values", "x", "y", "category", "categories", "数值", "类别"}
    axes_ok = bool(graph.get("axes")) and all(str(axis.get("label", "")).casefold() in generic or (axis.get("evidence", {}).get("valid") and label_supported(axis.get("label"), axis["evidence"]) and (not axis.get("unit") or label_supported(axis["unit"], axis["evidence"]))) for axis in graph.get("axes", {}).values())
    error_expected = render_info.get("error_bars_expected", 0)
    error_rendered = render_info.get("error_bars_rendered", 0)
    significance = [item for item in annotations if re.search(r"(?:significan|p\s*[<>=]|\*+|显著)", str(item.get("text")), re.I)]
    n_map_ok = all(row.get("n") is not None and row.get("n_column") for row in mapped if any(point.get("n") is not None and point["id"] == row.get("mark") for item in series for point in item["rows"]))
    return [
        {"check": "axis labels and units derive from graph/source mapping", "result": "pass" if axes_ok else "fail", "axes": graph.get("axes")},
        {"check": "tick scale finite and data-bounded", "result": "pass" if render_info.get("axis_scale") else "fail", "scale": render_info.get("axis_scale")},
        {"check": "legend and series one-to-one", "result": "pass" if len(series) == len({item["name"] for item in series}) else "fail", "series_count": len(series)},
        {"check": "every rendered data mark maps to table/column/row/value", "result": "pass" if len(mapped) == sum(len(item["rows"]) for item in series) and all(item.get("table") and item.get("column") and item.get("row") is not None for item in mapped) else "fail", "mapped": len(mapped)},
        {"check": "error bars and meaning", "result": "not_applicable" if error_expected == 0 else "pass" if not errors and error_expected == error_rendered else "fail", "expected": error_expected, "rendered": error_rendered, "unrendered": errors},
        {"check": "significance annotations supported", "result": "not_applicable" if not significance else "pass" if all(item.get("evidence", {}).get("valid") for item in significance) else "fail", "annotation_count": len(significance)},
        {"check": "sample size mapping and annotation policy", "result": "not_applicable" if not has_n else "pass" if n_map_ok else "fail", "detail": "Validated n values remain in data_map; no unrequested statistical annotation was inferred"},
    ]


def critical_pass(checks: list[dict[str, Any]]) -> bool:
    optional_export_attempts = ("export PDF via", "render 200 dpi PNG via", "render PNG directly via")
    for check in checks:
        name = str(check.get("check", ""))
        result = check.get("result")
        if result == "fail" and any(name.startswith(prefix) for prefix in optional_export_attempts):
            continue
        if result in ("fail", "warning"):
            return False
    return True
