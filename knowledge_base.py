"""Dependency-light hybrid retrieval for local Markdown and office documents."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable, Protocol

from document_pipeline import convert_file


def tokenize(text: str) -> list[str]:
    return re.findall(r"[A-Za-z0-9_]+|[\u4e00-\u9fff]", text.lower())


@dataclass
class Chunk:
    id: str
    source: str
    text: str
    page: str = ""


class EmbeddingProvider(Protocol):
    def embed(self, texts: list[str]) -> list[list[float]]: ...


class HashEmbedding:
    """Deterministic offline embedding; replace through EmbeddingProvider if needed."""

    def __init__(self, dimensions: int = 256):
        self.dimensions = dimensions

    def embed(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for text in texts:
            vector = [0.0] * self.dimensions
            for token in tokenize(text):
                index = int.from_bytes(hashlib.blake2b(token.encode(), digest_size=8).digest(), "big") % self.dimensions
                vector[index] += 1.0
            norm = math.sqrt(sum(value * value for value in vector)) or 1.0
            vectors.append([value / norm for value in vector])
        return vectors


def _cosine(left: list[float], right: list[float]) -> float:
    return sum(a * b for a, b in zip(left, right))


def _chunk_markdown(text: str, source: str, size: int = 900, overlap: int = 120) -> list[Chunk]:
    pages = re.split(r"(?=<!--\s*Page\s+\d+\s*-->)", text, flags=re.IGNORECASE)
    chunks: list[Chunk] = []
    for page_index, page_text in enumerate(pages, 1):
        match = re.search(r"Page\s+(\d+)", page_text, re.IGNORECASE)
        page = match.group(1) if match else str(page_index)
        clean = page_text.strip()
        if not clean:
            continue
        start = 0
        while start < len(clean):
            end = min(len(clean), start + size)
            if end < len(clean):
                boundary = max(clean.rfind("\n", start, end), clean.rfind("。", start, end), clean.rfind(".", start, end))
                if boundary > start + size // 2:
                    end = boundary + 1
            body = clean[start:end].strip()
            if body:
                chunk_id = hashlib.sha1(f"{source}:{page}:{start}".encode()).hexdigest()[:16]
                chunks.append(Chunk(chunk_id, source, body, page))
            if end >= len(clean):
                break
            start = max(end - overlap, start + 1)
    return chunks


class LexicalReranker:
    def score(self, query: str, text: str) -> float:
        query_terms, text_terms = set(tokenize(query)), tokenize(text)
        if not query_terms or not text_terms:
            return 0.0
        return sum(text_terms.count(term) for term in query_terms) / math.sqrt(len(text_terms))


class HybridKnowledgeBase:
    def __init__(self, root: str | Path, embedder: EmbeddingProvider | None = None):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.db_path = self.root / "index.json"
        self.embedder = embedder or HashEmbedding()
        self.reranker = LexicalReranker()
        self.chunks: list[Chunk] = []
        self.vectors: list[list[float]] = []
        self._load()

    def _load(self) -> None:
        if not self.db_path.exists():
            return
        data = json.loads(self.db_path.read_text(encoding="utf-8"))
        self.chunks = [Chunk(**item) for item in data.get("chunks", [])]
        self.vectors = data.get("vectors", [])

    def _save(self) -> None:
        payload = {"chunks": [asdict(chunk) for chunk in self.chunks], "vectors": self.vectors}
        self.db_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    def add_markdown(self, text: str, source: str) -> int:
        existing = {chunk.id for chunk in self.chunks}
        new_chunks = [chunk for chunk in _chunk_markdown(text, source) if chunk.id not in existing]
        self.chunks.extend(new_chunks)
        self.vectors.extend(self.embedder.embed([chunk.text for chunk in new_chunks]))
        self._save()
        return len(new_chunks)

    def build(self, paths: Iterable[str | Path]) -> int:
        total = 0
        for source in paths:
            path = Path(source)
            if path.suffix.lower() != ".md":
                path = convert_file(path, self.root / "documents")
            total += self.add_markdown(path.read_text(encoding="utf-8"), path.name)
        return total

    def _bm25(self, query: str) -> list[float]:
        query_terms = tokenize(query)
        documents = [tokenize(chunk.text) for chunk in self.chunks]
        if not documents:
            return []
        average_length = sum(map(len, documents)) / len(documents) or 1.0
        frequency = {term: sum(term in document for document in documents) for term in set(query_terms)}
        scores = []
        for document in documents:
            score = 0.0
            for term in query_terms:
                count = document.count(term)
                if not count:
                    continue
                inverse_frequency = math.log(1 + (len(documents) - frequency[term] + 0.5) / (frequency[term] + 0.5))
                score += inverse_frequency * count * 2.2 / (count + 1.2 * (0.75 + 0.25 * len(document) / average_length))
            scores.append(score)
        return scores

    def query(self, query: str, top_k: int = 5) -> list[dict]:
        if not self.chunks:
            return []
        bm25 = self._bm25(query)
        dense = [_cosine(self.embedder.embed([query])[0], vector) for vector in self.vectors]
        ranks = [sorted(range(len(self.chunks)), key=lambda index: scores[index], reverse=True) for scores in (bm25, dense)]
        fused: dict[int, float] = {}
        for ranking in ranks:
            for rank, index in enumerate(ranking):
                fused[index] = fused.get(index, 0.0) + 1 / (61 + rank)
        candidates = sorted(fused, key=fused.get, reverse=True)[: max(top_k * 3, top_k)]
        selected = sorted(candidates, key=lambda index: (self.reranker.score(query, self.chunks[index].text), fused[index]), reverse=True)[:top_k]
        return [{"score": round(fused[index], 6), "bm25": round(bm25[index], 6), "dense": round(dense[index], 6), **asdict(self.chunks[index])} for index in selected]


def main() -> None:
    parser = argparse.ArgumentParser(description="Build and query a hybrid local document index")
    commands = parser.add_subparsers(dest="command", required=True)
    build = commands.add_parser("build")
    build.add_argument("root")
    build.add_argument("files", nargs="+")
    query = commands.add_parser("query")
    query.add_argument("root")
    query.add_argument("text")
    query.add_argument("--top-k", type=int, default=5)
    test = commands.add_parser("test")
    test.add_argument("root")
    args = parser.parse_args()
    kb = HybridKnowledgeBase(args.root)
    if args.command == "build":
        print(json.dumps({"chunks_added": kb.build(args.files)}, ensure_ascii=False))
    elif args.command == "query":
        sys.stdout.buffer.write(json.dumps(kb.query(args.text, args.top_k), ensure_ascii=False, indent=2).encode("utf-8"))
    else:
        assert len(kb.chunks) == len(kb.vectors)
        print(json.dumps({"status": "ok", "chunks": len(kb.chunks)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
