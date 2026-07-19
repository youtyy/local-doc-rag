"""Build an opt-in, local source-code index with conservative exclusions."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path

EXTENSIONS = {".c", ".h", ".cpp", ".cc", ".hpp", ".py", ".ts", ".tsx", ".js", ".jsx", ".java", ".go", ".rs", ".cs"}
SKIP_PARTS = {".git", "obj", "debug", "release", "node_modules", "__pycache__", "build", "dist", ".venv", "venv", "site-packages", "install", "vendor", "libraries"}
SECRET_NAMES = {".env", "id_rsa", "credentials", "secrets"}
CONTROL_WORDS = {"if", "for", "while", "switch", "catch", "return", "sizeof"}


@dataclass
class CodeChunk:
    id: str
    path: str
    language: str
    symbol: str
    kind: str
    line: int
    text: str


@dataclass
class CallEdge:
    caller: str
    callee: str
    path: str
    line: int


def language(path: Path) -> str:
    names = {".py": "python", ".ts": "typescript", ".tsx": "typescript", ".js": "javascript", ".jsx": "javascript", ".c": "c", ".h": "c", ".cpp": "cpp", ".cc": "cpp", ".hpp": "cpp", ".java": "java", ".go": "go", ".rs": "rust", ".cs": "csharp"}
    return names.get(path.suffix.lower(), "text")


def safe_source(path: Path) -> bool:
    parts = {part.lower() for part in path.parts}
    return path.suffix.lower() in EXTENSIONS and not parts.intersection(SKIP_PARTS) and path.name.lower() not in SECRET_NAMES


def symbols(text: str, lang: str) -> list[tuple[str, str, int, int]]:
    patterns = {
        "python": r"(?m)^(?:\s*)(def|class)\s+([A-Za-z_]\w*)\s*",
        "typescript": r"(?m)^\s*(?:export\s+)?(?:async\s+)?(?:function|class|interface)\s+([A-Za-z_]\w*)",
        "javascript": r"(?m)^\s*(?:export\s+)?(?:async\s+)?(?:function|class)\s+([A-Za-z_]\w*)",
        "c": r"(?m)^\s*(?:static\s+|inline\s+|extern\s+|unsigned\s+|const\s+|struct\s+|void\s+|int\s+|char\s+|float\s+|double\s+|bool\s+|[A-Za-z_]\w*\s+)+([A-Za-z_]\w*)\s*\([^;{}]*\)\s*\{",
        "cpp": r"(?m)^\s*(?:static\s+|inline\s+|virtual\s+|const\s+|unsigned\s+|[A-Za-z_:<>]+\s+)+([A-Za-z_]\w*)\s*\([^;{}]*\)\s*\{",
    }
    pattern = patterns.get(lang)
    if not pattern:
        return []
    found = []
    for match in re.finditer(pattern, text):
        name = match.group(2) if lang == "python" else match.group(1)
        kind = match.group(1) if lang == "python" else "symbol"
        found.append((name, kind, text.count("\n", 0, match.start()) + 1, match.start()))
    return found


def build(root: str | Path, output: str | Path, max_files: int | None = None) -> dict:
    root = Path(root).resolve()
    files = sorted(path for path in root.rglob("*") if path.is_file() and safe_source(path))
    if max_files:
        files = files[:max_files]
    chunks: list[CodeChunk] = []
    edges: list[CallEdge] = []
    all_names: set[str] = set()
    parsed: list[tuple[Path, str, str, list[tuple[str, str, int, int]]]] = []
    for path in files:
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        lang = language(path)
        found = symbols(text, lang)
        all_names.update(name for name, _, _, _ in found if name not in CONTROL_WORDS)
        parsed.append((path, str(path.relative_to(root)), text, found))
    for path, relative_path, text, found in parsed:
        boundaries = found or [(path.stem, "file", 1, 0)]
        for index, (name, kind, line, start) in enumerate(boundaries):
            end = boundaries[index + 1][3] if index + 1 < len(boundaries) else len(text)
            body = text[start:end].strip()[:5000]
            chunks.append(CodeChunk(hashlib.sha1(f"{relative_path}:{line}:{name}".encode()).hexdigest()[:16], relative_path, language(path), name, kind, line, body))
            for call in re.finditer(r"\b([A-Za-z_]\w*)\s*\(", body):
                callee = call.group(1)
                if callee in all_names and callee != name and callee not in CONTROL_WORDS:
                    edges.append(CallEdge(name, callee, relative_path, line + body.count("\n", 0, call.start())))
    target = Path(output)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps({"root": str(root), "files": len(files), "chunks": [asdict(chunk) for chunk in chunks], "edges": [asdict(edge) for edge in edges]}, ensure_ascii=False), encoding="utf-8")
    return {"root": str(root), "files": len(files), "chunks": len(chunks), "edges": len(edges), "output": str(target)}


def query(index_path: str | Path, text: str, top_k: int = 5) -> list[dict]:
    data = json.loads(Path(index_path).read_text(encoding="utf-8"))
    terms = set(re.findall(r"[A-Za-z_]\w*|[\u4e00-\u9fff]", text.lower()))
    scored = []
    for chunk in data.get("chunks", []):
        body = (chunk["symbol"] + " " + chunk["path"] + " " + chunk["text"]).lower()
        score = sum(body.count(term) for term in terms)
        if score:
            scored.append((score, chunk))
    return [{"score": score, **chunk} for score, chunk in sorted(scored, key=lambda item: item[0], reverse=True)[:top_k]]


def main() -> None:
    parser = argparse.ArgumentParser(description="Build and query a local source-code index")
    commands = parser.add_subparsers(dest="command", required=True)
    build_parser = commands.add_parser("build")
    build_parser.add_argument("root")
    build_parser.add_argument("output")
    build_parser.add_argument("--max-files", type=int)
    query_parser = commands.add_parser("query")
    query_parser.add_argument("index")
    query_parser.add_argument("text")
    query_parser.add_argument("--top-k", type=int, default=5)
    args = parser.parse_args()
    if args.command == "build":
        print(json.dumps(build(args.root, args.output, args.max_files), ensure_ascii=False, indent=2))
    else:
        print(json.dumps(query(args.index, args.text, args.top_k), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
