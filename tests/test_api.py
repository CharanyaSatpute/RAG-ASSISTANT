from fastapi.testclient import TestClient
import pytest

from app.main import create_app


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(tmp_path / 'test.sqlite3'))


def ask(client, question, **kwargs):
    response = client.post('/chat', json={'question': question, **kwargs})
    assert response.status_code == 200, response.text
    return response.json()


def test_health_and_ui(client):
    assert client.get('/health').json() == {'status': 'ok'}
    assert 'Lease Assistant' in client.get('/').text
    assert len(client.get('/leads').json()) == 5


def test_sql_and_duplicate_names(client):
    result = ask(client, "What is Rahul Sharma's monthly rent?")
    assert result['route'] == 'clarification'
    assert {c['lead_id'] for c in result['choices']} == {101, 105}
    result = ask(client, "What is Rahul Sharma's monthly rent?", lead_id=101)
    assert result['route'] == 'sql'
    assert '24,000' in result['answer']


def test_scoped_retrieval_and_general_policy(client):
    result = ask(client, "What is Priya Mehta's termination notice period?")
    assert result['route'] == 'rag'
    assert '45 days' in result['answer']
    assert all(s['label'] == 'Priya_Lake_Lease.txt' for s in result['sources'])
    general = ask(client, 'What is the general rental policy on deposits?', lead_id=102)
    assert general['route'] == 'rag'
    assert all(s['label'] == 'General_Rental_Policy.txt' for s in general['sources'])


def test_clarification_and_confirmation(client):
    result = ask(client, 'What is the notice period?')
    assert result['route'] == 'clarification' and result['allow_general']
    general = ask(client, 'What is the notice period?', scope='general')
    assert general['route'] == 'rag' and '30 days' in general['answer']
    specific = ask(client, 'What is the notice period?', lead_id=104)
    assert '90 days' in specific['answer']


def test_session_followup_and_history(client):
    first = ask(client, "What is Priya Mehta's monthly rent?")
    second = ask(client, 'What is her termination notice period?', session_id=first['session_id'])
    assert '45 days' in second['answer']
    assert len(client.get('/chat/' + first['session_id']).json()) == 2


def test_missing_contact_and_evidence(client):
    assert ask(client, "What is Dev Patel's monthly rent?", lead_id=101)['route'] == 'not_found'
    result = ask(client, 'What is the quantum physics equation?', lead_id=101)
    assert result['route'] == 'no_evidence'
    assert client.post('/chat', json={'question': 'What is the rent?', 'lead_id': 9999}).status_code == 404
    assert client.post('/chat', json={'question': 'Hello', 'session_id': 'missing'}).status_code == 404


def test_upload_and_retrieve(client):
    response = client.post('/leads/103/documents', files={'file': ('parking.txt', b'Parking permits expire after 14 days.', 'text/plain')})
    assert response.status_code == 201
    result = ask(client, 'When do parking permits expire?', lead_id=103)
    assert result['route'] == 'rag'
    assert '14 days' in result['answer']
    assert result['sources'][0]['label'] == 'parking.txt'
    assert client.post('/leads/9999/documents', files={'file': ('x.txt', b'Hello world')}).status_code == 404
    assert client.post('/knowledge/documents', files={'file': ('x.pdf', b'not a pdf')}).status_code == 400


def test_create_lead(client):
    response = client.post('/leads', json={'name': 'Neha Rao', 'property': 'Hill House', 'monthly_rent': 19000})
    assert response.status_code == 201
    result = ask(client, "What is Neha Rao's monthly rent?")
    assert result['route'] == 'sql' and '19,000' in result['answer']
