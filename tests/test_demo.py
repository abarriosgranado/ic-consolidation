import importlib
from fastapi.testclient import TestClient


def test_complete_demo_isolation_and_reset(monkeypatch, tmp_path):
    monkeypatch.setenv('IC_DEMO', '1')
    monkeypatch.setenv('IC_DATA_DIR', str(tmp_path / 'not-created'))
    import app
    importlib.reload(app)
    import demo
    with TestClient(demo.app) as first:
        page = first.get('/').text
        assert all(tab in page for tab in ['Import', 'Journal', 'History', 'Mapping', 'Download CSV'])
        assert 'Borrar sesión' in page
        profile = first.get('/api/profiles').json()[0]['id']
        bulk = first.post(f'/api/profiles/{profile}/bulk', files={'file': ('mapping.csv', b'local,group\n100,G100\n200,G200')})
        assert bulk.status_code == 200
        uploaded = first.post('/api/imports', data={'entity': 'TEST', 'period': '2026-01', 'profile_id': profile}, files={'file': ('test.csv', b'Account,Debit,Credit\n100,100,0\n200,0,100')})
        assert uploaded.status_code == 200, uploaded.text
        upload_id = uploaded.json()['id']
        result = first.post('/api/journal', json={'upload_id': upload_id, 'mode': 'debit_credit', 'columns': {'account': 0, 'debit': 1, 'credit': 2}})
        assert result.status_code == 200, result.text
        run = result.json()
        assert run['valid']
        assert 'G100' in first.get(f"/api/runs/{run['id']}/download").text
        assert first.get(f'/api/imports/{upload_id}/download').status_code == 200
        assert len(first.get('/api/history').json()['runs']) == 1
        second = TestClient(demo.app)
        assert second.get('/api/history').json() == {'uploads': [], 'runs': []}
        assert second.get(f"/api/runs/{run['id']}").status_code == 404
        assert second.get(f'/api/imports/{upload_id}/download').status_code == 404
        assert first.post('/api/imports', content=b'x' * 900001).status_code == 413
        assert first.delete('/api/session').status_code == 200
        assert first.get('/api/history').json()['uploads'] == []
        identifier = first.cookies['ic_demo']
        demo.sessions[identifier]['created'] -= demo.TTL
        assert first.get('/api/profiles').status_code == 200
        assert identifier not in demo.sessions
        assert not (tmp_path / 'not-created').exists()
