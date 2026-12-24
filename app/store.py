"""SQLite records and a LangChain vector index for a small local demo."""
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from threading import RLock

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from .retrieval import make_embeddings, make_store

SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS contacts(id INTEGER PRIMARY KEY, name TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS leads(id INTEGER PRIMARY KEY, contact_id INTEGER NOT NULL REFERENCES contacts(id),
 property TEXT NOT NULL, monthly_rent REAL NOT NULL, status TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS documents(id INTEGER PRIMARY KEY, lead_id INTEGER REFERENCES leads(id),
 filename TEXT NOT NULL, kind TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS chunks(id INTEGER PRIMARY KEY, document_id INTEGER NOT NULL REFERENCES documents(id),
 page INTEGER NOT NULL, content TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY, lead_id INTEGER REFERENCES leads(id));
CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY, session_id TEXT NOT NULL REFERENCES sessions(id),
 question TEXT NOT NULL, response TEXT NOT NULL);
"""


class Store:
    def __init__(self, path=None):
        self.path = str(path or os.getenv('RAG_DB_PATH', 'data/lead_rag.sqlite3'))
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self.lock = RLock()
        self.embeddings = make_embeddings()
        self.splitter = RecursiveCharacterTextSplitter(chunk_size=900, chunk_overlap=120)
        with self.connect() as db:
            db.executescript(SCHEMA)
            if not db.execute('SELECT 1 FROM contacts LIMIT 1').fetchone():
                self.seed(db)
        self.reindex()

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys = ON')
        try:
            with db:
                yield db
        finally:
            db.close()

    def seed(self, db):
        db.executemany('INSERT INTO contacts VALUES (?,?)', [
            (1, 'Rahul Sharma'), (2, 'Priya Mehta'), (3, 'Asha Rao'), (4, 'Rahul Verma')])
        db.executemany('INSERT INTO leads VALUES (?,?,?,?,?)', [
            (101, 1, 'Maple Court', 24000, 'Active'),
            (102, 2, 'Lake View', 31000, 'Pending'),
            (103, 3, 'Park Heights', 28000, 'Active'),
            (104, 4, 'Cedar House', 26000, 'Active'),
            (105, 1, 'River Point', 22000, 'Pending')])
        self.insert_document(db, 101, 'Rahul_Maple_Lease.txt', 'lease', [
            'Maple Court lease for Rahul Sharma. The termination notice period is 60 days. Written notice is required.',
            'The security deposit is refundable within 30 days after move-out, subject to deductions for damage.'])
        self.insert_document(db, 102, 'Priya_Lake_Lease.txt', 'lease', [
            'Lake View lease for Priya Mehta. The termination notice period is 45 days.',
            'The security deposit is refundable within 21 days after move-out.'])
        self.insert_document(db, 103, 'Asha_Park_Lease.txt', 'lease', [
            'Park Heights lease for Asha Rao. The termination notice period is 30 days.',
            'The tenant is responsible for routine maintenance. The landlord handles structural repairs.'])
        self.insert_document(db, 104, 'Rahul_Cedar_Lease.txt', 'lease', [
            'Cedar House lease for Rahul Verma. The termination notice period is 90 days.'])
        self.insert_document(db, 105, 'Rahul_River_Lease.txt', 'lease', [
            'River Point lease for Rahul Sharma. The termination notice period is 30 days.'])
        self.insert_document(db, None, 'General_Rental_Policy.txt', 'policy', [
            'General rental policy: the standard termination notice period is 30 days unless the signed lease specifies otherwise.',
            'General rental policy: security deposits are typically returned within 30 days after move-out, subject to the lease terms.',
            'General rental policy: tenants should report maintenance issues to the property manager.'])

    def insert_document(self, db, lead_id, filename, kind, pages):
        cursor = db.execute('INSERT INTO documents(lead_id,filename,kind) VALUES (?,?,?)',
                            (lead_id, filename, kind))
        document_id = cursor.lastrowid
        for page, text in enumerate(pages, 1):
            for chunk in self.splitter.split_text(text):
                db.execute('INSERT INTO chunks(document_id,page,content) VALUES (?,?,?)',
                           (document_id, page, chunk))
        return document_id

    def reindex(self):
        with self.lock, self.connect() as db:
            rows = db.execute("""SELECT c.id,c.page,c.content,d.id AS document_id,d.filename,d.lead_id
                                 FROM chunks c JOIN documents d ON d.id=c.document_id""").fetchall()
            docs = [Document(page_content=r['content'], metadata={
                'chunk_id': r['id'], 'page': r['page'], 'document_id': r['document_id'],
                'filename': r['filename'], 'lead_id': r['lead_id'] if r['lead_id'] is not None else 0
            }) for r in rows]
            self.index = make_store(self.embeddings, docs)

    def leads(self):
        with self.connect() as db:
            return [dict(r) for r in db.execute("""SELECT l.*,c.name AS contact_name FROM leads l
                         JOIN contacts c ON c.id=l.contact_id ORDER BY l.id""")]

    def documents(self):
        with self.connect() as db:
            return [dict(r) for r in db.execute('SELECT * FROM documents ORDER BY id')]

    def session(self, session_id=None):
        import uuid
        with self.lock, self.connect() as db:
            if session_id:
                row = db.execute('SELECT * FROM sessions WHERE id=?', (session_id,)).fetchone()
                if row is None:
                    raise ValueError('Session not found')
                return dict(row)
            session_id = str(uuid.uuid4())
            db.execute('INSERT INTO sessions(id) VALUES (?)', (session_id,))
            return {'id': session_id, 'lead_id': None}

    def record(self, session_id, question, response):
        import json
        with self.lock, self.connect() as db:
            db.execute('INSERT INTO messages(session_id,question,response) VALUES (?,?,?)',
                       (session_id, question, json.dumps(response, ensure_ascii=False)))
            if response.get('lead_id') and response['route'] in ('sql', 'rag'):
                db.execute('UPDATE sessions SET lead_id=? WHERE id=?', (response['lead_id'], session_id))

    def history(self, session_id):
        import json
        self.session(session_id)
        with self.connect() as db:
            return [{'question': r['question'], 'response': json.loads(r['response'])}
                    for r in db.execute('SELECT question,response FROM messages WHERE session_id=? ORDER BY id', (session_id,))]

    def add_contact(self, name, property_name, rent, status):
        with self.lock, self.connect() as db:
            contact_id = db.execute('INSERT INTO contacts(name) VALUES (?)', (name,)).lastrowid
            return db.execute('INSERT INTO leads(contact_id,property,monthly_rent,status) VALUES (?,?,?,?)',
                              (contact_id, property_name, rent, status)).lastrowid

    def add_document(self, lead_id, filename, pages):
        with self.lock:
            with self.connect() as db:
                if lead_id is not None and not db.execute('SELECT 1 FROM leads WHERE id=?', (lead_id,)).fetchone():
                    raise ValueError('Lead not found')
                doc_id = self.insert_document(db, lead_id, filename, 'lease' if lead_id else 'policy', pages)
            self.reindex()
            return doc_id

    def retrieve(self, query, lead_id=None, limit=3):
        scope = lead_id or 0
        with self.lock:
            hits = self.index.similarity_search_with_score(
                query, k=limit, filter=lambda doc: doc.metadata['lead_id'] == scope)
        return [{'text': doc.page_content, 'filename': doc.metadata['filename'],
                 'page': doc.metadata['page'], 'document_id': doc.metadata['document_id'],
                 'score': round(float(score), 4)} for doc, score in hits]
