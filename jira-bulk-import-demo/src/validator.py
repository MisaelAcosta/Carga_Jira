from dataclasses import dataclass

import pandas as pd


STATUS_VALID = "VALID"
STATUS_REVIEW_REQUIRED = "REVIEW_REQUIRED"
STATUS_ERROR = "ERROR"
LOAD_MODE_SPECIFIC = "Tipo específico"
LOAD_MODE_SCHEMA = "Schema completo"
OBJECT_TYPE_COLUMN = "Tipo de Objeto"

REQUIRED_COLUMNS = [
    "Nombre",
    "Modelo",
    "Número de serie",
    "Estado",
    "IP de administración",
    "Ubicación",
]

OPTIONAL_COLUMNS = [
    "Proveedor",
    "Firmware/Software version",
]


@dataclass(frozen=True)
class ColumnValidationResult:
    is_valid: bool
    missing_columns: list[str]


def validate_columns(dataframe: pd.DataFrame) -> ColumnValidationResult:
    """Keep the original demo column validation for backwards compatibility."""
    missing_columns = [
        column for column in REQUIRED_COLUMNS if column not in dataframe.columns
    ]

    return ColumnValidationResult(
        is_valid=len(missing_columns) == 0,
        missing_columns=missing_columns,
    )


def validate_rows(dataframe: pd.DataFrame) -> pd.DataFrame:
    """Keep the original Switch validation flow available for simple demos."""
    return validate_for_specific_object_type(
        dataframe=dataframe,
        required_columns=REQUIRED_COLUMNS,
        object_type_name="Switch",
    )


def validate_for_specific_object_type(
    dataframe: pd.DataFrame,
    required_columns: list[str],
    object_type_name: str,
) -> pd.DataFrame:
    """Validate all rows against one selected Jira Assets object type."""
    validated_dataframe = dataframe.copy()
    missing_columns = _missing_columns(validated_dataframe, required_columns)

    validated_dataframe["target_object_type"] = object_type_name

    if missing_columns:
        validated_dataframe["validation_status"] = STATUS_ERROR
        validated_dataframe["validation_errors"] = (
            "Missing required columns: " + ", ".join(missing_columns)
        )
        return validated_dataframe

    row_errors = validated_dataframe.apply(
        lambda row: _missing_required_values(row, required_columns),
        axis=1,
    )

    validated_dataframe["validation_status"] = row_errors.apply(
        lambda errors: STATUS_VALID if not errors else STATUS_REVIEW_REQUIRED
    )
    validated_dataframe["validation_errors"] = row_errors.apply(
        lambda errors: "" if not errors else "Missing required fields: " + ", ".join(errors)
    )

    return validated_dataframe


def validate_for_schema_complete(
    dataframe: pd.DataFrame,
    required_columns_by_type: dict[str, list[str]],
    selected_object_types: list[str],
) -> pd.DataFrame:
    """Validate each row using the type declared in the Tipo de Objeto column."""
    validated_dataframe = dataframe.copy()

    if OBJECT_TYPE_COLUMN not in validated_dataframe.columns:
        validated_dataframe["target_object_type"] = ""
        validated_dataframe["validation_status"] = STATUS_ERROR
        validated_dataframe["validation_errors"] = (
            f"Missing required column: {OBJECT_TYPE_COLUMN}"
        )
        return validated_dataframe

    selected_types = set(selected_object_types)
    configured_types = set(required_columns_by_type)
    allowed_types = selected_types & configured_types

    validation_results = validated_dataframe.apply(
        lambda row: _validate_schema_row(row, required_columns_by_type, allowed_types),
        axis=1,
    )

    validated_dataframe["target_object_type"] = validated_dataframe[
        OBJECT_TYPE_COLUMN
    ].apply(_clean_value)
    validated_dataframe["validation_status"] = validation_results.apply(
        lambda result: result[0]
    )
    validated_dataframe["validation_errors"] = validation_results.apply(
        lambda result: result[1]
    )

    return validated_dataframe


def _validate_schema_row(
    row: pd.Series,
    required_columns_by_type: dict[str, list[str]],
    allowed_types: set[str],
) -> tuple[str, str]:
    object_type_name = _clean_value(row.get(OBJECT_TYPE_COLUMN))

    if not object_type_name:
        return STATUS_ERROR, f"Missing required field: {OBJECT_TYPE_COLUMN}"

    if object_type_name not in allowed_types:
        return (
            STATUS_ERROR,
            f"Object type is not selected or does not exist: {object_type_name}",
        )

    required_columns = required_columns_by_type.get(object_type_name, [])
    missing_columns = [column for column in required_columns if column not in row.index]

    if missing_columns:
        return STATUS_ERROR, "Missing required columns: " + ", ".join(missing_columns)

    missing_values = _missing_required_values(row, required_columns)
    if missing_values:
        return STATUS_REVIEW_REQUIRED, "Missing required fields: " + ", ".join(
            missing_values
        )

    return STATUS_VALID, ""


def _missing_columns(dataframe: pd.DataFrame, required_columns: list[str]) -> list[str]:
    return [column for column in required_columns if column not in dataframe.columns]


def _missing_required_values(row: pd.Series, required_columns: list[str]) -> list[str]:
    return [
        column
        for column in required_columns
        if _clean_value(row.get(column)) == ""
    ]


def _clean_value(value: object) -> str:
    if pd.isna(value):
        return ""

    return str(value).strip()
