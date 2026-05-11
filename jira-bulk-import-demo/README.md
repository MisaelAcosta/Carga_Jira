# Jira Bulk Import Demo

Demo en Python y Streamlit para preparar una carga masiva desde Excel hacia Jira Assets.

La app todavía no escribe en Jira. Solo lee configuración de Jira Assets, permite seleccionar un schema y tipos de objeto, valida el Excel contra atributos requeridos y muestra un dry-run con acción `CREATE_OR_UPDATE`.

## Estructura

```text
jira-bulk-import-demo/
├── app.py
├── requirements.txt
├── README.md
├── .gitignore
├── data/
├── reports/
└── src/
    ├── __init__.py
    ├── config.py
    ├── dry_run.py
    ├── excel_reader.py
    ├── jira_assets_client.py
    ├── jira_schema_service.py
    └── validator.py
```

## Instalación

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

En Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Configuración `.env`

Crea un archivo `.env` en la raíz del proyecto o exporta estas variables antes de ejecutar la app:

```bash
JIRA_BASE_URL=https://tu-sitio.atlassian.net
JIRA_EMAIL=usuario@empresa.com
JIRA_API_TOKEN=tu-api-token
JIRA_WORKSPACE_ID=tu-workspace-id
JIRA_CLOUD_ID=tu-cloud-id
```

Notas:

- `JIRA_WORKSPACE_ID` identifica el workspace de Assets.
- `JIRA_CLOUD_ID` permite usar la ruta cloud de Atlassian `api.atlassian.com/ex/jira/...`.
- `JIRA_BASE_URL` queda como alternativa para construir URL contra el sitio si no defines `JIRA_CLOUD_ID`.
- Si usas un token OAuth Bearer, puedes guardar `JIRA_API_TOKEN=Bearer tu-access-token`.

## Ejecución

```bash
streamlit run app.py
```

Luego abre la URL local que muestre Streamlit y usa el botón **Listar schemas disponibles**.

## Flujo de la app

1. Lee variables de entorno o `.env`.
2. Lista schemas disponibles desde Jira Assets.
3. Permite seleccionar un schema.
4. Lista los tipos de objeto del schema con ID, nombre y cantidad actual de objetos.
5. Permite elegir el modo de carga.
6. Sube y lee un archivo `.xlsx`.
7. Muestra preview, validación, métricas y dry-run.

## Modo `Tipo específico`

Usa este modo cuando todo el Excel pertenece a un solo tipo de objeto, por ejemplo `Switch`.

La app obtiene los atributos requeridos editables de ese tipo de objeto y valida que el Excel tenga esas columnas. Cada fila queda marcada como:

- `VALID`: tiene todas las columnas y valores requeridos.
- `REVIEW_REQUIRED`: tiene columnas requeridas, pero alguna fila trae valores vacíos.
- `ERROR`: falta una columna requerida en el archivo.

## Modo `Schema completo`

Usa este modo cuando el Excel puede traer filas de varios tipos de objeto del mismo schema.

El Excel debe incluir una columna:

```text
Tipo de Objeto
```

Cada fila se valida usando el tipo indicado en esa columna. Si el tipo no existe, no fue seleccionado, o faltan columnas requeridas para ese tipo, la fila queda como `ERROR`.

## Dry-run

La tabla de dry-run muestra:

- Acción simulada: `CREATE_OR_UPDATE`
- Schema destino
- Tipo de objeto destino
- Nombre
- Estado de validación
- Errores
- Confirmación de que no hay escritura real en Jira

Esta etapa no crea objetos, no actualiza objetos y no envía datos externos. La escritura real hacia Jira Assets debe implementarse después en un módulo separado.
