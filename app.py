"""Local-only consolidation service. Start with: python app.py"""
from __future__ import annotations
import hashlib
import json
import os
import re
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from engine import parse_trial_balance, transform, journal_csv
from contextvars import ContextVar

BASE = Path(__file__).resolve().parent
DATA = Path(os.getenv('IC_DATA_DIR', BASE / 'data')).resolve()
ORIGINALS = DATA / 'originals'
EXPORTS = DATA / 'exports'
DEMO = os.getenv('IC_DEMO') == '1'
session_state = ContextVar('session_state')
if not DEMO:
    for directory in (DATA, ORIGINALS, EXPORTS):
        directory.mkdir(parents=True, exist_ok=True)
DB = DATA / 'consolidation.sqlite3'
app = FastAPI(title='IC - Consolidation', version='0.1.0')
app.mount('/static', StaticFiles(directory=str(BASE / 'static')), name='static')


def connection():
    db = session_state.get()['db'] if DEMO else sqlite3.connect(DB)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys=ON')
    return db


def init_db():
    with connection() as db:
        db.executescript('''
        CREATE TABLE IF NOT EXISTS mapping_profiles (
          id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS account_mappings (
          profile_id INTEGER NOT NULL REFERENCES mapping_profiles(id),
          local_account TEXT NOT NULL, group_account TEXT NOT NULL,
          updated_at TEXT NOT NULL, PRIMARY KEY(profile_id,local_account));
        CREATE TABLE IF NOT EXISTS uploads (
          id TEXT PRIMARY KEY, filename TEXT NOT NULL, file_path TEXT NOT NULL,
          sha256 TEXT NOT NULL, profile_id INTEGER NOT NULL REFERENCES mapping_profiles(id),
          entity TEXT NOT NULL, period TEXT NOT NULL, uploaded_at TEXT NOT NULL,
          sheet TEXT NOT NULL, headers TEXT NOT NULL, status TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS runs (
          id TEXT PRIMARY KEY, upload_id TEXT NOT NULL REFERENCES uploads(id),
          created_at TEXT NOT NULL, input_columns TEXT NOT NULL,
          input_mode TEXT NOT NULL, mapping_snapshot TEXT NOT NULL,
          journal_json TEXT NOT NULL, normalized_json TEXT NOT NULL,
          errors_json TEXT NOT NULL, valid INTEGER NOT NULL,
          debit TEXT NOT NULL, credit TEXT NOT NULL, output_path TEXT);
        CREATE INDEX IF NOT EXISTS uploads_period ON uploads(period, entity);
        CREATE INDEX IF NOT EXISTS runs_upload ON runs(upload_id);
        ''')
        db.execute('INSERT OR IGNORE INTO mapping_profiles(name,created_at) VALUES (?,?)', ('Default', now()))


def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')

if not DEMO:
    init_db()


def store_bytes(path, content):
    if DEMO:
        blobs = session_state.get()['blobs']
        if sum(map(len, blobs.values())) + len(content) > 5_000_000:
            raise HTTPException(413, 'Demo session memory limit reached; reset the session')
        blobs[str(path)] = content
    else:
        Path(path).write_bytes(content)


def read_bytes(path):
    return session_state.get()['blobs'][str(path)] if DEMO else Path(path).read_bytes()


def download_bytes(path, filename, media_type):
    if not DEMO:
        return FileResponse(path, filename=filename, media_type=media_type)
    from urllib.parse import quote
    return Response(read_bytes(path), media_type=media_type,
                    headers={'Content-Disposition': "attachment; filename*=UTF-8''" + quote(filename)})


class ProfileIn(BaseModel):
    name: str

class MappingIn(BaseModel):
    local_account: str
    group_account: str

class RunIn(BaseModel):
    upload_id: str
    mode: str = 'debit_credit'
    columns: dict[str, int]


def get_profile(db, profile_id):
    row = db.execute('SELECT * FROM mapping_profiles WHERE id=?', (profile_id,)).fetchone()
    if not row:
        raise HTTPException(404, 'Mapping profile not found')
    return row


def get_upload(db, upload_id):
    row = db.execute('SELECT * FROM uploads WHERE id=?', (upload_id,)).fetchone()
    if not row:
        raise HTTPException(404, 'Import not found')
    return row


