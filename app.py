"""FastAPI service for local document ingestion, retrieval, and diagrams."""
from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from pydantic import BaseModel, Field

from code_index import query as query_code
from diagram_converter import convert as convert_diagram
from knowledge_base import HybridKnowledgeBase

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
DOCUMENT_INDEX = ROOT / "indexes" / "documents"
CODE_INDEX = ROOT / "indexes" / "code.json"
knowledge_base = HybridKnowledgeBase(DOCUMENT_INDEX)
app = FastAPI(title="Local Document RAG", version="0.1.0")


class QueryRequest(BaseModel):
    query: str = Field(min_length=1)
    top_k: int = Field(default=5, ge=1, le=50)


class DiagramRequest(BaseModel):
    description: str = Field(min_length=1)
    stem: str = Field(default="diagram", pattern=r"^[A-Za-z0-9_-]+$")


class CodeQueryRequest(BaseModel):
    query: str = Field(min_length=1)
    top_k: int = Field(default=5, ge=1, le=20)


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "chunks": len(knowledge_base.chunks)}


@app.post("/ingest")
async def ingest(files: list[UploadFile] = File(...)) -> dict:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    accepted: list[str] = []
    added = 0
    for upload in files:
        filename = Path(upload.filename or "upload").name
        suffix = Path(filename).suffix.lower()
        if suffix not in {".pdf", ".docx", ".pptx", ".xlsx", ".md"}:
            raise HTTPException(400, f"unsupported file type: {suffix or 'none'}")
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / filename
            with source.open("wb") as handle:
                shutil.copyfileobj(upload.file, handle)
            if suffix == ".md":
                markdown = source.read_text(encoding="utf-8")
            else:
                markdown_path = __import__("document_pipeline").convert_file(source, DATA_DIR / "documents")
                markdown = markdown_path.read_text(encoding="utf-8")
            added += knowledge_base.add_markdown(markdown, filename)
            accepted.append(filename)
    return {"accepted": accepted, "chunks_added": added, "total_chunks": len(knowledge_base.chunks)}


@app.post("/query")
def query(request: QueryRequest) -> dict:
    return {"query": request.query, "results": knowledge_base.query(request.query, request.top_k)}


@app.post("/diagram")
def diagram(request: DiagramRequest) -> dict:
    return convert_diagram(request.description, DATA_DIR / "diagrams", request.stem)


@app.post("/code/query")
def code_query(request: CodeQueryRequest) -> dict:
    if not CODE_INDEX.exists():
        raise HTTPException(404, "code index has not been built")
    return {"query": request.query, "results": query_code(CODE_INDEX, request.query, request.top_k)}


@app.get("/documents")
def documents() -> dict:
    return {"sources": sorted({chunk.source for chunk in knowledge_base.chunks}), "chunks": len(knowledge_base.chunks)}
