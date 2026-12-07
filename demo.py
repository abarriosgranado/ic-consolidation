"""Stateless public demonstration; never imports the persistent local service."""
from fastapi import FastAPI
from fastapi.responses import HTMLResponse, Response
from engine import transform, journal_csv

app = FastAPI(title='IC Consolidation Demo')


@app.get('/', response_class=HTMLResponse)
def homepage():
    return '''<!doctype html><html lang="es"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <title>IC Consolidation · Demo</title>
    <style>body{font:18px system-ui;max-width:850px;margin:60px auto;padding:24px;background:#f4f6fb;color:#172541}button,a{display:inline-block;padding:14px;background:#254cbf;color:white;border:0;border-radius:8px}table{width:100%;margin:30px 0;text-align:left}td,th{padding:12px;border-bottom:1px solid #ccd}pre{white-space:pre-wrap}</style>
    <h1>IC · Consolidation</h1><p>Demo pública con datos ficticios. Sin cargas de archivos, base de datos ni persistencia de datos de usuario.</p>
    <h2>Balance local → cuentas del grupo</h2>
    <table><tr><th>Cuenta local</th><th>Cuenta grupo</th><th>Debe</th><th>Haber</th></tr>
    <tr><td>100</td><td>G100</td><td>1.000</td><td>0</td></tr>
    <tr><td>200</td><td>G200</td><td>0</td><td>1.000</td></tr></table>
    <button onclick="fetch('/api/example').then(response=>response.json()).then(result=>document.getElementById('result').textContent=JSON.stringify(result,null,2))">Generar Journal</button>
    <a href="/api/example/download" download>Download CSV</a><pre id="result"></pre>
    <p>La versión local permite importar Excel/CSV, gestionar mappings y consultar el histórico. El CSV es genérico: validar antes de utilizarlo en un ERP.</p></html>'''


@app.get('/api/example')
def example():
    return transform([['100', 1000, 0], ['200', 0, 1000]],
                     {'account': 0, 'debit': 1, 'credit': 2},
                     {'100': 'G100', '200': 'G200'}, 'debit_credit')


@app.get('/api/example/download')
def download():
    return Response(journal_csv(example()['journal'], '2026-01', 'DEMO'),
                    media_type='text/csv',
                    headers={'Content-Disposition': 'attachment; filename="demo-journal.csv"'})
