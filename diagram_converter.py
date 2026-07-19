"""Create Mermaid, PlantUML, and simple PNG diagrams from structured text."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


def _parse(description: str) -> tuple[list[tuple[str, str]], list[tuple[str, str, str]]]:
    nodes: list[tuple[str, str]] = []
    edges: list[tuple[str, str, str]] = []
    for line in description.splitlines():
        line = line.strip()
        edge = re.match(r"([\w.-]+)\s*(?:-->|->|=>)\s*([\w.-]+)(?:\s*[:|]\s*(.*))?$", line)
        node = re.match(r"(?:node\s+)?([\w.-]+)\s*[:=]\s*(.+)$", line, re.I)
        if edge:
            edges.append((edge.group(1), edge.group(2), edge.group(3) or ""))
        elif node:
            nodes.append((node.group(1), node.group(2)))
    return nodes, edges


def to_mermaid(description: str) -> str:
    nodes, edges = _parse(description)
    lines = ["flowchart TD"]
    lines.extend(f'    {node_id}["{label.replace(chr(34), chr(39))}"]' for node_id, label in nodes)
    lines.extend(f"    {source} -->|{label}| {target}" if label else f"    {source} --> {target}" for source, target, label in edges)
    return "\n".join(lines) + "\n"


def to_plantuml(description: str) -> str:
    nodes, edges = _parse(description)
    lines = ["@startuml", "skinparam shadowing false"]
    lines.extend(f'rectangle "{label.replace(chr(34), chr(39))}" as {node_id}' for node_id, label in nodes)
    lines.extend(f"{source} --> {target} : {label}" if label else f"{source} --> {target}" for source, target, label in edges)
    return "\n".join([*lines, "@enduml"]) + "\n"


def render_png(description: str, output_path: Path) -> None:
    from PIL import Image, ImageDraw

    nodes, edges = _parse(description)
    node_width, node_height, gap = 220, 72, 90
    image = Image.new("RGB", (1200, max(240, 140 + max(1, len(nodes)) * (node_height + gap))), "white")
    draw = ImageDraw.Draw(image)
    positions = {node_id: (80, 60 + index * (node_height + gap)) for index, (node_id, _) in enumerate(nodes)}
    for source, target, label in edges:
        if source in positions and target in positions:
            sx, sy, tx, ty = *positions[source], *positions[target]
            draw.line((sx + node_width, sy + node_height // 2, tx, ty + node_height // 2), fill="#2563eb", width=3)
            if label:
                draw.text(((sx + node_width + tx) // 2, (sy + ty) // 2), label, fill="#1f2937")
    for node_id, label in nodes:
        x, y = positions[node_id]
        draw.rounded_rectangle((x, y, x + node_width, y + node_height), radius=12, fill="#dbeafe", outline="#2563eb", width=3)
        draw.text((x + 14, y + 25), label[:28], fill="#111827")
    image.save(output_path, format="PNG")


def convert(description: str, output_dir: str | Path, stem: str = "diagram") -> dict[str, str]:
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    paths = {"mermaid": output / f"{stem}.mmd", "plantuml": output / f"{stem}.puml", "png": output / f"{stem}.png"}
    paths["mermaid"].write_text(to_mermaid(description), encoding="utf-8")
    paths["plantuml"].write_text(to_plantuml(description), encoding="utf-8")
    render_png(description, paths["png"])
    return {name: str(path) for name, path in paths.items()}


def main() -> None:
    parser = argparse.ArgumentParser(description="Convert a structured diagram description")
    parser.add_argument("description")
    parser.add_argument("--output-dir", default="diagrams")
    parser.add_argument("--stem", default="diagram")
    args = parser.parse_args()
    print(json.dumps(convert(args.description, args.output_dir, args.stem), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
