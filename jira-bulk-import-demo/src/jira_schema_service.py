from typing import Any

from src.jira_assets_client import JiraAssetsClient


class JiraSchemaService:
    """Prepare Jira Assets schema data for Streamlit and validation."""

    def __init__(self, client: JiraAssetsClient) -> None:
        self.client = client

    def get_schema_options(self) -> list[dict[str, str]]:
        schemas = self.client.list_schemas()
        return [
            {
                "id": str(schema.get("id", "")),
                "name": str(schema.get("name", "")),
                "object_schema_key": str(schema.get("objectSchemaKey", "")),
            }
            for schema in schemas
            if schema.get("id") and schema.get("name")
        ]

    def get_object_types_for_schema(self, schema_id: str) -> list[dict[str, Any]]:
        object_types = self.client.list_object_types_flat(schema_id)
        return [
            {
                "id": str(object_type.get("id", "")),
                "name": str(object_type.get("name", "")),
                "object_count": int(object_type.get("objectCount") or 0),
                "schema_id": str(object_type.get("objectSchemaId", schema_id)),
            }
            for object_type in object_types
            if object_type.get("id") and object_type.get("name")
        ]

    def get_object_type_detail(self, object_type_id: str) -> dict[str, Any]:
        object_type = self.client.get_object_type(object_type_id)
        return {
            "id": str(object_type.get("id", "")),
            "name": str(object_type.get("name", "")),
            "description": str(object_type.get("description", "")),
            "object_count": int(object_type.get("objectCount") or 0),
            "schema_id": str(object_type.get("objectSchemaId", "")),
            "created": str(object_type.get("created", "")),
            "updated": str(object_type.get("updated", "")),
        }

    def get_required_columns_for_object_type(self, object_type_id: str) -> list[str]:
        attributes = self.client.list_object_type_attributes(object_type_id)
        return [
            str(attribute.get("name", ""))
            for attribute in attributes
            if _is_required_user_attribute(attribute)
        ]

    def get_attribute_names_for_object_type(self, object_type_id: str) -> list[str]:
        attributes = self.client.list_object_type_attributes(object_type_id)
        return [
            str(attribute.get("name", ""))
            for attribute in attributes
            if attribute.get("name")
        ]

    def get_attribute_details_for_object_type(
        self,
        object_type_id: str,
    ) -> list[dict[str, Any]]:
        attributes = self.client.list_object_type_attributes(object_type_id)
        return [_build_attribute_detail(attribute) for attribute in attributes]

    def get_objects_for_object_type(
        self,
        object_type_name: str,
        max_results: int = 100,
        include_system_columns: bool = False,
    ) -> dict[str, Any]:
        payload = self.client.search_objects_by_aql(
            aql_query=f'objectType = "{_escape_aql_value(object_type_name)}"',
            max_results=max_results,
            include_attributes=True,
        )

        attribute_by_id = {
            str(attribute.get("id")): attribute
            for attribute in payload.get("objectTypeAttributes", [])
        }
        rows = [
            _build_object_row(object_entry, attribute_by_id, include_system_columns)
            for object_entry in payload.get("values", [])
        ]

        return {
            "total": int(payload.get("total") or len(rows)),
            "rows": rows,
        }


def _is_required_user_attribute(attribute: dict[str, Any]) -> bool:
    """Keep required editable attributes and skip system-managed fields."""
    minimum_cardinality = int(attribute.get("minimumCardinality") or 0)

    return (
        minimum_cardinality > 0
        and bool(attribute.get("editable", True))
        and not bool(attribute.get("system", False))
        and not bool(attribute.get("hidden", False))
        and bool(attribute.get("name"))
    )


def _build_attribute_detail(attribute: dict[str, Any]) -> dict[str, Any]:
    default_type = attribute.get("defaultType") or {}
    reference_type = attribute.get("referenceType") or {}

    return {
        "ID atributo": str(attribute.get("id", "")),
        "Nombre atributo": str(attribute.get("name", "")),
        "Tipo": str(default_type.get("name") or reference_type.get("name") or ""),
        "ID tipo relacionado": str(attribute.get("referenceObjectTypeId") or ""),
        "_is_system": bool(attribute.get("system", False)),
        "_is_hidden": bool(attribute.get("hidden", False)),
    }


def _build_object_row(
    object_entry: dict[str, Any],
    attribute_by_id: dict[str, dict[str, Any]],
    include_system_columns: bool,
) -> dict[str, Any]:
    row = {
        "ID": str(object_entry.get("id", "")),
        "Nombre": str(object_entry.get("label") or object_entry.get("name") or ""),
        "Tipo de Objeto": str((object_entry.get("objectType") or {}).get("name", "")),
    }

    for attribute in object_entry.get("attributes", []):
        attribute_id = str(attribute.get("objectTypeAttributeId", ""))
        attribute_meta = attribute_by_id.get(attribute_id, {})

        if not include_system_columns and bool(attribute_meta.get("system", False)):
            continue

        attribute_name = str(attribute_meta.get("name") or attribute_id)
        row[attribute_name] = _format_attribute_values(
            attribute.get("objectAttributeValues", [])
        )

    return row


def _format_attribute_values(values: list[dict[str, Any]]) -> str:
    display_values = [
        str(value.get("displayValue") or value.get("value") or "")
        for value in values
        if value.get("displayValue") or value.get("value")
    ]

    return ", ".join(display_values)


def _escape_aql_value(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')
