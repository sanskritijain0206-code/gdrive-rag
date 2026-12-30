# Google Drive RAG

**[Watch the demo video (2 minutes, with captions)](https://cdn.jsdelivr.net/gh/sanskritijain0206-code/gdrive-rag@main/docs/demo.mp4)** ([file in this repository](docs/demo.mp4))

Ask questions about the documents in a Google Drive folder. The system syncs PDFs,
Google Docs, Word and text files, finds the relevant passages, and an LLM writes an
answer with its sources.

## Architecture

```mermaid
flowchart LR
    subgraph Sync [POST /sync-drive]
        A[connectors<br/>Google Drive] --> B[processing<br/>extract, clean, chunk]
        B --> C[embedding<br/>SentenceTransformers]
        C --> D[(SQLite)]
        D --> E[FAISS index]
    end
    subgraph Ask [POST /ask]
        Q[Question] --> R[search<br/>FAISS + keywords]
        R --> L[llm]
        L --> S[Answer + sources]
    end
    E --> R
    D --> R
```

| Folder | Job |
|---|---|
| `app/connectors/` | List and download files (Google Drive, or a local folder for testing) |
| `app/processing/` | Extract text, OCR scans, clean, chunk |
| `app/embedding/` | Turn text into vectors |
| `app/search/` | SQLite storage, FAISS index, hybrid search |
| `app/llm/` | Prompt and LLM call |
| `app/services/` | The sync flow and the question flow |
| `app/api/` | HTTP endpoints |

See [docs/CODE_GUIDE.md](docs/CODE_GUIDE.md) for a file-by-file explanation.
See [docs/sample_outputs.md](docs/sample_outputs.md) for 11 sample questions with real answers.

## Quick start on a Mac

Double-click `start.command`. It installs the libraries, asks for your LLM key, syncs the
sample files and writes `docs/sample_outputs.md`. To use Google Drive, save the key file as
`credentials/service_account.json` (steps below), or leave it in Downloads, and double-click it again.

## Setup

You need Python 3.11 to 3.13, and Tesseract for scanned PDFs
(`brew install tesseract` on macOS, `apt install tesseract-ocr` on Ubuntu).

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

### Try it without Google Drive

Set `CONNECTOR=local` in `.env`. The app then reads `sample_data/drive_upload`.

### Connect Google Drive

1. In [Google Cloud Console](https://console.cloud.google.com), create a project and enable the **Google Drive API**.
2. Go to **IAM & Admin > Service Accounts** and create a service account. It needs no roles.
3. Open it, choose **Keys > Add key > JSON**, and save the file as `credentials/service_account.json`.
4. In Google Drive, share your folder with the service account's email as **Viewer**.
5. Copy the folder id from the folder link into `GOOGLE_DRIVE_FOLDER_ID` in `.env`.

### Connect an LLM

Put a Gemini or Groq key in `LLM_API_KEY`. Without a key, `/ask` returns the closest passage instead of a written answer.

### Run

```bash
uvicorn app.main:app
```

Open http://127.0.0.1:8000/docs to try the API in the browser. The first sync also
downloads the embedding model.

With Docker:

```bash
docker build -t gdrive-rag .
docker run -p 8000:8000 --env-file .env \
  -v "$PWD/credentials:/code/credentials:ro" -v "$PWD/data:/code/data" gdrive-rag
```

## API

| Endpoint | Use |
|---|---|
| `POST /sync-drive` | Fetch new, changed, renamed and deleted files |
| `POST /ask` | Ask a question |
| `GET /documents` | List stored documents |
| `GET /health` | Check that the API is running |

```bash
curl -X POST http://127.0.0.1:8000/sync-drive

curl -X POST http://127.0.0.1:8000/ask -H "Content-Type: application/json" \
  -d '{"query": "What is our refund policy?"}'
```

Optional fields for `/ask`:

```json
{
  "query": "What is our refund policy?",
  "top_k": 5,
  "filters": {"folder": "Policies", "file_type": "pdf", "include_archived": false},
  "include_passages": true
}
```

## Features

- **Incremental sync:** only new or changed files are downloaded. Renames reuse the saved text, and deleted files are removed.
- **Async pipeline:** several files are downloaded and read at the same time.
- **Structure-aware chunking:** splits at headings and keeps column names with table values.
- **Hybrid search:** meaning (FAISS) and exact words (BM25), combined by rank.
- **Metadata filtering:** by file name, folder, file type and archived status.
- **Backup model:** if the main LLM is busy or slow, a lighter model answers instead.
- **Caching:** embeddings are saved in SQLite, answers in memory.
- **Bad files:** corrupt, locked and empty files are reported and skipped.
- **Access control:** files in a `Restricted` folder are only searched when the `X-Admin-Key` header is correct.
- **Prompt injection defence:** suspicious lines are removed and the LLM is told to treat documents as data.

## Tests and sample outputs

```bash
python -m pytest
python scripts/run_samples.py docs/sample_outputs.md   # while the API is running
```

The tests use a fake Drive, a fake LLM and a simple word-based embedder, so they need no keys or internet.

## Limitations

- FAISS runs in memory in one process. For a large collection or several servers, use OpenSearch.
- There is one admin key, not a login per user. `/sync-drive` is open, so add authentication before putting it online.
- Drive's own per-user file permissions are not copied. Access depends on the folder name.
- OCR uses English, and tables without visible borders are read as normal text.
- The injection filter matches known phrases and can miss new ones.
