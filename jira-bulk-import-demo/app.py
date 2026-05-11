import pandas as pd
import streamlit as st

from src.config import JiraSettings, load_jira_settings
from src.dry_run import build_dry_run
from src.excel_reader import read_excel
from src.jira_assets_client import JiraAssetsClient, JiraAssetsClientError
from src.jira_schema_service import JiraSchemaService
from src.validator import (
    LOAD_MODE_SCHEMA,
    LOAD_MODE_SPECIFIC,
    OBJECT_TYPE_COLUMN,
    STATUS_ERROR,
    STATUS_REVIEW_REQUIRED,
    STATUS_VALID,
    validate_for_schema_complete,
    validate_for_specific_object_type,
)


st.set_page_config(
    page_title="Jira Assets Bulk Import Demo",
    page_icon=":inbox_tray:",
    layout="wide",
)


@st.cache_resource
def get_schema_service(settings: JiraSettings) -> JiraSchemaService:
    client = JiraAssetsClient(settings)
    return JiraSchemaService(client)


@st.cache_data(ttl=300)
def get_schema_options(_service: JiraSchemaService) -> list[dict[str, str]]:
    return _service.get_schema_options()


@st.cache_data(ttl=300)
def get_object_types(
    _service: JiraSchemaService,
    schema_id: str,
) -> list[dict[str, object]]:
    return _service.get_object_types_for_schema(schema_id)


@st.cache_data(ttl=300)
def get_required_columns(
    _service: JiraSchemaService,
    object_type_id: str,
) -> list[str]:
    return _service.get_required_columns_for_object_type(object_type_id)


@st.cache_data(ttl=300)
def get_attribute_details(
    _service: JiraSchemaService,
    object_type_id: str,
) -> list[dict[str, object]]:
    return _service.get_attribute_details_for_object_type(object_type_id)


@st.cache_data(ttl=120)
def get_objects_for_object_type(
    _service: JiraSchemaService,
    object_type_name: str,
    max_results: int,
    include_system_columns: bool,
) -> dict[str, object]:
    return _service.get_objects_for_object_type(
        object_type_name=object_type_name,
        max_results=max_results,
        include_system_columns=include_system_columns,
    )


def main() -> None:
    st.title("Carga masiva demo hacia Jira Assets")
    st.write(
        "Configura el destino en Jira Assets, sube un Excel y revisa una simulación "
        "de carga. Esta app solo lee configuración desde Jira y no escribe objetos."
    )

    # Jira configuration is loaded once at the top so the rest of the UI can
    # depend on a concrete read-only Assets service.
    settings = load_jira_settings()
    service = render_jira_configuration(settings)

    if service is None:
        st.stop()

    # The selected schema, object type mode, and required attributes define how
    # the uploaded Excel will be interpreted.
    target_config = render_target_selection(service)

    if target_config is None:
        st.info("Selecciona un schema y un modo de carga para continuar.")
        st.stop()

    # The existing upload, preview, validation, metrics, and dry-run flow stays
    # isolated from the Jira API client.
    render_excel_flow(target_config)


def render_jira_configuration(settings: JiraSettings) -> JiraSchemaService | None:
    st.header("Configuración de destino Jira Assets")

    missing_values = settings.missing_values()
    if missing_values:
        st.warning(
            "Falta configuración para conectar con Jira Assets: "
            + ", ".join(missing_values)
        )
        st.code(
            "\n".join(
                [
                    "JIRA_BASE_URL=https://tu-sitio.atlassian.net",
                    "JIRA_EMAIL=usuario@empresa.com",
                    "JIRA_API_TOKEN=tu-api-token",
                    "JIRA_WORKSPACE_ID=tu-workspace-id",
                    "JIRA_CLOUD_ID=tu-cloud-id",
                ]
            ),
            language="bash",
        )
        st.caption(
            "Puedes crear un archivo .env en la raíz del proyecto o exportar estas "
            "variables antes de ejecutar Streamlit."
        )
        return None

    st.success("Configuración Jira Assets cargada desde variables de entorno.")
    st.caption(f"Workspace configurado: {settings.workspace_id}")
    if settings.loaded_env_path:
        st.caption(f"Archivo .env detectado: {settings.loaded_env_path}")
    return get_schema_service(settings)


