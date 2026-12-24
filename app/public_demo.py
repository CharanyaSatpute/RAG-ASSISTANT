"""Read-only, fictional-data preview for temporary public sharing."""
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from typing import Literal

from .chat import respond
from .store import Store

app = FastAPI(title='Lead & Lease Assistant Preview')
store = Store('data/public-demo.sqlite3')


class Question(BaseModel):
    question: str = Field(min_length=3, max_length=2000)
    lead_id: int | None = None
    scope: Literal['auto', 'general'] = 'auto'
    session_id: str | None = None


@app.get('/', include_in_schema=False)
def home():
    html = (Path(__file__).parent / 'static' / 'index.html').read_text(encoding='utf-8')
    html = html.replace('</head>', '<style>#upload-panel{display:none}</style></head>')
    return HTMLResponse(html)


@app.get('/health')
def health():
    return {'status': 'ok', 'mode': 'public-preview'}


@app.get('/leads')
def leads():
    return store.leads()


@app.post('/chat')
def chat(body: Question):
    try:
        result = respond(store, body.question, body.lead_id, body.scope)
        result['session_id'] = None
        return result
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
