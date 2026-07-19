# Local Document RAG

A local-first toolkit for converting office documents to Markdown, searching
them with a dependency-light hybrid retriever, and exposing the workflow via a
FastAPI service.

No model API key is required. The default retriever combines BM25, a
deterministic local hash embedding, reciprocal-rank fusion, and a lexical
reranker. The code-index feature is opt-in and reads only the directory you
explicitly provide.

## Features

- Convert PDF, DOCX, PPTX, and XLSX files to Markdown.
- Preserve PDF page, slide, and worksheet boundaries for citations.
- Extract sufficiently large embedded PDF images beside converted Markdown.
- Build and query an offline hybrid document index.
- Create Mermaid, PlantUML, and PNG diagrams from a compact text format.
- Build a local source-code index while skipping common build, dependency, and
  credential paths.
- Serve ingestion, search, diagram conversion, and code search through FastAPI.

## Quick start

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
uvicorn app:app --reload
```

The service then exposes `GET /health`, `POST /ingest`, `POST /query`,
`GET /documents`, `POST /diagram`, and `POST /code/query`.

## CLI examples

Convert an office document:

```powershell
python document_pipeline.py report.pdf --output-dir converted
```

Build and query a document index:

```powershell
python knowledge_base.py build indexes\docs converted\report.md
python knowledge_base.py query indexes\docs "power supply filtering" --top-k 5
```

Create sample documents for local testing:

```powershell
python generate_sample_documents.py --output-dir generated-samples
```

Build an opt-in source-code index:

```powershell
python code_index.py build C:\path\to\source indexes\code.json --max-files 10000
python code_index.py query indexes\code.json "PID motor control" --top-k 5
```

## HTTP examples

```powershell
curl.exe -X POST http://127.0.0.1:8000/query `
  -H "Content-Type: application/json" `
  -d '{"query":"power supply filtering","top_k":5}'
```

For a diagram, send lines such as:

```text
User: User
Agent: Agent
KnowledgeBase: Knowledge Base
User --> Agent: query
Agent --> KnowledgeBase: retrieve
```

## Privacy and repository hygiene

This repository intentionally contains no customer documents, vendor manuals,
embedded-document images, generated indexes, API keys, or machine-specific
paths. Runtime data is written under `data/` and indexes under `indexes/`; both
are ignored by Git. Only commit documents you own or are permitted to
redistribute.

## Development

The test suite covers chunking, deduplication, retrieval, document conversion,
and diagram output. Run it with:

```powershell
python -m unittest discover -s tests -v
```

## License

Released under the [MIT License](LICENSE).