def render_target_selection(
    service: JiraSchemaService,
) -> dict[str, object] | None:
    col_refresh, _ = st.columns([1, 4])
    with col_refresh:
        refresh_schemas = st.button("Actualizar schemas", type="primary")

    if refresh_schemas or "schemas" not in st.session_state:
        try:
            get_schema_options.clear()
            get_object_types.clear()
            get_attribute_details.clear()
            get_objects_for_object_type.clear()
            st.session_state.pop("selected_object_result", None)
            st.session_state["schemas"] = get_schema_options(service)
        except JiraAssetsClientError as exc:
            st.error(str(exc))
            return None

    schemas = st.session_state.get("schemas", [])
    if not schemas:
        return None

    schema_by_label = {
        f"{schema['name']} ({schema['id']})": schema
        for schema in schemas
    }
    selected_schema_label = st.selectbox(
        "Selecciona un schema",
        options=list(schema_by_label),
    )
    selected_schema = schema_by_label[selected_schema_label]

    try:
        object_types = get_object_types(service, selected_schema["id"])
    except JiraAssetsClientError as exc:
        st.error(str(exc))
        return None

    if not object_types:
        st.warning("El schema seleccionado no tiene tipos de objeto disponibles.")
        return None

    object_type_by_name = {
        str(object_type["name"]).strip(): object_type
        for object_type in object_types
    }
    selected_type_name_for_view = st.selectbox(
        "Selecciona un tipo de objeto",
        options=list(object_type_by_name),
    )
    selected_type_for_view = object_type_by_name[selected_type_name_for_view]

    previous_view_type = st.session_state.get("current_object_type_view")
    if previous_view_type != selected_type_name_for_view:
        st.session_state["current_object_type_view"] = selected_type_name_for_view
        st.session_state.pop("selected_object_result", None)

    render_object_type_viewer(service, object_types, selected_type_for_view)

    load_mode = st.radio(
        "Modo de carga masiva",
        options=[LOAD_MODE_SPECIFIC, LOAD_MODE_SCHEMA],
        horizontal=True,
    )

    if load_mode == LOAD_MODE_SPECIFIC:
        selected_type = selected_type_for_view
        required_columns_by_type = load_required_columns(
            service,
            [selected_type],
        )

        return {
            "schema_name": selected_schema["name"],
            "load_mode": load_mode,
            "selected_object_type": selected_type,
            "selected_object_types": [selected_type],
            "required_columns_by_type": required_columns_by_type,
        }

    selected_type_names = st.multiselect(
        "Tipos de objeto incluidos",
        options=list(object_type_by_name),
        default=[selected_type_name_for_view],
    )
    selected_types = [object_type_by_name[name] for name in selected_type_names]

    if not selected_types:
        st.warning("Selecciona al menos un tipo de objeto para el schema completo.")
        return None

    required_columns_by_type = load_required_columns(service, selected_types)

    st.caption(
        f"En modo schema completo el Excel debe incluir la columna {OBJECT_TYPE_COLUMN}."
    )

    return {
        "schema_name": selected_schema["name"],
        "load_mode": load_mode,
        "selected_object_type": None,
        "selected_object_types": selected_types,
        "required_columns_by_type": required_columns_by_type,
    }


