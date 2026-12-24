"""FastAPI application for the lead and lease RAG demo."""
import io
import re
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from pypdf import PdfReader

from .chat import respond
from .store import Store

STATIC = Path(__file__).parent / 'static'
MAX_UPLOAD = 10 * 1024 * 1024


class LeadCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    property: str = Field(min_length=2, max_length=100)
    monthly_rent: float = Field(ge=0)
    status: Literal['Active', 'Pending', 'Closed'] = 'Pending'


class ChatRequest(BaseModel):
    question: str = Field(min_length=3, max_length=2000)
    lead_id: int | None = None
    scope: Literal['auto', 'general'] = 'auto'
    session_id: str | None = None


def create_app(db_path=None):
    store = Store(db_path)
    api = FastAPI(title='Lead & Lease RAG Assistant', version='1.0.0')
    api.state.store = store

    @api.get('/', include_in_schema=False)
    def home():
        return FileResponse(STATIC / 'index.html')

    @api.get('/health')
    def health():
        return {'status': 'ok'}

    @api.get('/leads')
    def leads():
        return store.leads()

    @api.post('/leads', status_code=201)
    def create_lead(body: LeadCreate):
        lead_id = store.add_contact(body.name, body.property, body.monthly_rent, body.status)
        return {'lead_id': lead_id}

    @api.get('/documents')
    def documents():
        return store.documents()

    async def ingest(file, lead_id):
        filename = (file.filename or 'document').replace('\\', '/').split('/')[-1]
        raw = await file.read(MAX_UPLOAD + 1)
        await file.close()
        if len(raw) > MAX_UPLOAD:
            raise HTTPException(413, 'File exceeds 10 MB')
        try:
            if filename.lower().endswith('.pdf'):
                reader = PdfReader(io.BytesIO(raw))
                if len(reader.pages) > 200:
                    raise HTTPException(400, 'PDF exceeds 200 pages')
                pages = [p.extract_text() or '' for p in reader.pages]
            elif filename.lower().endswith('.txt'):
                pages = raw.decode('utf-8').split('\f')
            else:
                raise HTTPException(400, 'Use a PDF or UTF-8 text file')
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(400, 'Could not read the document') from exc
        if not any(p.strip() for p in pages):
            raise HTTPException(400, 'No extractable text found. Scanned PDFs need OCR before upload.')
        try:
            doc_id = store.add_document(lead_id, filename, pages)
        except ValueError as exc:
            raise HTTPException(404, str(exc)) from exc
        return {'document_id': doc_id, 'filename': filename, 'pages': len(pages)}

    @api.post('/leads/{lead_id}/documents', status_code=201)
    async def lead_document(lead_id: int, file: UploadFile = File(...)):
        return await ingest(file, lead_id)

    @api.post('/knowledge/documents', status_code=201)
    async def knowledge_document(file: UploadFile = File(...)):
        return await ingest(file, None)

    @api.post('/chat')
    def chat(body: ChatRequest):
        try:
            session = store.session(body.session_id)
            lead_id = body.lead_id
            if lead_id is None and re.search(r'\b(this contact|this lease|their|his|her|that contact)\b', body.question, re.I):
                lead_id = session['lead_id']
            result = respond(store, body.question, lead_id, body.scope)
            result['session_id'] = session['id']
            store.record(session['id'], body.question, result)
            return result
        except ValueError as exc:
            raise HTTPException(404, str(exc)) from exc

    @api.get('/chat/{session_id}')
    def chat_history(session_id: str):
        try:
            return store.history(session_id)
        except ValueError as exc:
            raise HTTPException(404, str(exc)) from exc

    return api


app = create_app()
