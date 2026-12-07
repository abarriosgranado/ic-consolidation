import io
from fastapi.testclient import TestClient
from openpyxl import Workbook
import pytest

@pytest.fixture
def client(tmp_path,monkeypatch):
    monkeypatch.delenv('IC_DEMO', raising=False)
    monkeypatch.setenv('IC_DATA_DIR',str(tmp_path))
    import importlib, app
    importlib.reload(app)
    return TestClient(app.app)


def sample_file():
    b=io.BytesIO(); w=Workbook();s=w.active;s.append(['Account','Debit','Credit']);s.append(['100',100,0]);s.append(['200',0,100]);w.save(b)
    return b.getvalue()


def test_import_journal_and_history(client):
    p=client.get('/api/profiles').json()[0]['id']
    for local,group in [('100','G100'),('200','G200')]:
        r=client.put(f'/api/profiles/{p}/accounts',json={'local_account':local,'group_account':group})
        assert r.status_code==200
    r=client.post('/api/imports',data={'entity':'ES01','period':'2026-10','profile_id':p},files={'file':('balances.xlsx',sample_file(),'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')})
    assert r.status_code==200,r.text
    u=r.json()['id']
    r=client.post('/api/journal',json={'upload_id':u,'mode':'debit_credit','columns':{'account':0,'debit':1,'credit':2}})
    assert r.status_code==200,r.text
    run=r.json()
    assert run['valid']
    assert client.get('/api/imports/'+u+'/download').status_code==200
    assert client.get('/api/runs/'+run['id']+'/download').status_code==200
    # Upload same original again: separate immutable record
    r2=client.post('/api/imports',data={'entity':'ES01','period':'2026-10','profile_id':p},files={'file':('balances.xlsx',sample_file(),'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')})
    assert r2.json()['id']!=u
    h=client.get('/api/history').json()
    assert len(h['uploads'])==2 and len(h['runs'])==1
    assert client.get('/').status_code==200
