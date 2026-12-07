"""Complete application with isolated memory-only sessions."""
import asyncio
from contextlib import asynccontextmanager
import os
import secrets
import sqlite3
import time
from io import BytesIO
from zipfile import ZipFile, BadZipFile
from urllib.parse import urlsplit

os.environ['IC_DEMO'] = '1'
import app as service
from fastapi.responses import JSONResponse

app = service.app
sessions = {}
gate = asyncio.Lock()
TTL = 1800
MAX_BODY = 900_000
from engine import parse_trial_balance as original_parser


def bounded_parser(content, filename, sheet_name=None):
    if filename.lower().endswith('.xlsx'):
        try:
            with ZipFile(BytesIO(content)) as archive:
                if sum(member.file_size for member in archive.infolist()) > 8_000_000:
                    raise ValueError('Excel too large for the public demo')
        except BadZipFile as exc:
            raise ValueError('Invalid Excel file') from exc
    result = original_parser(content, filename, sheet_name)
    if len(result[2]) > 5000 or len(result[1]) > 100:
        raise ValueError('Demo limit: 5000 rows and 100 columns')
    return result


service.parse_trial_balance = bounded_parser


def discard(identifier):
    state = sessions.pop(identifier, None)
    if state:
        state['db'].close()
        state['blobs'].clear()


def expire():
    for identifier, state in list(sessions.items()):
        if time.monotonic() - state['created'] >= TTL:
            discard(identifier)


async def cleanup():
    while True:
        await asyncio.sleep(15)
        async with gate:
            expire()


@asynccontextmanager
async def lifespan(application):
    task = asyncio.create_task(cleanup())
    try:
        yield
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
        for identifier in list(sessions):
            discard(identifier)


app.router.lifespan_context = lifespan


@app.get('/api/health')
def health():
    return {'ok': True}


@app.middleware('http')
async def temporary_session(request, call_next):
    if request.url.path.startswith('/static/') or request.url.path == '/api/health':
        return await call_next(request)
    if request.method not in ('GET', 'HEAD'):
        origin = request.headers.get('origin')
        if origin and (urlsplit(origin).netloc != request.headers.get('host') or urlsplit(origin).scheme not in ('http', 'https')):
            return JSONResponse({'detail': 'Origin not allowed'}, status_code=403)
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > MAX_BODY:
            return JSONResponse({'detail': 'Demo limit: 900 KB per request'}, status_code=413)
    request._body = bytes(body)
    async with gate:
        expire()
        identifier = request.cookies.get('ic_demo')
        if request.method == 'DELETE' and request.url.path == '/api/session':
            discard(identifier)
            response = JSONResponse({'ok': True})
            response.delete_cookie('ic_demo')
            return response
        fresh = identifier not in sessions
        if fresh:
            if len(sessions) >= 20:
                return JSONResponse({'detail': 'Demo busy; please try later'}, status_code=503)
            identifier = secrets.token_urlsafe(32)
            database = sqlite3.connect(':memory:', check_same_thread=False)
            database.execute('PRAGMA max_page_count=1024')
            sessions[identifier] = {'db': database, 'blobs': {}, 'created': time.monotonic(), 'requests': 0}
        state = sessions[identifier]
        state['requests'] += 1
        if state['requests'] > 500:
            return JSONResponse({'detail': 'Demo limit reached; reset your session'}, status_code=429)
        token = service.session_state.set(state)
        try:
            if fresh:
                service.init_db()
            response = await call_next(request)
        finally:
            service.session_state.reset(token)
        if fresh:
            response.set_cookie('ic_demo', identifier, secure=request.url.scheme == 'https', httponly=True, samesite='strict')
        response.headers['Cache-Control'] = 'no-store'
        return response
