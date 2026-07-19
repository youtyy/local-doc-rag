"""Convert PDF, DOCX, PPTX, and XLSX files to Markdown."""
from __future__ import annotations

import argparse
import html
import re
from pathlib import Path
from typing import Callable

Progress = Callable[[int, int, str], None]


def _clean_text(text: str) -> str:
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", " ", text)
    return re.sub(r"[ \t]+", " ", text).strip()


def _table_markdown(rows: list[list[object]]) -> str:
    rows = [["" if cell is None else str(cell).replace("\n", " ").strip() for cell in row] for row in rows]
    rows = [row for row in rows if any(row)]
    if not rows:
        return ""
    width = max(len(row) for row in rows)
    rows = [row + [""] * (width - len(row)) for row in rows]
    escaped = [[cell.replace("|", "\\|") for cell in row] for row in rows]
    lines = ["| " + " | ".join(escaped[0]) + " |", "| " + " | ".join(["---"] * width) + " |"]
    lines.extend("| " + " | ".join(row) + " |" for row in escaped[1:])
    return "\n".join(lines)


def _notify(progress: Progress | None, current: int, total: int, label: str) -> None:
    if progress:
        progress(current, total, label)


def convert_pdf(path: Path, output_dir: Path, progress: Progress | None = None) -> str:
    import fitz
    import pdfplumber

    images_dir = output_dir / "images"
    images_dir.mkdir(parents=True, exist_ok=True)
    chunks = [f"---\ntitle: {path.stem}\nsource: {path.name}\nformat: pdf\n---\n"]
    with fitz.open(path) as document, pdfplumber.open(path) as plumber:
        for index, page in enumerate(document, 1):
            _notify(progress, index, len(document), f"PDF page {index}")
            chunks.append(f"\n<!-- Page {index} -->\n")
            text = _clean_text(page.get_text("text"))
            if text:
                chunks.append(text)
            for table in plumber.pages[index - 1].extract_tables() or []:
                table_markdown = _table_markdown(table)
                if table_markdown:
                    chunks.append(f"\n{table_markdown}\n")
            image_number = 0
            seen_xrefs: set[int] = set()
            for image in page.get_images(full=True):
                xref = image[0]
                if xref in seen_xrefs:
                    continue
                seen_xrefs.add(xref)
                try:
                    extracted = document.extract_image(xref)
                    width, height = extracted.get("width", 0), extracted.get("height", 0)
                    if width < 100 or height < 100 or width * height < 10_000:
                        continue
                    image_number += 1
                    suffix = extracted.get("ext", "png")
                    filename = f"page_{index}_image_{image_number}.{suffix}"
                    (images_dir / filename).write_bytes(extracted["image"])
                    chunks.append(f"\n![Page {index} image {image_number}](images/{filename})\n")
                except Exception:
                    continue
    return "\n".join(chunks)


def convert_docx(path: Path, output_dir: Path, progress: Progress | None = None) -> str:
    from docx import Document

    document = Document(path)
    chunks = [f"---\ntitle: {path.stem}\nsource: {path.name}\nformat: docx\n---\n"]
    total = max(len(document.paragraphs) + len(document.tables), 1)
    current = 0
    for paragraph in document.paragraphs:
        current += 1
        _notify(progress, current, total, "DOCX paragraph")
        text = _clean_text(paragraph.text)
        if not text:
            continue
        if paragraph.style.name.lower().startswith("heading"):
            match = re.search(r"(\d+)", paragraph.style.name)
            chunks.append(f"\n{'#' * min(int(match.group(1)) if match else 1, 6)} {text}\n")
        else:
            chunks.append(f"\n{text}\n")
    for table in document.tables:
        current += 1
        _notify(progress, current, total, "DOCX table")
        table_markdown = _table_markdown([[cell.text for cell in row.cells] for row in table.rows])
        if table_markdown:
            chunks.append(f"\n{table_markdown}\n")
    return "\n".join(chunks)


def convert_pptx(path: Path, output_dir: Path, progress: Progress | None = None) -> str:
    from pptx import Presentation

    presentation = Presentation(path)
    chunks = [f"---\ntitle: {path.stem}\nsource: {path.name}\nformat: pptx\n---\n"]
    for index, slide in enumerate(presentation.slides, 1):
        _notify(progress, index, max(len(presentation.slides), 1), f"PPTX slide {index}")
        chunks.append(f"\n## Slide {index}\n")
        for shape in slide.shapes:
            if hasattr(shape, "text") and shape.text.strip():
                chunks.append(_clean_text(shape.text))
    return "\n".join(chunks)


def convert_xlsx(path: Path, output_dir: Path, progress: Progress | None = None) -> str:
    from openpyxl import load_workbook

    workbook = load_workbook(path, data_only=True, read_only=True)
    chunks = [f"---\ntitle: {path.stem}\nsource: {path.name}\nformat: xlsx\n---\n"]
    try:
        for index, sheet in enumerate(workbook.worksheets, 1):
            _notify(progress, index, len(workbook.worksheets), f"XLSX sheet {sheet.title}")
            table_markdown = _table_markdown([list(row) for row in sheet.iter_rows(values_only=True)])
            if table_markdown:
                chunks.append(f"\n## Sheet: {html.escape(sheet.title)}\n\n{table_markdown}\n")
    finally:
        workbook.close()
    return "\n".join(chunks)


CONVERTERS = {".pdf": convert_pdf, ".docx": convert_docx, ".pptx": convert_pptx, ".xlsx": convert_xlsx}


def convert_file(source: str | Path, output_dir: str | Path | None = None, progress: Progress | None = None) -> Path:
    path = Path(source).resolve()
    output = Path(output_dir).resolve() if output_dir else path.parent
    output.mkdir(parents=True, exist_ok=True)
    try:
        converter = CONVERTERS[path.suffix.lower()]
    except KeyError as exc:
        raise ValueError(f"Unsupported file type: {path.suffix}") from exc
    markdown = converter(path, output, progress)
    target = output / f"{path.stem}.md"
    if target.exists():
        target = output / f"{path.stem}_{path.suffix[1:]}.md"
    target.write_text(markdown.strip() + "\n", encoding="utf-8")
    return target


def main() -> None:
    parser = argparse.ArgumentParser(description="Convert office documents to Markdown")
    parser.add_argument("source", type=Path)
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    convert_file(args.source, args.output_dir, lambda current, total, label: print(f"[{current}/{total}] {label}"))


if __name__ == "__main__":
    main()
