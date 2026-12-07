# IC Consolidation

**[Abrir la aplicación en Render](https://ic-consolidation.onrender.com)**

No necesitas instalar nada ni ejecutar servicios en tu ordenador para utilizar la demo.

Transforma balances locales en asientos con cuentas del grupo. Aplicación independiente para importación Excel/CSV, mapping, validación y exportación.

## Usar la aplicación

1. Abre la aplicación en Render.
2. Importa un mapping y un balance Excel/CSV.
3. Asigna las columnas y genera el Journal.
4. Download CSV permanece visible; se habilita cuando el asiento es válido.

Usa datos de prueba. En la demo pública, los archivos, mappings e histórico son temporales y están separados por sesión. Puedes eliminarlos con **Borrar sesión**.

<details>
<summary>Instalación local opcional para desarrollo</summary>

Python 3.11 o posterior:

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

Este modo es opcional: ejecuta el servicio únicamente en el propio ordenador. Los datos locales se guardan en `data/`, excluido del repositorio. El servicio local no tiene autenticación y no debe exponerse a Internet. Para acceder a la aplicación publicada, utiliza el enlace de Render.

</details>

## Demo pública sin persistencia

```sh
uvicorn demo:app --host 0.0.0.0 --port 7860 --no-access-log
```

La demo ejecuta la misma aplicación: Import, Journal, History y Mapping, con importación Excel/CSV, asignación de cuentas nuevas, regeneración y descarga. Cada navegador dispone de una sesión aislada en memoria (SQLite en RAM y archivos en RAM), que caduca a los 30 minutos y puede borrarse desde la interfaz. No hay persistencia en disco. Usa datos de prueba. Límites públicos: 900 KB por petición, 5000 filas, 100 columnas y 5 MB de archivos por sesión. El proveedor puede conservar registros técnicos propios.

`Dockerfile` y `render.yaml` despliegan la aplicación en Render con un único proceso. No conectar discos persistentes. El servicio local mantiene su funcionamiento original; `demo.py` activa el almacenamiento temporal aislado.

## Alcance

CSV genérico, no certificado para un ERP. Usa el primer día del mes. No calcula movimientos incrementales, conversión de divisas ni eliminaciones intercompany. Revisar el resultado antes de contabilizarlo.

No se incluyen archivos originales, Excel, CSV, bases de datos, credenciales ni datos de trabajo.

## Pruebas

```sh
python -m pytest -q
```