def render_object_type_viewer(
    service: JiraSchemaService,
    object_types: list[dict[str, object]],
    selected_object_type: dict[str, object],
) -> None:
    object_type_name = str(selected_object_type["name"]).strip()
    object_type_id = str(selected_object_type["id"])

    st.subheader("Tipo de objeto seleccionado")

    st.write(f"Tipo seleccionado: **{object_type_name}**")
    st.write(f"Object Type ID: `{object_type_id}`")
    st.write(f"Objetos actuales reportados por el schema: `{selected_object_type.get('object_count', 0)}`")

    render_relationship_map(service, object_types, source_type_name=object_type_name)

    show_all_columns = st.checkbox(
        "Mostrar columnas de sistema",
        value=False,
        help="Incluye Key, Created, Updated y otras columnas administradas por Assets.",
    )
    max_results = st.number_input(
        "Máximo de objetos a cargar",
        min_value=10,
        max_value=500,
        value=100,
        step=10,
    )

    if st.button("Cargar objetos y atributos"):
        try:
            object_result = get_objects_for_object_type(
                service,
                object_type_name,
                int(max_results),
                show_all_columns,
            )
        except JiraAssetsClientError as exc:
            st.error(f"No se pudieron cargar objetos: {exc}")
            return

        objects = object_result.get("rows", [])
        total_objects = int(object_result.get("total", len(objects)))
        st.session_state["selected_object_result"] = {
            "object_type_id": object_type_id,
            "object_type_name": object_type_name,
            "total": total_objects,
            "rows": objects,
        }

    selected_object_result = st.session_state.get("selected_object_result")
    if (
        isinstance(selected_object_result, dict)
        and selected_object_result.get("object_type_id") == object_type_id
    ):
        st.success(f"Objetos encontrados: {selected_object_result['total']}")
        rows = selected_object_result.get("rows", [])
        if rows:
            st.dataframe(pd.DataFrame(rows), width="stretch")
        else:
            st.info("No hay objetos creados para este tipo.")

    try:
        attributes = get_attribute_details(service, object_type_id)
    except JiraAssetsClientError as exc:
        st.error(f"No se pudieron cargar atributos: {exc}")
        return

    if not attributes:
        st.info("Este tipo de objeto no tiene atributos visibles desde la API.")
        return

    with st.expander("Ver definición de atributos"):
        object_type_name_by_id = {
            str(object_type["id"]): str(object_type["name"]).strip()
            for object_type in object_types
        }
        attributes_dataframe = build_attribute_view(attributes, object_type_name_by_id)
        st.dataframe(attributes_dataframe, width="stretch")


def render_relationship_map(
    service: JiraSchemaService,
    object_types: list[dict[str, object]],
    source_type_name: str | None = None,
) -> None:
    object_type_name_by_id = {
        str(object_type["id"]): str(object_type["name"]).strip()
        for object_type in object_types
    }
    relationships = []

    for object_type in object_types:
        current_source_type_name = str(object_type["name"]).strip()

        if source_type_name and current_source_type_name != source_type_name:
            continue

        try:
            attributes = get_attribute_details(service, str(object_type["id"]))
        except JiraAssetsClientError as exc:
            st.error(
                f"No se pudieron cargar relaciones de {current_source_type_name}: {exc}"
            )
            continue

        for attribute in attributes:
            related_type_id = str(attribute.get("ID tipo relacionado", ""))
            if not related_type_id:
                continue

            relationships.append(
                {
                    "Tipo origen": current_source_type_name,
                    "Atributo relación": attribute["Nombre atributo"],
                    "Tipo destino": object_type_name_by_id.get(
                        related_type_id,
                        f"ID {related_type_id}",
                    ),
                    "ID destino": related_type_id,
                }
            )

    if not relationships:
        st.info("No se detectaron relaciones para este tipo de objeto.")
        return

    st.caption("Relaciones detectadas")
    st.dataframe(pd.DataFrame(relationships), width="stretch")


def build_attribute_view(
    attributes: list[dict[str, object]],
    object_type_name_by_id: dict[str, str],
) -> pd.DataFrame:
    visible_rows = []

    for attribute in attributes:
        if attribute.get("_is_system") or attribute.get("_is_hidden"):
            continue

        related_type_id = str(attribute.get("ID tipo relacionado", ""))
        visible_rows.append(
            {
                "ID atributo": attribute["ID atributo"],
                "Nombre atributo": attribute["Nombre atributo"],
                "Tipo": attribute["Tipo"],
                "Relación": object_type_name_by_id.get(related_type_id, ""),
            }
        )

    return pd.DataFrame(visible_rows)


def load_required_columns(
    service: JiraSchemaService,
    object_types: list[dict[str, object]],
) -> dict[str, list[str]]:
    required_columns_by_type: dict[str, list[str]] = {}

    for object_type in object_types:
        type_name = str(object_type["name"])
        type_id = str(object_type["id"])

        try:
            required_columns_by_type[type_name] = get_required_columns(service, type_id)
        except JiraAssetsClientError as exc:
            st.error(f"No se pudieron leer atributos para {type_name}: {exc}")
            required_columns_by_type[type_name] = []

    return required_columns_by_type


