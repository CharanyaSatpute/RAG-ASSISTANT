# Lead & Lease RAG Assistant

## GitHub Pages preview

The `docs/` directory contains a self-contained browser demo for GitHub Pages. It uses fictional records and JavaScript retrieval. GitHub Pages cannot run the FastAPI or LangChain server. Run the Python application locally for the full backend, uploads and conversation history.

To regenerate the Pages preview after changing the seed data or interface, run `python -m scripts.build_pages` from the repository root in the Python environment. Configure GitHub Pages to publish from the `main` branch, `/docs` folder.

A FastAPI application that answers questions about lead records, associated lease documents and general rental policies. It combines structured SQLite lookups with LangChain document retrieval and asks for clarification when a contact or property is ambiguous.

All seeded names, records and document passages are fictional. This is an independent portfolio demo.

## Run locally

Requires Python 3.11 or 3.12. From this directory, run the following in PowerShell.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

Open [the chat interface](http://127.0.0.1:8000/) or [the API documentation](http://127.0.0.1:8000/docs).

On macOS or Linux, create the environment with `python3 -m venv .venv` and use `.venv/bin/python` for the commands above.

## Try these questions

| Question | Expected behavior |
| --- | --- |
| What is Priya Mehta's monthly rent? | Read the lead record from SQLite. |
| What is Priya Mehta's termination notice period? | Retrieve a passage from Priya's lease and show its source. |
| What is the general rental policy on deposits? | Search the general policy documents. |
| What is Rahul Sharma's monthly rent? | Ask which of Rahul's two properties is intended. |
| What is the notice period? | Ask whether to use a contact or the general policy. |

Select a lead in the sidebar to ask follow-up questions. Upload a PDF or UTF-8 text file to a lead or the general knowledge collection. Text extraction works for text-based PDFs. Scanned PDFs require OCR before upload.

## How it works

1. FastAPI accepts a question and optional lead or session ID.
2. A deterministic router resolves known contact names and properties, handles ambiguity and selects a data source.
3. Structured rent and status questions use SQLite records.
4. Document text is split with LangChain and indexed in a LangChain vector store. Retrieval is restricted to the selected lead or the general collection.
5. The response includes source names and page numbers. Conversation history and document text are stored in SQLite.

The default offline mode uses deterministic hashed token vectors and returns the best matching passage. It requires no API key or external model. It is a lexical baseline, so it has limited understanding of paraphrases. Optional LLM generation and semantic embeddings can be enabled below.

## Optional OpenAI mode

Set environment variables in your shell before starting the server. API usage may incur charges.

```powershell
$env:OPENAI_API_KEY = "your-key"
$env:RAG_MODE = "openai"
$env:RAG_EMBEDDINGS = "openai"
$env:OPENAI_MODEL = "gpt-4o-mini"
.\.venv\Scripts\python.exe -m uvicorn app.main:app
```

`RAG_MODE=openai` generates answers from retrieved passages. `RAG_EMBEDDINGS=openai` uses OpenAI embeddings. Either can be enabled independently. Do not commit API keys. The index is rebuilt from stored text on startup and after uploads, so remote embeddings can incur repeated costs.

## API

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/health` | Check application status |
| GET / POST | `/leads` | List or create lead records |
| GET | `/documents` | List indexed documents |
| POST | `/leads/{lead_id}/documents` | Upload a lead document |
| POST | `/knowledge/documents` | Upload a general document |
| POST | `/chat` | Ask a question |
| GET | `/chat/{session_id}` | Read conversation history |

Example request body for `POST /chat`

```json
{"question": "What is the notice period?", "lead_id": 102}
```

Responses include `route`, `answer`, `sources`, `choices` and `session_id`. For a clarification, resubmit the question with a chosen `lead_id` or with `"scope": "general"`. Pass the returned session ID on subsequent requests for history and contact follow-ups.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Tests cover routing, duplicate names, SQL lookup, scoped retrieval, general policies, session history, uploads and missing data. They run without a model API key.

## Docker

```bash
docker compose up --build
```

Open `http://localhost:8000`. The named volume preserves the SQLite database.

## Read-only preview

Run `python -m uvicorn app.public_demo:app --port 8001` for a separate fictional-data preview. This variant supports chat and lead browsing and omits document uploads and record creation. It uses its own SQLite file and does not save conversations.

For a temporary public preview, Cloudflare Quick Tunnels can forward this local port. The resulting URL is available only while both processes are running. See the [Cloudflare Quick Tunnels guide](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/).

## Scope and limitations

This is a single-process portfolio demo. The vector index is held in memory and rebuilt from SQLite. Name resolution and routing use explicit rules, so unfamiliar phrasing can require clarification or a selected lead. The demo does not implement user accounts or production deployment controls. Use fictional data for demonstrations. A larger deployment would need persistent vector storage, background ingestion and a more comprehensive evaluation set.

The database defaults to `data/lead_rag.sqlite3`. Set `RAG_DB_PATH` to use a different location. To reset the local demo, stop the server and remove the local database file. The next start seeds it again.
