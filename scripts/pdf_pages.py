#!/usr/bin/env python3
"""Render unmodified pages and export text plus optional embedded raster fingerprints."""
import argparse
import hashlib
import json
import math
from pathlib import Path

from inventory import digest

try:
    import pypdfium2 as pdf
    from PIL import Image
except ImportError:
    raise SystemExit("Use a Python environment with pypdfium2 and Pillow, e.g. the bundled PDF runtime.")


def selection(spec, total):
    if spec is None:
        return range(1, total + 1)
    pages = set()
    for part in spec.split(","):
        ends = part.split("-")
        if len(ends) > 2 or not all(s.isdecimal() for s in ends):
            raise ValueError("Use 1-based page numbers, e.g. 1,3-5")
        lo, hi = int(ends[0]), int(ends[-1])
        if not 1 <= lo <= hi <= total:
            raise ValueError(f"Invalid page range {part} for {total} pages")
        pages.update(range(lo, hi + 1))
    return sorted(pages)


def fingerprints(page):
    # Same decoded pixels need not have the same appearance after masks or transforms.
    for obj in page.get_objects(filter=[pdf.raw.FPDF_PAGEOBJ_IMAGE]):
        row = {}
        try:
            w, h = obj.get_px_size()
            row["width"], row["height"] = w, h
            row["bounds_pdf"] = list(obj.get_bounds())
            if w * h > 32_000_000:
                row["skipped"] = "large raster"
            else:
                bitmap = obj.get_bitmap(render=False)
                try:
                    rgba = bitmap.to_pil().convert("RGBA")
                    row["rgba_sha256"] = hashlib.sha256(rgba.tobytes()).hexdigest()
                finally:
                    bitmap.close()
        except Exception as exc:
            row["error"] = str(exc)
        yield row


def export(page, n, args):
    stem = f"p{n:04}"
    w, h = page.get_size()
    scale = args.dpi / 72
    result = {"page": n, "size_pt": [w, h]}
    if math.ceil(w * scale) * math.ceil(h * scale) > 40_000_000:
        result["render_error"] = "large page, reduce --dpi"
    else:
        bitmap = page.render(scale=scale)
        try:
            image = bitmap.to_pil()
            image.save(args.out / (stem + ".png"))
            result["png"] = stem + ".png"
            result["png_sha256"] = digest(args.out / result["png"])
            result["size_px"] = list(image.size)
        finally:
            bitmap.close()
    try:
        textpage = page.get_textpage()
        try:
            text = textpage.get_text_bounded()
        finally:
            textpage.close()
        (args.out / (stem + ".txt")).write_text(text, encoding="utf-8")
        result.update(text=stem + ".txt", chars=len(text.strip()))
    except Exception as exc:
        result["text_error"] = str(exc)
    if args.images:
        result["rasters"] = list(fingerprints(page))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path, help="new directory, must not exist")
    parser.add_argument("--pages", help="e.g. 1,3-5 (PDF order, default all)")
    parser.add_argument("--dpi", type=int, default=144)
    parser.add_argument("--images", action="store_true", help="fingerprint decoded raster objects")
    args = parser.parse_args()
    if not 24 <= args.dpi <= 600:
        parser.error("Choose a DPI between 24 and 600")
    try:
        path = args.source.expanduser().resolve(strict=True)
        if not path.is_file():
            parser.error("Expected one PDF")
        with pdf.PdfDocument(path) as doc:
            numbers = selection(args.pages, len(doc))
            manifest = {"source": str(path), "sha256": digest(path), "total_pages": len(doc),
                        "dpi": args.dpi, "pypdfium2": str(pdf.PYPDFIUM_INFO), "pages": []}
            args.out.mkdir(parents=True, exist_ok=False)
            failed = []
            for n in numbers:
                try:
                    page = doc[n - 1]
                    try:
                        row = export(page, n, args)
                    finally:
                        page.close()
                except Exception as exc:
                    row = {"page": n, "error": str(exc)}
                manifest["pages"].append(row)
                if any(k.endswith("error") for k in row) or any(
                    "error" in r or "skipped" in r for r in row.get("rasters", [])
                ):
                    failed.append(n)
        index = args.out / "pages.json"
        index.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(index)
        if failed:
            raise SystemExit(f"Partial export, inspect pages {failed}")
    except (ValueError, OSError, pdf.PdfiumError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
