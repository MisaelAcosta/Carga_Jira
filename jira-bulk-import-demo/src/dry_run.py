import pandas as pd


DRY_RUN_ACTION = "CREATE_OR_UPDATE"


def build_dry_run(
    validated_dataframe: pd.DataFrame,
    schema_name: str = "",
    default_object_type_name: str = "",
) -> pd.DataFrame:
    """Build the simulated Jira Assets load table."""
    dry_run_dataframe = pd.DataFrame()
    dry_run_dataframe["Acción simulada"] = [DRY_RUN_ACTION] * len(validated_dataframe)
    dry_run_dataframe["Schema destino"] = schema_name
    dry_run_dataframe["Tipo de objeto destino"] = _resolve_target_object_type(
        validated_dataframe,
        default_object_type_name,
    )
    dry_run_dataframe["Nombre"] = _resolve_name(validated_dataframe)
    dry_run_dataframe["Estado de validación"] = validated_dataframe.get(
        "validation_status",
        "",
    )
    dry_run_dataframe["Errores"] = validated_dataframe.get("validation_errors", "")
    dry_run_dataframe["Escritura real en Jira"] = False

    return dry_run_dataframe


def _resolve_target_object_type(
    validated_dataframe: pd.DataFrame,
    default_object_type_name: str,
) -> pd.Series | str:
    if "target_object_type" in validated_dataframe.columns:
        return validated_dataframe["target_object_type"]

    return default_object_type_name


def _resolve_name(validated_dataframe: pd.DataFrame) -> pd.Series | str:
    for candidate in ("Nombre", "Name"):
        if candidate in validated_dataframe.columns:
            return validated_dataframe[candidate]

    return ""
