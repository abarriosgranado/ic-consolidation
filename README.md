# IC Consolidation

- Repositorio: https://github.com/abarriosgranado/ic-consolidation
- Demo pública: https://ic-consolidation.onrender.com

Transforma balances locales en asientos con cuentas del grupo. Aplicación independiente para importación Excel/CSV, mapping, validación y exportación.

## Uso local

Python 3.11 o posterior:

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

Abre http://127.0.0.1:8765. Importa un mapping y un balance, asigna las columnas y genera el Journal. Download CSV permanece visible; se habilita cuando el asiento es válido. Los datos locales se guardan en `data/`, excluido del repositorio. El servicio local no tiene autenticación y no debe exponerse a Internet.

## Demo pública sin persistencia

```sh
uvicorn demo:app --host 0.0.0.0 --port 7860 --no-access-log
```

La demo utiliza exclusivamente un ejemplo ficticio generado en memoria. Permite generar el Journal y descargar su CSV. No admite cargas ni cambios, no importa el servicio local, no crea bases de datos y no guarda datos de usuarios. El proveedor de hosting puede conservar registros técnicos propios.

`Dockerfile` y `render.yaml` permiten desplegar la demo en un servicio Docker de Render. No conectar discos persistentes. El contenedor publica únicamente `demo.py` y `engine.py`.

## Alcance

CSV genérico, no certificado para un ERP. Usa el primer día del mes. No calcula movimientos incrementales, conversión de divisas ni eliminaciones intercompany. Revisar el resultado antes de contabilizarlo.

No se incluyen archivos originales, Excel, CSV, bases de datos, credenciales ni datos de trabajo.

## Pruebas

```sh
python -m pytest -q
```
