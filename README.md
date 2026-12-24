# RAG Search with PostgreSQL

[![Retrieval checks](https://github.com/anber-imran/rag-search-postgres/actions/workflows/check.yml/badge.svg)](https://github.com/anber-imran/rag-search-postgres/actions/workflows/check.yml)

A course handbook says students can retry a quiz after **24 hours**. An editor changes the rule to **12 hours**. How do you keep a tutor from quoting the old rule?

This Python service watches a folder, replaces outdated passages in PostgreSQL and returns evidence with each answer. The included fictional handbook makes it easy to reproduce a stale-content incident on a laptop.

[Quick start](#quick-start) · [Change a rule](#change-a-rule) · [Ranking SQL](search.sql) · [Tests](test_rag.py) · [API](#api)

## Quick start

Install Docker with Compose v2. The first run downloads the images and an English embedding model. No API key is required.

~~~sh
git clone https://github.com/anber-imran/rag-search-postgres.git
cd rag-search-postgres
docker compose up --build
~~~

When the API is ready, open [the search page](http://localhost:8000) and select **Failed quiz**. The first result should cite assessment.md, page 1, chunk 1, and include the 24-hour rule. By default the answer is a direct extract of the top passage followed by [1]. Optional generation is described below.

Use a second terminal in the same directory to inspect the pipeline.

~~~sh
docker compose run --rm api ask "When can I retake a test?"
docker compose run --rm api eval
docker compose logs --tail 10 watcher
~~~

Stop with **docker compose down**. The database and model cache persist in named volumes.

## Change a rule

1. Update [docs/assessment.md](docs/assessment.md) from 24 hours to 12 hours and save.
2. Wait for the next scan or run **docker compose run --rm api sync**. The watcher sleeps 30 seconds between scans. The first scan that sees the edit should report one indexed file and two unchanged files.
3. Search for **failed quiz** again. Check the quoted passage and its citation. Restore the file when finished.

To test removal, move a sample file outside docs and sync. Inspect the list of indexed files with the command below. Search can still return other related passages.

~~~sh
docker compose exec db psql -U demo -d search -c "SELECT source, count(*) FROM passages GROUP BY source ORDER BY source"
~~~

## How the index stays current

~~~mermaid
flowchart LR
  A[PDF, Markdown, text] --> B{Digest changed?}
  B -->|Yes| C[Extract and chunk by page]
  C --> D[BGE embeddings]
  D --> E[(PostgreSQL + pgvector)]
  B -->|No| F[Reuse current revision]
  G[Question] --> H[Full-text and vector search]
  E --> H
  H --> I[Rank fusion]
  I --> J[Extract or generated answer with sources]
~~~

- **Ingestion** — [rag.py](rag.py) fingerprints the file bytes and pipeline version. Each page has windows of up to 150 words with 30 words of overlap. Plain text and Markdown use page 1. PDFs need a text layer. No OCR runs.
- **Consistency** — A transaction-scoped advisory lock serializes writers. Changed documents and their passages are replaced together. Readers keep seeing the last committed revision until the transaction succeeds. Missing files cascade to their passages.
- **Failure handling** — Invalid UTF-8, a document without text or an embedding failure rolls back the scan. An empty folder also fails closed to protect against accidental mount loss. Keep at least one supported file. A partially missing folder is interpreted as intentional removals.
- **Ranking** — PostgreSQL full-text search uses an English GIN index. Exact cosine search uses 384-dimensional BAAI/bge-small-en-v1.5 vectors. Each branch contributes up to 40 candidates. Vector distance above 0.48 is discarded. This cutoff is a demo choice.
- **Fusion** — Each matching branch contributes 1 / (60 + rank). A result ranked second in both lists scores about 0.0323, ahead of a result ranked first in only one list at 0.0164. The UI shows the individual ranks. Neither rank measures factual confidence.

## API

Open [interactive API docs](http://localhost:8000/docs) or request a question with up to 500 characters.

~~~sh
curl -G http://localhost:8000/search --data-urlencode "q=course certificate"
~~~

The response includes an answer and up to five sources. Each source includes the relative file path, page number, chunk position, text and both ranks. A missing rank is null. An empty result set returns an explicit no-evidence message.

### Optional local generation

Run an Ollama model on the host and make its API reachable from Docker at host.docker.internal on port 11434. Set OLLAMA_MODEL in a local .env file to the installed model name, then recreate the API with **docker compose up -d --force-recreate api**. Remove the setting and repeat to return to extract mode.

The model receives the question and retrieved passages. The service checks citation numbers against the result list. Valid numbers cannot guarantee that a claim follows from a passage. Review the evidence. The optional generator is tested with mocked responses in the unit suite.

## Evaluation and limits

Run **python -m unittest -v** with Python 3.12 for the dependency-free tests. The [workflow](.github/workflows/check.yml) also uses a disposable PostgreSQL schema to test rollback, unchanged files, replacement and deletion. Controlled vectors isolate SQL behavior from model quality.

The evaluation command checks six questions against three sample files. Hit@1 is the fraction with the correct first document. MRR@3 averages the reciprocal rank of the expected document, with zero for a miss. Three keyword cases are regression gates. Three paraphrases are reported for inspection. This tiny fixture is a smoke test.

This setup targets a trusted local collection. It uses demo credentials, a single corpus, unauthenticated HTTP and exact vector scans. Keep private files out of this public repository. For a larger deployment, benchmark approximate search against exact retrieval, stage embeddings outside the write transaction and enforce document permissions before ranking.
