"""Deterministic, layered, editable SVG renderer for relationship and data graphs."""
from __future__ import annotations

import html
import json
import math
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

from .fonts import FontManager


def esc(value: Any) -> str:
    return html.escape(str(value if value is not None else ""), quote=True)


def xid(value: Any) -> str:
    result = re.sub(r"[^A-Za-z0-9_.-]+", "-", str(value)).strip("-") or "item"
    return result if result[0].isalpha() or result[0] == "_" else f"x-{result}"


def load_template(kind: str, template_dir: str | Path) -> dict[str, Any]:
    directory = Path(template_dir)
    name = "chart.json" if kind == "chart" else "pathway.json" if kind == "pathway" else "schematic.json"
    result = json.loads((directory / name).read_text(encoding="utf-8"))
    if result.get("inherits"):
        base = json.loads((directory / result["inherits"]).read_text(encoding="utf-8"))
        base.update({key: value for key, value in result.items() if key != "inherits"})
        result = base
    return result


def defs_block() -> str:
    return """<defs>
  <marker id="marker-arrow" viewBox="0 0 12 12" refX="11" refY="6" markerWidth="10" markerHeight="10" orient="auto" markerUnits="strokeWidth"><path id="glyph-arrow" d="M 0 0 L 12 6 L 0 12 z" fill="#34445C"/></marker>
  <marker id="marker-arrow-start" viewBox="0 0 12 12" refX="1" refY="6" markerWidth="10" markerHeight="10" orient="auto-start-reverse" markerUnits="strokeWidth"><path id="glyph-arrow-start" d="M 0 0 L 12 6 L 0 12 z" fill="#34445C"/></marker>
  <marker id="marker-inhibit" viewBox="0 0 8 16" refX="1" refY="8" markerWidth="9" markerHeight="14" orient="auto" markerUnits="strokeWidth"><path id="glyph-inhibit" d="M 1 0 L 1 16" fill="none" stroke="#34445C" stroke-width="2.2"/></marker>
  <marker id="marker-modify" viewBox="0 0 14 12" refX="13" refY="6" markerWidth="11" markerHeight="10" orient="auto" markerUnits="strokeWidth"><path id="glyph-modify" d="M 1 1 L 13 6 L 1 11 L 5 6 z" fill="#FFFFFF" stroke="#34445C" stroke-width="1.5"/></marker>
  <marker id="marker-contain" viewBox="0 0 12 12" refX="2" refY="6" markerWidth="10" markerHeight="10" orient="auto-start-reverse" markerUnits="strokeWidth"><path id="glyph-contain" d="M 6 0 L 12 6 L 6 12 L 0 6 z" fill="#FFFFFF" stroke="#34445C" stroke-width="1.5"/></marker>
</defs>"""


def evidence_desc(evidence: dict[str, Any]) -> str:
    return f"Source: {evidence.get('source', '')}; page: {evidence.get('page', '')}; row: {evidence.get('row', '')}; field: {evidence.get('field', '')}\nQuote: {evidence.get('quote', '')}"


def svg_header(graph: dict[str, Any], font: FontManager) -> list[str]:
    width, height = graph["width"], graph["height"]
    title_id = "figure-title"
    return [f'<svg id="figure" xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="{title_id}">', f'<title id="{title_id}">{esc(graph["title"])}</title>', '<desc id="figure-description">Deterministic source-bound figure. Scientific element provenance is retained in element desc fields and evidence.json.</desc>', defs_block(), f'<metadata id="figure-case-metadata">{esc(json.dumps({"case_id": graph["case_id"], "kind": graph["kind"], "extraction": graph.get("metadata", {}).get("extraction")}, ensure_ascii=False))}</metadata>']


def add_title(parts: list[str], graph: dict[str, Any], font: FontManager, size: int) -> None:
    parts.append(f'<text id="title-text" x="{graph["width"] / 2:.2f}" y="48" text-anchor="middle" font-family="{esc(font.family)}" font-size="{size}" font-weight="600" fill="#172033">{esc(graph["title"])}</text>')