def render_excel_flow(target_config: dict[str, object]) -> None:
    st.header("Archivo Excel")
    render_required_columns(target_config)

    # The file remains local to the Streamlit session. No rows are written or
    # sent back to Jira in this demo stage.
    uploaded_file = st.file_uploader(
        "Archivo Excel",
        type=["xlsx"],
        accept_multiple_files=False,
    )

    if uploaded_file is None:
        st.info("Sube un archivo `.xlsx` para comenzar la validación.")
        return

    try:
        dataframe = read_excel(uploaded_file)
    except Exception as exc:
        st.error(f"No se pudo leer el archivo Excel: {exc}")
        return

    if dataframe.empty:
        st.warning("El archivo no contiene filas para procesar.")
        return

    st.subheader("Vista previa")
    st.dataframe(dataframe.head(20), width="stretch")

    validated_dataframe = validate_dataframe(dataframe, target_config)
    dry_run_dataframe = build_dry_run(
        validated_dataframe,
        schema_name=str(target_config["schema_name"]),
        default_object_type_name=get_default_object_type_name(target_config),
    )

    render_validation_metrics(validated_dataframe)

    st.subheader("Resultado por fila")
    st.dataframe(validated_dataframe, width="stretch")

    st.subheader("Dry-run de carga simulada")
    st.dataframe(dry_run_dataframe, width="stretch")

    st.caption(
        "Acción simulada: CREATE_OR_UPDATE. No se crean ni actualizan objetos en Jira."
    )


def render_required_columns(target_config: dict[str, object]) -> None:
    required_columns_by_type = target_config["required_columns_by_type"]
    assert isinstance(required_columns_by_type, dict)

    st.subheader("Columnas requeridas por el destino")
    if not required_columns_by_type:
        st.info("No se detectaron atributos requeridos editables.")
        return

    required_rows = [
        {
            "Tipo de objeto": object_type_name,
            "Columnas requeridas": ", ".join(required_columns) or "Sin columnas requeridas",
        }
        for object_type_name, required_columns in required_columns_by_type.items()
    ]
    st.dataframe(pd.DataFrame(required_rows), width="stretch")


def validate_dataframe(
    dataframe: pd.DataFrame,
    target_config: dict[str, object],
) -> pd.DataFrame:
    load_mode = target_config["load_mode"]
    required_columns_by_type = target_config["required_columns_by_type"]
    assert isinstance(required_columns_by_type, dict)

    if load_mode == LOAD_MODE_SPECIFIC:
        selected_object_type = target_config["selected_object_type"]
        assert isinstance(selected_object_type, dict)
        object_type_name = str(selected_object_type["name"])

        return validate_for_specific_object_type(
            dataframe=dataframe,
            required_columns=required_columns_by_type.get(object_type_name, []),
            object_type_name=object_type_name,
        )

    selected_object_types = target_config["selected_object_types"]
    assert isinstance(selected_object_types, list)
    selected_object_type_names = [
        str(object_type["name"])
        for object_type in selected_object_types
    ]

    return validate_for_schema_complete(
        dataframe=dataframe,
        required_columns_by_type=required_columns_by_type,
        selected_object_types=selected_object_type_names,
    )


def render_validation_metrics(validated_dataframe: pd.DataFrame) -> None:
    total_rows = len(validated_dataframe)
    valid_rows = int((validated_dataframe["validation_status"] == STATUS_VALID).sum())
    review_rows = int(
        (validated_dataframe["validation_status"] == STATUS_REVIEW_REQUIRED).sum()
    )
    error_rows = int((validated_dataframe["validation_status"] == STATUS_ERROR).sum())

    st.subheader("Resumen de validación")
    col_total, col_valid, col_review, col_error = st.columns(4)
    col_total.metric("Total filas", total_rows)
    col_valid.metric("Válidas", valid_rows)
    col_review.metric("Revisión requerida", review_rows)
    col_error.metric("Errores", error_rows)


def get_default_object_type_name(target_config: dict[str, object]) -> str:
    selected_object_type = target_config.get("selected_object_type")
    if isinstance(selected_object_type, dict):
        return str(selected_object_type.get("name", ""))

    return ""


if __name__ == "__main__":
    main()
