"""SVG -> PDF -> 200 dpi PNG export with recorded, honest fallbacks."""
from __future__ import annotations

import importlib.util
import shutil
import subprocess
from pathlib import Path
from typing import Any


def _run(command: list[str], timeout: int = 120) -> tuple[bool, str]:
    try:
        proc = subprocess.run(command, capture_output=True, timeout=timeout, check=False)
        detail = (proc.stderr or proc.stdout).decode("utf-8", errors="replace").strip()
        return proc.returncode == 0, detail[:1000]
    except (OSError, subprocess.SubprocessError) as exc:
        return False, f"{type(exc).__name__}: {exc}"


def export_figure(svg_path: str | Path, out: str | Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    svg = Path(svg_path).resolve()
    output = Path(out).resolve()
    pdf = output / "figure.pdf"
    png = output / "figure.png"
    for stale in (pdf, png):
        if stale.is_file():
            stale.unlink()
    checks: list[dict[str, Any]] = []
    pdf_method = None

    if importlib.util.find_spec("cairosvg"):
        try:
            import cairosvg  # type: ignore
            cairosvg.svg2pdf(url=str(svg), write_to=str(pdf), dpi=96)
            ok = pdf.is_file() and pdf.stat().st_size > 500
            detail = "CairoSVG PDF export completed" if ok else "CairoSVG returned without a valid PDF"
        except Exception as exc:
            ok, detail = False, f"{type(exc).__name__}: {exc}"
        checks.append({"check": "export PDF via cairosvg", "result": "pass" if ok else "fail", "detail": detail})
        if ok:
            pdf_method = "cairosvg"
    else:
        checks.append({"check": "export PDF via cairosvg", "result": "unavailable", "detail": "Python module cairosvg not installed"})

    if not pdf_method and shutil.which("rsvg-convert"):
        ok, detail = _run(["rsvg-convert", "-f", "pdf", "-o", str(pdf), str(svg)])
        ok = ok and pdf.is_file() and pdf.stat().st_size > 500
        checks.append({"check": "export PDF via rsvg-convert", "result": "pass" if ok else "fail", "detail": detail})
        if ok:
            pdf_method = "rsvg-convert"
    else:
        checks.append({"check": "export PDF via rsvg-convert", "result": "unavailable", "detail": "command not found or earlier export succeeded"})

    if not pdf_method:
        office = shutil.which("libreoffice") or shutil.which("soffice")
        if office:
            ok, detail = _run([office, "--headless", "--convert-to", "pdf", "--outdir", str(output), str(svg)], 150)
            ok = ok and pdf.is_file() and pdf.stat().st_size > 500
            checks.append({"check": "export PDF via libreoffice", "result": "pass" if ok else "fail", "detail": detail})
            if ok:
                pdf_method = "libreoffice"
        else:
            checks.append({"check": "export PDF via libreoffice", "result": "unavailable", "detail": "libreoffice/soffice not installed"})

    if not pdf_method and importlib.util.find_spec("fitz"):
        try:
            import fitz  # type: ignore
            document = fitz.open(str(svg))
            converted = document.convert_to_pdf()
            pdf.write_bytes(converted)
            document.close()
            ok = pdf.is_file() and pdf.stat().st_size > 500
            detail = "PyMuPDF SVG to PDF conversion completed"
        except Exception as exc:
            ok, detail = False, f"{type(exc).__name__}: {exc}"
        checks.append({"check": "export PDF via pymupdf", "result": "pass" if ok else "fail", "detail": detail})
        if ok:
            pdf_method = "pymupdf"
    elif not pdf_method:
        checks.append({"check": "export PDF via pymupdf", "result": "unavailable", "detail": "Python module fitz not installed"})

    png_method = None
    if pdf.is_file() and shutil.which("pdftoppm"):
        stem = output / "figure"
        ok, detail = _run(["pdftoppm", "-f", "1", "-l", "1", "-singlefile", "-r", "200", "-png", str(pdf), str(stem)], 150)
        ok = ok and png.is_file() and png.stat().st_size > 1024
        checks.append({"check": "render 200 dpi PNG via pdftoppm", "result": "pass" if ok else "fail", "detail": detail})
        if ok:
            png_method = "pdftoppm@200dpi"
    else:
        checks.append({"check": "render 200 dpi PNG via pdftoppm", "result": "unavailable", "detail": "pdftoppm not installed or PDF unavailable"})

    if not png_method and pdf.is_file() and importlib.util.find_spec("fitz"):
        try:
            import fitz  # type: ignore
            document = fitz.open(str(pdf))
            page = document[0]
            pixmap = page.get_pixmap(matrix=fitz.Matrix(200 / 72, 200 / 72), alpha=False)
            pixmap.save(str(png))
            document.close()
            ok = png.is_file() and png.stat().st_size > 1024
            detail = "PyMuPDF rendered first PDF page at 200 dpi"
        except Exception as exc:
            ok, detail = False, f"{type(exc).__name__}: {exc}"
        checks.append({"check": "render 200 dpi PNG via pymupdf", "result": "pass" if ok else "fail", "detail": detail})
        if ok:
            png_method = "pymupdf@200dpi"
    elif not png_method:
        checks.append({"check": "render 200 dpi PNG via pymupdf", "result": "unavailable", "detail": "fitz not installed or PDF unavailable"})

    if not png_method and importlib.util.find_spec("cairosvg"):
        try:
            import cairosvg  # type: ignore
            cairosvg.svg2png(url=str(svg), write_to=str(png), dpi=200)
            ok = png.is_file() and png.stat().st_size > 1024
            detail = "CairoSVG direct PNG fallback at 200 dpi"
        except Exception as exc:
            ok, detail = False, f"{type(exc).__name__}: {exc}"
        checks.append({"check": "render PNG directly via cairosvg", "result": "pass" if ok else "fail", "detail": detail})
        if ok:
            png_method = "cairosvg-direct@200dpi"

    artifact = {"editable_source": svg.name if svg.is_file() else None, "exports": [name for name, exists in (("figure.pdf", pdf.is_file()), ("figure.png", png.is_file())) if exists], "preview": png.name if png.is_file() else pdf.name if pdf.is_file() else None, "pdf_method": pdf_method, "png_method": png_method, "png_dpi": 200 if png_method else None}
    return artifact, checks