def _ranks(graph: dict[str, Any]) -> tuple[dict[str, int], list[list[str]]]:
    ids = [node["id"] for node in graph["nodes"]]
    adjacency: dict[str, list[str]] = defaultdict(list)
    indegree = {node_id: 0 for node_id in ids}
    for edge in graph["edges"]:
        if edge["direction"] == "both":
            continue
        adjacency[edge["src"]].append(edge["dst"])
        indegree[edge["dst"]] += 1
    rank = {node_id: 0 for node_id in ids}
    queue = [node_id for node_id in ids if indegree[node_id] == 0]
    visited = set()
    while queue:
        src = queue.pop(0)
        visited.add(src)
        for dst in adjacency[src]:
            rank[dst] = max(rank[dst], rank[src] + 1)
            indegree[dst] -= 1
            if indegree[dst] == 0:
                queue.append(dst)
    for node_id in ids:
        if node_id not in visited:
            predecessors = [edge["src"] for edge in graph["edges"] if edge["dst"] == node_id and edge["src"] in rank]
            rank[node_id] = min([rank[p] for p in predecessors] or [0])
    groups: dict[int, list[str]] = defaultdict(list)
    for node_id in ids:
        groups[rank[node_id]].append(node_id)
    ordered = [groups[key] for key in sorted(groups)]
    positions = {node_id: index for group in ordered for index, node_id in enumerate(group)}
    for _ in range(3):
        for level in range(1, len(ordered)):
            def barycenter(node_id: str) -> float:
                values = [positions[edge["src"]] for edge in graph["edges"] if edge["dst"] == node_id and rank[edge["src"]] == level - 1]
                return sum(values) / len(values) if values else positions[node_id]
            ordered[level].sort(key=lambda node_id: (barycenter(node_id), positions[node_id]))
            positions.update({node_id: index for index, node_id in enumerate(ordered[level])})
        for level in range(len(ordered) - 2, -1, -1):
            def reverse_barycenter(node_id: str) -> float:
                values = [positions[edge["dst"]] for edge in graph["edges"] if edge["src"] == node_id and rank[edge["dst"]] == level + 1]
                return sum(values) / len(values) if values else positions[node_id]
            ordered[level].sort(key=lambda node_id: (reverse_barycenter(node_id), positions[node_id]))
            positions.update({node_id: index for index, node_id in enumerate(ordered[level])})
    return rank, ordered


ZONE_ALIASES = [("extracellular", "胞外", "outside"), ("membrane", "膜", "plasma membrane"), ("cytoplasm", "cytosol", "intracellular", "胞内", "细胞质"), ("nucleus", "nuclear", "核内", "细胞核")]


def _zone_key(value: Any) -> str:
    text = str(value or "").strip().casefold()
    for index, aliases in enumerate(ZONE_ALIASES):
        if any(text == alias.casefold() or alias.casefold() in text for alias in aliases):
            return str(index)
    return text


def _zone_specs(graph: dict[str, Any]) -> list[dict[str, Any]]:
    provided = []
    for index, zone in enumerate(graph.get("zones") or []):
        if isinstance(zone, str):
            provided.append({"id": f"zone-{index + 1}", "label": zone})
        elif isinstance(zone, dict) and (zone.get("label") or zone.get("name")):
            provided.append({"id": str(zone.get("id") or f"zone-{index + 1}"), "label": str(zone.get("label") or zone.get("name"))})
    known = {_zone_key(zone["label"]) for zone in provided}
    for node in graph.get("nodes", []):
        value = node.get("zone") or node.get("compartment")
        if value and _zone_key(value) not in known:
            provided.append({"id": f"zone-{len(provided) + 1}", "label": str(value)})
            known.add(_zone_key(value))
    if any(not (node.get("zone") or node.get("compartment")) for node in graph.get("nodes", [])):
        provided.append({"id": "zone-unassigned", "label": "Compartment not specified", "unassigned": True})
    provided.sort(key=lambda zone: 999 if zone.get("unassigned") else int(_zone_key(zone["label"])) if _zone_key(zone["label"]).isdigit() else 99)
    return provided


def edge_style(kind: str) -> tuple[str, str, str]:
    if kind == "inhibit":
        return 'stroke-width="2.4"', 'marker-end="url(#marker-inhibit)"', ""
    if kind == "bind":
        return 'stroke-width="2.2"', 'marker-start="url(#marker-arrow-start)" marker-end="url(#marker-arrow)"', ""
    if kind == "modify":
        return 'stroke-width="2.2"', 'marker-end="url(#marker-modify)"', ""
    if kind == "transport":
        return 'stroke-width="4" stroke-dasharray="12 8"', 'marker-end="url(#marker-arrow)"', ""
    if kind == "contain":
        return 'stroke-width="2.1"', 'marker-start="url(#marker-contain)" marker-end="url(#marker-arrow)"', ""
    if kind == "sequence":
        return 'stroke-width="2" stroke-dasharray="3 5"', 'marker-end="url(#marker-arrow)"', ""
    return 'stroke-width="2.4"', 'marker-end="url(#marker-arrow)"', ""