@app.get('/', response_class=HTMLResponse)
def homepage():
    page = (BASE / 'static' / 'index.html').read_text(encoding='utf-8')
    if DEMO:
        page = page.replace('Local workspace', 'Demo · sesión temporal')
        page = page.replace('<main>', '<main><div class="notice">Demo pública: usa datos de prueba. Archivos y mappings solo en memoria durante un máximo de 30 minutos; pueden desaparecer al reiniciar el servicio. Límite por petición: 900 KB. <button onclick="fetch(\'/api/session\',{method:\'DELETE\'}).then(()=>location.reload())">Borrar sesión</button></div>')
        page = page.replace('permanentemente', 'durante esta sesión temporal').replace('Correspondencias persistentes', 'Correspondencias temporales')
        page = page.replace('MVP local', 'Demo temporal')
    return page


@app.get('/api/profiles')
def profiles():
    with connection() as db:
        result=[]
        for p in db.execute('SELECT * FROM mapping_profiles ORDER BY name'):
            count=db.execute('SELECT COUNT(*) FROM account_mappings WHERE profile_id=?',(p['id'],)).fetchone()[0]
            result.append({**dict(p),'accounts':count})
    return result


@app.post('/api/profiles')
def create_profile(payload: ProfileIn):
    name=payload.name.strip()
    if not name or len(name)>100:
        raise HTTPException(400,'Profile name must be 1–100 characters')
    with connection() as db:
        try:
            cursor=db.execute('INSERT INTO mapping_profiles(name,created_at) VALUES (?,?)',(name,now()))
        except sqlite3.IntegrityError:
            raise HTTPException(409,'Profile name already exists')
    return {'id':cursor.lastrowid,'name':name}


@app.get('/api/profiles/{profile_id}/accounts')
def get_mappings(profile_id:int):
    with connection() as db:
        get_profile(db,profile_id)
        return [dict(r) for r in db.execute('SELECT local_account,group_account,updated_at FROM account_mappings WHERE profile_id=? ORDER BY local_account',(profile_id,))]


@app.put('/api/profiles/{profile_id}/accounts')
def put_mapping(profile_id:int, payload:MappingIn):
    local,group=payload.local_account.strip(),payload.group_account.strip()
    if not local or not group or len(local)>80 or len(group)>80:
        raise HTTPException(400,'Both account codes are required (max 80 chars)')
    with connection() as db:
        get_profile(db,profile_id)
        db.execute('INSERT INTO account_mappings(profile_id,local_account,group_account,updated_at) VALUES (?,?,?,?) ON CONFLICT(profile_id,local_account) DO UPDATE SET group_account=excluded.group_account,updated_at=excluded.updated_at',(profile_id,local,group,now()))
    return {'ok':True}


@app.delete('/api/profiles/{profile_id}/accounts/{local_account}')
def delete_mapping(profile_id:int,local_account:str):
    with connection() as db:
        get_profile(db,profile_id)
        db.execute('DELETE FROM account_mappings WHERE profile_id=? AND local_account=?',(profile_id,local_account))
    return {'ok':True}


@app.post('/api/profiles/{profile_id}/bulk')
async def bulk_mapping(profile_id:int, file:UploadFile=File(...)):
    content=await file.read()
    if len(content)>5_000_000:
        raise HTTPException(413,'Mapping file too large')
    try:
        _, headers, rows = parse_trial_balance(content,file.filename or '')
    except (ValueError,TypeError) as e:
        raise HTTPException(422,str(e))
    if len(headers)<2:
        raise HTTPException(422,'Mapping file requires two columns: local_account,group_account')
    pairs=[]
    for i,r in enumerate(rows,start=2):
        local=str(r[0] or '').strip()
        group=str(r[1] or '').strip() if len(r)>1 else ''
        if not local or not group:
            raise HTTPException(422,f'Missing mapping on row {i}; no mappings were saved')
        pairs.append((local,group))
    with connection() as db:
        get_profile(db,profile_id)
        for local,group in pairs:
            db.execute('INSERT INTO account_mappings(profile_id,local_account,group_account,updated_at) VALUES (?,?,?,?) ON CONFLICT(profile_id,local_account) DO UPDATE SET group_account=excluded.group_account,updated_at=excluded.updated_at',(profile_id,local,group,now()))
    return {'imported':len(pairs)}


