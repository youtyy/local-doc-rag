"""Generate synthetic office documents for local smoke testing."""
from __future__ import annotations

import argparse
from pathlib import Path

from diagram_converter import convert


def generate(output_dir: Path) -> None:
    from docx import Document
    from openpyxl import Workbook
    from pptx import Presentation

    output_dir.mkdir(parents=True, exist_ok=True)
    document = Document()
    document.add_heading("Knowledge Base Test Document", level=1)
    document.add_paragraph("This synthetic document tests headings, paragraphs, and table extraction.")
    table = document.add_table(rows=1, cols=3)
    for cell, value in zip(table.rows[0].cells, ["Component", "Voltage", "Purpose"]):
        cell.text = value
    for row in [("DDR_VDDO", "1.3V", "DDR I/O supply"), ("DDR_VDDC", "0.88V", "DDR core supply")]:
        for cell, value in zip(table.add_row().cells, row):
            cell.text = value
    document.save(output_dir / "sample.docx")

    presentation = Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[1])
    slide.shapes.title.text = "RAG Pipeline Test"
    slide.placeholders[1].text = "Ingest -> Chunk -> Retrieve -> Rerank"
    presentation.save(output_dir / "sample.pptx")

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Power Supplies"
    sheet.append(["Component", "Voltage", "Notes"])
    sheet.append(["DDR_VDDO", 1.3, "DDR I/O supply"])
    sheet.append(["DDR_VDDC", 0.88, "DDR core supply"])
    workbook.save(output_dir / "sample.xlsx")

    convert("User: User\nAgent: Agent\nKnowledgeBase: Knowledge Base\nUser --> Agent: query\nAgent --> KnowledgeBase: retrieve", output_dir / "diagram", "sample_diagram")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate synthetic documents for local testing")
    parser.add_argument("--output-dir", type=Path, default=Path("generated-samples"))
    generate(parser.parse_args().output_dir)