def render_schematic(graph: dict[str, Any], out: Path, font: FontManager, template: dict[str, Any]) -> tuple[dict[str, Any], str]:
    colors = template["colors"]
    typography = template["typography"]
    settings = template["layout"]
    width, height = graph["width"], graph["height"]
    zones = _zone_specs(graph) if graph["kind"] == "pathway" else []
    right_reserve = 230 if graph.get("edges") else 60
    content_left = 190 if zones else 70
    content_right = width - right_reserve
    content_top, content_bottom = 95, height - 55
    parts = svg_header(graph, font)
    parts.append('<g id="layer-background">')
    parts.append(f'<rect id="background" x="0" y="0" width="{width}" height="{height}" fill="#FFFFFF"/>')
    parts.append('</g>')
    parts.append('<g id="layer-title">')
    add_title(parts, graph, font, typography["title_size"])
    parts.append('</g>')

    zone_bounds: dict[str, tuple[float, float, float, float]] = {}
    if zones:
        band_height = (content_bottom - content_top) / len(zones)
        zone_colors = template.get("zone_colors", ["#F7FAFC"])
        parts.append('<g id="layer-zones">')
        for index, zone in enumerate(zones):
            y = content_top + index * band_height
            zone_bounds[zone["id"]] = (52, y, content_right - 40, band_height)
            zone_bounds[_zone_key(zone["label"])] = zone_bounds[zone["id"]]
            parts.append(f'<g id="{xid(zone["id"])}"><rect id="{xid(zone["id"])}-rect" x="52" y="{y:.2f}" width="{content_right - 40:.2f}" height="{band_height:.2f}" fill="{zone_colors[index % len(zone_colors)]}" stroke="#D5DCE5" stroke-width="1"/><text id="{xid(zone["id"])}-label" x="68" y="{y + 28:.2f}" font-family="{esc(font.family)}" font-size="15" fill="#526078">{esc(zone["label"])}</text></g>')
        parts.append('</g>')
    else:
        parts.append('<g id="layer-zones"/>')

    ranks, ordered = _ranks(graph)
    node_map = {node["id"]: node for node in graph["nodes"]}
    layouts: dict[str, dict[str, Any]] = {}
    group_index = {node_id: level for level, group in enumerate(ordered) for node_id in group}
    for level, group in enumerate(ordered):
        count = len(group)
        for index, node_id in enumerate(group):
            node = node_map[node_id]
            lines = font.wrap(node["label"], settings["node_text_max_width"], typography["label_size"])
            text_width = max(font.measure(line, typography["label_size"]) for line in lines)
            box_width = max(settings["node_min_width"], min(settings["node_max_width"], text_width + 2 * settings["node_padding_x"]))
            box_height = max(settings["node_min_height"], 30 + len(lines) * (typography["label_size"] + 4))
            if len(ordered) == 1:
                cx = (content_left + content_right) / 2
            else:
                cx = content_left + (level + 0.5) * (content_right - content_left) / len(ordered)
            cy = content_top + (index + 1) * (content_bottom - content_top) / (count + 1)
            zone_value = node.get("zone") or node.get("compartment") or ("Compartment not specified" if zones else "")
            if zones and zone_value:
                zone = _zone_specs(graph)
                matching = next((z for z in zone if _zone_key(z["label"]) == _zone_key(zone_value)), None)
                if matching:
                    z_index = zone.index(matching)
                    band_height = (content_bottom - content_top) / len(zone)
                    peers = [n for n in graph["nodes"] if _zone_key(n.get("zone") or n.get("compartment") or "Compartment not specified") == _zone_key(zone_value) and group_index[n["id"]] == level]
                    peer_index = peers.index(node)
                    cy = content_top + z_index * band_height + (peer_index + 1) * band_height / (len(peers) + 1)
            if node.get("x") is not None:
                raw_x = float(node["x"])
                cx = raw_x * width if 0 <= raw_x <= 1 else raw_x
            if node.get("y") is not None:
                raw_y = float(node["y"])
                cy = raw_y * height if 0 <= raw_y <= 1 else raw_y
            layouts[node_id] = {"x": cx - box_width / 2, "y": cy - box_height / 2, "w": box_width, "h": box_height, "cx": cx, "cy": cy, "rank": ranks[node_id], "lines": lines}
            if node["type"].casefold() == "membrane" or _zone_key(node.get("type")) == "1":
                matching = next((z for z in zones if _zone_key(z["label"]) == "1"), None)
                if matching and matching["id"] in zone_bounds:
                    _, zy, _, zh = zone_bounds[matching["id"]]
                    layouts[node_id]["cy"] = zy + zh / 2
                    layouts[node_id]["y"] = zy + zh / 2 - box_height / 2

    parts.append('<g id="layer-edges" fill="none" stroke="#34445C">')
    label_parts: list[str] = []
    pair_edges: dict[tuple[str, str], list[str]] = defaultdict(list)
    for edge in graph["edges"]:
        pair_edges[tuple(sorted((edge["src"], edge["dst"])))].append(edge["id"])
    for edge in graph["edges"]:
        src, dst = layouts[edge["src"]], layouts[edge["dst"]]
        pair = pair_edges[tuple(sorted((edge["src"], edge["dst"])))]
        lane = pair.index(edge["id"])
        offset = (lane - (len(pair) - 1) / 2) * 24 if len(pair) > 1 else 0
        max_offset = max(0, min(src["h"], dst["h"]) / 2 - 10)
        offset = max(-max_offset, min(max_offset, offset))
        if abs(src["cx"] - dst["cx"]) < 5:
            if src["cy"] <= dst["cy"]:
                sx, sy, ex, ey = src["cx"] + offset, src["y"] + src["h"] + 5, dst["cx"] + offset, dst["y"] - 8
            else:
                sx, sy, ex, ey = src["cx"] + offset, src["y"] - 5, dst["cx"] + offset, dst["y"] + dst["h"] + 8
            mid_x = (sx + ex) / 2 + 32
            path = f"M {sx:.2f} {sy:.2f} H {mid_x:.2f} V {ey:.2f} H {ex:.2f}"
            label_x, label_y = mid_x + 8, (sy + ey) / 2
        else:
            if src["cx"] < dst["cx"]:
                sx, ex = src["x"] + src["w"] + 6, dst["x"] - 9
            else:
                sx, ex = src["x"] - 6, dst["x"] + dst["w"] + 9
            sy, ey = src["cy"] + offset, dst["cy"] + offset
            mid_x = (sx + ex) / 2
            path = f"M {sx:.2f} {sy:.2f} H {mid_x:.2f} V {ey:.2f} H {ex:.2f}"
            label_x, label_y = mid_x, (sy + ey) / 2 - 11 if abs(sy - ey) < 5 else (sy + ey) / 2 - 5
        stroke, markers, _ = edge_style(edge["kind"])
        edge_id = xid(edge["id"])
        parts.append(f'<g id="relation-{edge_id}" data-src="{xid(edge["src"])}" data-dst="{xid(edge["dst"])}" data-kind="{edge["kind"]}"><desc>{esc(evidence_desc(edge["evidence"]))}</desc><path id="edge-{edge_id}" d="{path}" {stroke} {markers} stroke-linejoin="round"/></g>')
        if edge.get("label"):
            label_width = font.measure(edge["label"], typography["edge_label_size"]) + 12
            label_height = typography["edge_label_size"] + 8
            label_parts.append(f'<g id="relation-label-{edge_id}"><rect id="relation-label-bg-{edge_id}" x="{label_x - label_width / 2:.2f}" y="{label_y - label_height + 4:.2f}" width="{label_width:.2f}" height="{label_height:.2f}" rx="3" fill="#FFFFFF" fill-opacity="0.96"/><text id="edge-label-{edge_id}" x="{label_x:.2f}" y="{label_y:.2f}" text-anchor="middle" font-family="{esc(font.family)}" font-size="{typography["edge_label_size"]}" fill="#34445C">{esc(edge["label"])}</text></g>')
    parts.append('</g>')

    parts.append('<g id="layer-nodes">')
    for node in graph["nodes"]:
        layout = layouts[node["id"]]
        node_type = node["type"].casefold()
        fill = colors.get(node_type, colors["entity"])
        stroke_color = "#42638A" if node_type == "gene" else "#386C63" if node_type == "protein" else "#5C6880"
        radius = 28 if node_type == "cell" else 12
        parts.append(f'<g id="node-{xid(node["id"])}" data-entity-id="{xid(node["id"])}" data-entity-type="{esc(node["type"])}"><desc>{esc(evidence_desc(node["evidence"]))}</desc><rect id="shape-{xid(node["id"])}" x="{layout["x"]:.2f}" y="{layout["y"]:.2f}" width="{layout["w"]:.2f}" height="{layout["h"]:.2f}" rx="{radius}" fill="{fill}" stroke="{stroke_color}" stroke-width="1.8"/></g>')
    parts.append('</g>')
    parts.append('<g id="layer-labels">')
    for node in graph["nodes"]:
        layout = layouts[node["id"]]
        lines = layout["lines"]
        line_height = typography["label_size"] + 4
        start_y = layout["cy"] - (len(lines) - 1) * line_height / 2 + typography["label_size"] * 0.34
        italic = ' font-style="italic"' if node["type"].casefold() == "gene" or node.get("italic") else ""
        span_text = "".join(f'<tspan x="{layout["cx"]:.2f}" y="{start_y + index * line_height:.2f}">{esc(line)}</tspan>' for index, line in enumerate(lines))
        parts.append(f'<text id="label-{xid(node["id"])}" data-for="node-{xid(node["id"])}" text-anchor="middle" font-family="{esc(font.family)}" font-size="{typography["label_size"]}" fill="#172033"{italic}>{span_text}</text>')
    parts.extend(label_parts)
    parts.append('</g>')

    present = list(dict.fromkeys(edge["kind"] for edge in graph["edges"]))
    if present:
        legend_labels = {"activate": "Activation", "inhibit": "Inhibition", "bind": "Binding", "modify": "Modification", "transport": "Transport", "contain": "Containment", "sequence": "Sequence"}
        legend_x = width - 210
        legend_y = 105
        legend_height = 50 + len(present) * 42
        parts.append('<g id="layer-legend">')
        parts.append(f'<rect id="legend-background" x="{legend_x - 18}" y="{legend_y - 32}" width="195" height="{legend_height}" rx="8" fill="#FFFFFF" stroke="#D5DCE5"/><text id="legend-title" x="{legend_x}" y="{legend_y - 8}" font-family="{esc(font.family)}" font-size="{typography["legend_size"]}" font-weight="600" fill="#172033">Relationship encoding</text>')
        for index, kind in enumerate(present):
            y = legend_y + 24 + index * 42
            stroke, markers, _ = edge_style(kind)
            parts.append(f'<g id="legend-{kind}"><path id="legend-edge-{kind}" d="M {legend_x} {y} H {legend_x + 45}" fill="none" stroke="#34445C" {stroke} {markers}/><text id="legend-label-{kind}" x="{legend_x + 58}" y="{y + 5}" font-family="{esc(font.family)}" font-size="{typography["legend_size"]}" fill="#172033">{legend_labels[kind]}</text></g>')
        parts.append('</g>')
    else:
        parts.append('<g id="layer-legend"/>')
    parts.append('</svg>')
    layout_rows = [{"id": node_id, **values} for node_id, values in layouts.items()]
    info = {"width": width, "height": height, "layout": layout_rows, "data_map": [], "warnings": [], "renderer": "layered_barycentric_orthogonal_svg", "zone_count": len(zones)}
    return info, "\n".join(parts) + "\n"


