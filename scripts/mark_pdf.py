#!/usr/bin/env python3
"""Create a static PDF with vector callouts on the unaltered full-page renders from pdf_pages.py."""
import argparse
import hashlib
import json
import math
from io import BytesIO
from pathlib import Path

try:
    from reportlab.pdfgen import canvas
    from reportlab.lib.utils import ImageReader
    from reportlab.lib.colors import HexColor
except ImportError:
    raise SystemExit("Use a Python environment with reportlab and Pillow.")

COLORS = {"red": "#c62737", "blue": "#125fa4", "green": "#05715a", "purple": "#743a9f"}


def draw_mark(c, mark, w, h, pw, ph):
    def xy(x, y):
        if not (0 <= x <= pw and 0 <= y <= ph):
            raise ValueError("Point outside page")
        return x * w / pw, (ph - y) * h / ph

    color = HexColor(COLORS[mark["color"]])
    c.setFillColor(color)
    c.setStrokeColor(color)
    c.setLineWidth(0.9)
    if not (mark.get("boxes") or mark.get("arrow") or mark.get("label")):
        raise ValueError("Empty mark")
    for x0, y0, x1, y1 in mark.get("boxes", []):
        x, y = xy(x0, y1)
        X, Y = xy(x1, y0)
        if x >= X or y >= Y:
            raise ValueError("Use left, top, right, bottom in rendered pixels")
        c.rect(x, y, X - x, Y - y, fill=0, stroke=1)
    if "arrow" in mark:
        x0, y0, x1, y1 = mark["arrow"]
        x, y = xy(x0, y0)
        X, Y = xy(x1, y1)
        if math.hypot(X - x, Y - y) < 5:
            raise ValueError("Arrow shorter than 5 pt")
        c.line(x, y, X, Y)
        a = math.atan2(y - Y, x - X)
        for t in (a - 0.5, a + 0.5):
            c.line(X, Y, X + 4 * math.cos(t), Y + 4 * math.sin(t))
    if "label" in mark:
        x, y, s = mark["label"]
        if not s or not s.isascii() or not s.isprintable():
            raise ValueError("Use printable ASCII for short math or evidence labels")
        X, Y = xy(x, y)
        c.setFont("Helvetica-Bold", 9)
        if X + c.stringWidth(s, "Helvetica-Bold", 9) > w or Y + 9 > h or Y < 2:
            raise ValueError("Label clipped")
        c.drawString(X, Y, s)


def make(index, spec, target):
    data = json.loads(index.read_text(encoding="utf-8"))
    plan = json.loads(spec.read_text(encoding="utf-8"))
    if (plan["sha256"], plan["dpi"]) != (data["sha256"], data["dpi"]):
        raise ValueError("PDF or DPI does not match annotation plan")
    annotations = {}
    for m in plan["marks"]:
        annotations.setdefault(m["page"], []).append(m)
    pages = {p["page"]: p for p in data["pages"]}
    if not annotations or not set(annotations) <= pages.keys():
        raise ValueError("Select at least one exported page. Check page numbers.")
    output = BytesIO()
    c = canvas.Canvas(output, pageCompression=1)
    c.setTitle("Annotated evidence | " + data["sha256"][:12])
    for n in sorted(annotations):
        entry = pages[n]
        path = index.parent / f"p{n:04}.png"
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Missing original page render {n}")
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != entry["png_sha256"]:
            raise ValueError(f"Changed page render {n}")
        img = ImageReader(BytesIO(raw))
        w, h = entry["size_pt"]
        pw, ph = img.getSize()
        if [pw, ph] != entry["size_px"]:
            raise ValueError("Image dimensions changed")
        c.setPageSize((w, h))
        c.drawImage(img, 0, 0, width=w, height=h)
        for mark in annotations[n]:
            draw_mark(c, mark, w, h, pw, ph)
        c.showPage()
    c.save()
    with target.open("xb") as f:
        f.write(output.getvalue())
    print("PDF page order in source:", sorted(annotations))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("pages_json", "marks_json", "out_pdf"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    try:
        make(args.pages_json, args.marks_json, args.out_pdf)
    except (ValueError, OSError, KeyError, TypeError, AttributeError) as exc:
        parser.error(str(exc))
