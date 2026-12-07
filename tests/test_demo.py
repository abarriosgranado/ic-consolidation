from fastapi.testclient import TestClient
from demo import app


def test_public_demo():
    client = TestClient(app)
    assert 'Download CSV' in client.get('/').text
    assert client.get('/api/example').json()['valid']
    assert 'G100' in client.get('/api/example/download').text
    assert client.post('/api/imports', content=b'private').status_code == 404
    assert client.get('/api/history').status_code == 404