def relative_luminance(hex_color: str) -> float:
    value = hex_color.lstrip("#")
    if len(value) != 6:
        return 0.5
    channels = [int(value[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    linear = [channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4 for channel in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def palette_assign(graph: dict[str, Any], palette: list[str]) -> tuple[dict[str, str], dict[str, Any]]:
    mapping: dict[str, str] = {}
    luminances: list[float] = []
    for index, series in enumerate(graph.get("series", [])):
        color = str(series.get("color") or palette[index % len(palette)])
        if index and not series.get("color"):
            current = relative_luminance(color)
            if abs(current - luminances[-1]) < 0.08:
                alternatives = [(min(abs(relative_luminance(candidate) - old) for old in luminances), candidate) for candidate in palette if candidate not in mapping.values()]
                if alternatives:
                    color = max(alternatives)[1]
        mapping[series["id"]] = color
        luminances.append(relative_luminance(color))
    differences = [abs(luminances[i] - luminances[i - 1]) for i in range(1, len(luminances))]
    check = {"check": "adjacent series grayscale luminance separation", "result": "pass" if all(value >= 0.05 for value in differences) else "warning", "minimum_adjacent_luminance_difference": min(differences) if differences else None, "mapping": mapping}
    return mapping, check


def nice_ticks(vmin: float, vmax: float, include_zero: bool = False) -> tuple[float, float, list[float]]:
    if include_zero:
        vmin, vmax = min(0, vmin), max(0, vmax)
    if math.isclose(vmin, vmax):
        padding = max(1.0, abs(vmin) * 0.1)
        vmin, vmax = vmin - padding, vmax + padding
    raw = (vmax - vmin) / 5
    magnitude = 10 ** math.floor(math.log10(raw)) if raw > 0 else 1
    residual = raw / magnitude
    step = (1 if residual <= 1 else 2 if residual <= 2 else 5 if residual <= 5 else 10) * magnitude
    low = math.floor(vmin / step) * step
    high = math.ceil(vmax / step) * step
    count = int(round((high - low) / step)) + 1
    ticks = [low + i * step for i in range(max(2, min(count, 12)))]
    return low, high, ticks


def number_text(value: float) -> str:
    if math.isclose(value, 0, abs_tol=1e-12):
        return "0"
    if abs(value) >= 10000 or abs(value) < 0.001:
        return f"{value:.2e}"
    return f"{value:.5g}"


def render_chart(graph: dict[str, Any], out: Path, font: FontManager, template: dict[str, Any]) -> tuple[dict[str, Any], str]:
    width, height = graph["width"], graph["height"]
    typo, layout = template["typography"], template["layout"]
    parts = svg_header(graph, font)
    parts.extend(['<g id="layer-background">', f'<rect id="background" x="0" y="0" width="{width}" height="{height}" fill="#FFFFFF"/>', '</g>', '<g id="layer-title">'])
    add_title(parts, graph, font, typo["title_size"])
    parts.append('</g>')
    series = graph["series"]
    colors, palette_check = palette_assign(graph, template["palette"])
    left = layout["left"]
    right = width - layout["right"] - (layout["legend_width"] if series else 0)
    top, bottom = layout["top"], height - layout["bottom"]
    plot_width, plot_height = right - left, bottom - top
    categories: list[Any] = []
    numeric_x = True
    for item in series:
        for point in item["rows"]:
            if not isinstance(point["x"], (int, float)):
                numeric_x = False
                if point["x"] not in categories:
                    categories.append(point["x"])
            elif not numeric_x and str(point["x"]) not in categories:
                categories.append(str(point["x"]))
    if not numeric_x:
        for item in series:
            for point in item["rows"]:
                value = str(point["x"]) if isinstance(point["x"], (int, float)) else point["x"]
                if value not in categories:
                    categories.append(value)
    all_y = [point["y"] - float(point.get("err", 0)) for item in series for point in item["rows"]] + [point["y"] + float(point.get("err", 0)) for item in series for point in item["rows"]]
    is_bar = any(item.get("chart_type", graph.get("chart_type", "bar")) == "bar" for item in series) or graph.get("chart_type") == "bar"
    y_min, y_max, y_ticks = nice_ticks(min(all_y), max(all_y), include_zero=is_bar)
    numeric_values = [float(point["x"]) for item in series for point in item["rows"] if isinstance(point["x"], (int, float))]
    x_min = x_max = 0.0
    x_ticks: list[float] = []
    if numeric_x:
        x_min, x_max, x_ticks = nice_ticks(min(numeric_values), max(numeric_values), include_zero=False)

    numeric_x_inset = 20 if plot_width > 80 else 4
    mark_y_inset = 0 if is_bar else min(12, plot_height * 0.03)

    def x_pos(value: Any) -> float:
        if numeric_x:
            return left + numeric_x_inset + (float(value) - x_min) / (x_max - x_min) * (plot_width - 2 * numeric_x_inset)
        value = str(value) if isinstance(value, (int, float)) else value
        return left + (categories.index(value) + 0.5) * plot_width / max(1, len(categories))

    def y_pos(value: float) -> float:
        return bottom - mark_y_inset - (value - y_min) / (y_max - y_min) * (plot_height - 2 * mark_y_inset)

    parts.append('<g id="layer-axes" stroke="#798697" fill="none">')
    parts.append(f'<path id="axis-lines" d="M {left} {top} V {bottom} H {right}" stroke="#526078" stroke-width="1.4"/>')
    for tick in y_ticks:
        y = y_pos(tick)
        parts.append(f'<path id="y-grid-{xid(number_text(tick))}" d="M {left} {y:.2f} H {right}" stroke="#DFE4EA" stroke-width="1"/>')
        parts.append(f'<path id="y-tick-{xid(number_text(tick))}" d="M {left - 6} {y:.2f} H {left}" stroke="#526078"/>')
    for tick in x_ticks:
        x = x_pos(tick)
        parts.append(f'<path id="x-grid-{xid(number_text(tick))}" d="M {x:.2f} {top} V {bottom}" stroke="#EEF1F5" stroke-width="1"/>')
    parts.append('</g>')
    parts.append('<g id="layer-tick-labels">')
    for tick in y_ticks:
        y = y_pos(tick)
        parts.append(f'<text id="y-tick-label-{xid(number_text(tick))}" x="{left - 11}" y="{y + 5:.2f}" text-anchor="end" font-family="{esc(font.family)}" font-size="{typo["tick_size"]}" fill="#34445C">{number_text(tick)}</text>')
    if numeric_x:
        for tick in x_ticks:
            x = x_pos(tick)
            parts.append(f'<text id="x-tick-label-{xid(number_text(tick))}" x="{x:.2f}" y="{bottom + 25}" text-anchor="middle" font-family="{esc(font.family)}" font-size="{typo["tick_size"]}" fill="#34445C">{number_text(tick)}</text>')
    else:
        for index, category in enumerate(categories):
            x = left + (index + 0.5) * plot_width / max(1, len(categories))
            lines = font.wrap(str(category), plot_width / max(1, len(categories)) - 8, typo["tick_size"])
            spans = "".join(f'<tspan x="{x:.2f}" y="{bottom + 24 + line * (typo["tick_size"] + 3)}">{esc(value)}</tspan>' for line, value in enumerate(lines))
            parts.append(f'<text id="x-category-{index + 1}" text-anchor="middle" font-family="{esc(font.family)}" font-size="{typo["tick_size"]}" fill="#34445C">{spans}</text>')
    parts.append('</g>')

    data_map: list[dict[str, Any]] = []
    parts.append('<g id="layer-data-marks">')
    value_labels: list[str] = []
    point_total = sum(len(item["rows"]) for item in series)
    if numeric_x:
        distinct_positions = sorted({x_pos(value) for value in numeric_values})
        gaps = [distinct_positions[index] - distinct_positions[index - 1] for index in range(1, len(distinct_positions)) if distinct_positions[index] > distinct_positions[index - 1]]
        group_width = min(140.0, min(gaps) * 0.74, 2 * (numeric_x_inset - 6)) if gaps else min(56.0, plot_width * 0.18, 2 * (numeric_x_inset - 6))
    else:
        group_width = plot_width / max(1, len(categories)) * 0.74
    bar_width = group_width / max(1, len(series))

    def mapped_row(mark_id: str, item: dict[str, Any], point: dict[str, Any]) -> dict[str, Any]:
        ev = point["evidence"]
        row = {"mark": mark_id, "series": item["name"], "x": point.get("x_raw", point["x"]), "y": point["y_raw"], "table": ev.get("table") or ev.get("source"), "column": ev.get("column") or ev.get("field"), "x_column": point.get("x_column"), "row": ev.get("row"), "value": point["y_raw"], "quote": ev.get("quote")}
        if point.get("err") is not None:
            row.update({"error": point.get("err_raw"), "error_column": point.get("error_column"), "error_label": point.get("error_label")})
        if point.get("n") is not None:
            row.update({"n": point.get("n"), "n_column": point.get("n_column")})
        return row

    def error_geometry(point: dict[str, Any], x: float, mark_id: str, color: str) -> str:
        if point.get("err") is None:
            return ""
        upper, lower = y_pos(point["y"] + point["err"]), y_pos(point["y"] - point["err"])
        description = evidence_desc(point["error_evidence"]) + f"\nError meaning: {point.get('error_label')}; header: {point.get('error_label_evidence', {}).get('quote', '')}"
        path = f"M {x:.2f} {upper:.2f} V {lower:.2f} M {x - 5:.2f} {upper:.2f} H {x + 5:.2f} M {x - 5:.2f} {lower:.2f} H {x + 5:.2f}"
        return f'<g id="error-group-{xid(mark_id)}"><desc>{esc(description)}</desc><path id="error-{xid(mark_id)}" d="{path}" fill="none" stroke="{color}" stroke-width="1.5"/></g>'

    for s_index, item in enumerate(series):
        chart_type = item.get("chart_type", graph.get("chart_type", "bar"))
        color = colors[item["id"]]
        rows = sorted(item["rows"], key=lambda point: x_pos(point["x"]))
        if chart_type in ("line", "scatter"):
            if chart_type == "line" and len(rows) > 1:
                path = " ".join(("M" if index == 0 else "L") + f" {x_pos(point['x']):.2f} {y_pos(point['y']):.2f}" for index, point in enumerate(rows))
                parts.append(f'<path id="series-line-{xid(item["id"])}" d="{path}" fill="none" stroke="{color}" stroke-width="2.4" stroke-linejoin="round"/>')
            for point in rows:
                x, y = x_pos(point["x"]), y_pos(point["y"])
                mark_id = point["id"]
                ev = point["evidence"]
                parts.append(error_geometry(point, x, mark_id, color))
                parts.append(f'<g id="mark-{xid(mark_id)}" data-series="{xid(item["id"])}"><desc>{esc(evidence_desc(ev))}</desc><circle id="point-{xid(mark_id)}" cx="{x:.2f}" cy="{y:.2f}" r="5" fill="{color}" stroke="#FFFFFF" stroke-width="1.2"/></g>')
                data_map.append(mapped_row(mark_id, item, point))
        else:
            for point in item["rows"]:
                category_center = x_pos(point["x"])
                x = category_center - group_width / 2 + s_index * bar_width + 1
                y_value = y_pos(point["y"])
                y_zero = y_pos(max(y_min, min(0, y_max)))
                y = min(y_value, y_zero)
                bar_height = max(1.0, abs(y_zero - y_value))
                mark_id = point["id"]
                ev = point["evidence"]
                parts.append(error_geometry(point, category_center - group_width / 2 + s_index * bar_width + bar_width / 2, mark_id, color))
                parts.append(f'<g id="mark-{xid(mark_id)}" data-series="{xid(item["id"])}"><desc>{esc(evidence_desc(ev))}</desc><rect id="bar-{xid(mark_id)}" x="{x:.2f}" y="{y:.2f}" width="{max(1, bar_width - 2):.2f}" height="{bar_height:.2f}" fill="{color}" fill-opacity="0.88"/></g>')
                data_map.append(mapped_row(mark_id, item, point))
        if point_total <= 45:
            for point in rows:
                x, y = x_pos(point["x"]), y_pos(point["y"])
                if chart_type not in ("line", "scatter"):
                    category_center = x_pos(point["x"])
                    x = category_center - group_width / 2 + s_index * bar_width + bar_width / 2
                if point.get("err") is not None:
                    y = y_pos(point["y"] + point["err"]) if point["y"] >= 0 else y_pos(point["y"] - point["err"])
                label_y = y - 8 if point["y"] >= 0 else y + 17
                value_labels.append(f'<text id="value-{xid(point["id"])}" x="{x:.2f}" y="{label_y:.2f}" text-anchor="middle" font-family="{esc(font.family)}" font-size="{typo["value_size"]}" fill="#34445C">{esc(point["y_raw"])}</text>')
    parts.append('</g>')
    parts.append('<g id="layer-data-labels">')
    parts.extend(value_labels)
    parts.append('</g>')

    def axis_text(axis: str, fallback: str) -> str:
        settings = graph.get("axes", {}).get(axis, {}) if isinstance(graph.get("axes"), dict) else {}
        label = str(settings.get("label") or fallback)
        unit = str(settings.get("unit") or "")
        return f"{label} [{unit}]" if unit and unit not in label else label

    x_label = axis_text("x", "Category" if not numeric_x else "X")
    y_label = axis_text("y", series[0]["name"] if len(series) == 1 else "Value")
    parts.append('<g id="layer-axis-labels">')
    parts.append(f'<text id="x-axis-title" x="{(left + right) / 2:.2f}" y="{height - 25}" text-anchor="middle" font-family="{esc(font.family)}" font-size="{typo["axis_size"]}" fill="#172033">{esc(x_label)}</text>')
    parts.append(f'<text id="y-axis-title" x="28" y="{(top + bottom) / 2:.2f}" text-anchor="middle" transform="rotate(-90 28 {(top + bottom) / 2:.2f})" font-family="{esc(font.family)}" font-size="{typo["axis_size"]}" fill="#172033">{esc(y_label)}</text>')
    parts.append('</g>')
    parts.append('<g id="layer-legend">')
    legend_y = top + 24
    for item in series:
        x, y = right + 28, legend_y
        lines = font.wrap(item["name"], layout["legend_width"] - 85, typo["legend_size"])
        error_labels = sorted({str(point.get("error_label")) for point in item["rows"] if point.get("err") is not None and point.get("error_label")})
        if len(error_labels) == 1:
            lines.extend(font.wrap(f"Error: {error_labels[0]}", layout["legend_width"] - 85, typo["legend_size"] - 1))
        color = colors[item["id"]]
        spans = "".join(f'<tspan x="{x + 28}" y="{y + 2 + line_index * (typo["legend_size"] + 4)}">{esc(line)}</tspan>' for line_index, line in enumerate(lines))
        parts.append(f'<g id="legend-series-{xid(item["id"])}"><desc>{esc(evidence_desc(item["evidence"]))}</desc><rect id="legend-swatch-{xid(item["id"])}" x="{x}" y="{y - 13}" width="18" height="18" rx="3" fill="{color}"/><text id="legend-label-{xid(item["id"])}" font-family="{esc(font.family)}" font-size="{typo["legend_size"]}" fill="#172033">{spans}</text></g>')
        legend_y += max(42, len(lines) * (typo["legend_size"] + 4) + 14)
    parts.append('</g>')
    parts.append('<g id="layer-annotations">')
    for annotation in graph.get("annotations", []):
        try:
            ax = float(annotation.get("x")) if annotation.get("x") is not None else 0.52
            ay = float(annotation.get("y")) if annotation.get("y") is not None else 0.12
            x = left + (ax * plot_width if 0 <= ax <= 1 else ax)
            y = top + (ay * plot_height if 0 <= ay <= 1 else ay)
        except (ValueError, TypeError):
            x, y = left + plot_width * 0.52, top + plot_height * 0.12
        parts.append(f'<g id="annotation-{xid(annotation["id"])}"><desc>{esc(evidence_desc(annotation["evidence"]))}</desc><rect id="annotation-bg-{xid(annotation["id"])}" x="{x - 7:.2f}" y="{y - 20:.2f}" width="{font.measure(annotation["text"], 15) + 14:.2f}" height="27" rx="4" fill="#FFFFFF" fill-opacity="0.94" stroke="#D5DCE5"/><text id="annotation-text-{xid(annotation["id"])}" x="{x:.2f}" y="{y:.2f}" font-family="{esc(font.family)}" font-size="15" fill="#172033">{esc(annotation["text"])}</text></g>')
    parts.append('</g>')
    parts.append('</svg>')
    warnings = []
    expected_errors = sum(1 for item in series for point in item["rows"] if point.get("err") is not None)
    info = {"width": width, "height": height, "plot_bounds": {"left": left, "right": right, "top": top, "bottom": bottom}, "layout": [], "data_map": data_map, "warnings": warnings, "renderer": "source_value_svg_chart", "palette_check": palette_check, "axis_scale": {"x": [x_min, x_max] if numeric_x else categories, "y": [y_min, y_max], "y_ticks": y_ticks, "x_ticks": x_ticks}, "point_count": point_total, "value_labels_rendered": point_total <= 45, "error_bars_rendered": expected_errors, "error_bars_expected": expected_errors, "unrendered_error_points": []}
    return info, "\n".join(parts) + "\n"


def render_figure(graph: dict[str, Any], out: str | Path, font: FontManager, template_dir: str | Path) -> tuple[dict[str, Any], str]:
    output = Path(out)
    output.mkdir(parents=True, exist_ok=True)
    template = load_template(graph["kind"], template_dir)
    if graph["kind"] == "chart":
        info, content = render_chart(graph, output, font, template)
    else:
        info, content = render_schematic(graph, output, font, template)
    (output / "figure.svg").write_text(content, encoding="utf-8", newline="\n")
    return info, content