@app.post('/api/imports')
async def import_file(file: UploadFile=File(...), entity: str=Form(...), period: str=Form(...), profile_id: int=Form(...), sheet: str=Form('')):
    if not re.fullmatch(r'\d{4}-(0[1-9]|1[0-2])',period):
        raise HTTPException(400,'Period must be YYYY-MM')
    entity=entity.strip()
    if not entity or len(entity)>60:
        raise HTTPException(400,'Entity is required (max 60 chars)')
    filename=Path(file.filename or '').name
    if not filename.lower().endswith(('.xlsx','.csv')):
        raise HTTPException(422,'Only .xlsx and .csv files accepted')
    content=await file.read()
    if len(content)>20_000_000:
        raise HTTPException(413,'Max file size is 20 MB')
    try:
        sheets,headers,rows=parse_trial_balance(content,filename,sheet or None)
    except (ValueError,TypeError,KeyError,IndexError, OSError) as exc:
        raise HTTPException(422,f'Unable to read Excel: {exc}')
    with connection() as db:
        get_profile(db,profile_id)
        upload_id=str(uuid.uuid4())
        destination=ORIGINALS / (upload_id+'.'+filename.rsplit('.',1)[-1].lower())
        store_bytes(destination, content)
        db.execute('INSERT INTO uploads VALUES (?,?,?,?,?,?,?,?,?,?,?)',(upload_id,filename,str(destination),hashlib.sha256(content).hexdigest(),profile_id,entity,period,now(),sheet or sheets[0],json.dumps(headers), 'Uploaded'))
    return {'id':upload_id,'filename':filename,'headers':headers,'rows':len(rows),'sheets':sheets,'sheet':sheet or sheets[0]}


@app.post('/api/journal')
def create_run(payload:RunIn):
    if payload.mode not in ('signed', 'debit_credit'):
        raise HTTPException(422, 'Unsupported trial balance layout')
    with connection() as db:
        uploaded=get_upload(db,payload.upload_id)
        content=read_bytes(uploaded['file_path'])
        _, headers, rows=parse_trial_balance(content,uploaded['filename'],uploaded['sheet'] if uploaded['sheet']!='CSV' else None)
        for field in (['account','signed'] if payload.mode=='signed' else ['account','debit','credit']):
            index=payload.columns.get(field)
            if index is None or not isinstance(index,int) or index<0 or index>=len(headers):
                raise HTTPException(422,f'Select a valid column for {field}')
        mapping_rows=db.execute('SELECT local_account,group_account FROM account_mappings WHERE profile_id=?',(uploaded['profile_id'],)).fetchall()
        mapping={m['local_account']:m['group_account'] for m in mapping_rows}
        result=transform(rows,payload.columns,mapping,payload.mode)
        run_id=str(uuid.uuid4())
        output_path=None
        if result['valid']:
            output_path=str(EXPORTS/(run_id+'.csv'))
            store_bytes(output_path,journal_csv(result['journal'],uploaded['period'],uploaded['entity']))
        db.execute('INSERT INTO runs VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',(run_id,uploaded['id'],now(),json.dumps(payload.columns),payload.mode,json.dumps(result['mapping_used']),json.dumps(result['journal']),json.dumps(result['normalized']),json.dumps(result['errors']),int(result['valid']),result['debit'],result['credit'],output_path))
        db.execute('UPDATE uploads SET status=? WHERE id=?',('Valid' if result['valid'] else 'Review',uploaded['id']))
    return {'id':run_id,'upload_id':uploaded['id'],**result}


@app.get('/api/history')
def history():
    with connection() as db:
        uploads=[dict(x) for x in db.execute('SELECT id,filename,sha256,profile_id,entity,period,uploaded_at,status,sheet FROM uploads ORDER BY uploaded_at DESC')]
        runs=[dict(x) for x in db.execute('SELECT r.id,r.upload_id,r.created_at,r.valid,r.debit,r.credit,u.filename,u.period,u.entity FROM runs r JOIN uploads u ON u.id=r.upload_id ORDER BY r.created_at DESC')]
    return {'uploads':uploads,'runs':runs}


@app.get('/api/runs/{run_id}')
def run_detail(run_id:str):
    with connection() as db:
        r=db.execute('SELECT * FROM runs WHERE id=?',(run_id,)).fetchone()
        if not r:raise HTTPException(404,'Run not found')
        d=dict(r)
        for field in ('input_columns','mapping_snapshot','journal_json','normalized_json','errors_json'):
            d[field]=json.loads(d[field])
    return d


@app.get('/api/imports/{upload_id}/download')
def download_original(upload_id:str):
    with connection() as db:
        u=get_upload(db,upload_id)
    return download_bytes(u['file_path'],filename=u['filename'],media_type='application/octet-stream')


@app.get('/api/runs/{run_id}/download')
def download_journal(run_id:str):
    with connection() as db:
        r=db.execute('SELECT output_path FROM runs WHERE id=?',(run_id,)).fetchone()
    if not r or not r['output_path']:
        raise HTTPException(404,'No validated journal CSV for this run')
    return download_bytes(r['output_path'],filename=f'journal_{run_id[:8]}.csv',media_type='text/csv')


if __name__=='__main__':
    import uvicorn
    uvicorn.run(app,host='127.0.0.1',port=8765)
