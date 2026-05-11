from typing import Any

import requests
from requests.auth import HTTPBasicAuth

from src.config import JiraSettings


class JiraAssetsClientError(Exception):
    """Raised when a read-only Jira Assets request cannot be completed."""


class JiraAssetsClient:
    """Low-level read-only client for Jira Assets REST API."""

    def __init__(self, settings: JiraSettings, timeout_seconds: int = 30) -> None:
        self.settings = settings
        self.timeout_seconds = timeout_seconds
        self.session = requests.Session()
        self.session.headers.update({"Accept": "application/json"})

        if settings.api_token.startswith("Bearer "):
            self.session.headers.update({"Authorization": settings.api_token})
        else:
            self.session.auth = HTTPBasicAuth(settings.email, settings.api_token)

    def list_schemas(self) -> list[dict[str, Any]]:
        """Return available Assets schemas."""
        payload = self._get(
            "/objectschema/list",
            params={"startAt": 0, "maxResults": 100, "includeCounts": "true"},
        )
        return self._extract_collection(payload)

    def list_object_types_flat(self, schema_id: str) -> list[dict[str, Any]]:
        """Return object types for a schema as a flat list."""
        payload = self._get(
            f"/objectschema/{schema_id}/objecttypes/flat",
            params={"includeObjectCounts": "true"},
        )
        return self._extract_collection(payload)

    def get_object_type(self, object_type_id: str) -> dict[str, Any]:
        """Return detail for one object type."""
        payload = self._get(f"/objecttype/{object_type_id}")
        return payload if isinstance(payload, dict) else {}

    def list_object_type_attributes(self, object_type_id: str) -> list[dict[str, Any]]:
        """Return attributes configured for one object type."""
        payload = self._get(
            f"/objecttype/{object_type_id}/attributes",
            params={"onlyValueEditable": "false", "orderByName": "true"},
        )
        return self._extract_collection(payload)

    def search_objects_by_aql(
        self,
        aql_query: str,
        start_at: int = 0,
        max_results: int = 50,
        include_attributes: bool = True,
    ) -> dict[str, Any]:
        """Search Assets objects by AQL without creating or updating data."""
        payload = self._post(
            "/object/aql",
            params={
                "startAt": start_at,
                "maxResults": max_results,
                "includeAttributes": str(include_attributes).lower(),
            },
            json={"qlQuery": aql_query},
        )

        return payload if isinstance(payload, dict) else {}

    def _get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        if self.settings.missing_values():
            missing = ", ".join(self.settings.missing_values())
            raise JiraAssetsClientError(f"Faltan credenciales o configuración: {missing}")

        errors = []

        for base_url in self.settings.assets_api_base_urls:
            url = f"{base_url}{path}"

            try:
                response = self.session.get(
                    url,
                    params=params,
                    timeout=self.timeout_seconds,
                )
                response.raise_for_status()
                return response.json()
            except requests.HTTPError as exc:
                errors.append(self._build_http_error_message(response))
                if response.status_code not in (401, 403, 404):
                    raise JiraAssetsClientError(errors[-1]) from exc
            except requests.RequestException as exc:
                errors.append(f"{url}: {exc}")

        raise JiraAssetsClientError(
            "No se pudo leer Jira Assets con las rutas configuradas. "
            + " | ".join(errors)
        )

    def _post(
        self,
        path: str,
        params: dict[str, Any] | None = None,
        json: dict[str, Any] | None = None,
    ) -> Any:
        if self.settings.missing_values():
            missing = ", ".join(self.settings.missing_values())
            raise JiraAssetsClientError(f"Faltan credenciales o configuración: {missing}")

        errors = []

        for base_url in self.settings.assets_api_base_urls:
            url = f"{base_url}{path}"

            try:
                response = self.session.post(
                    url,
                    params=params,
                    json=json,
                    timeout=self.timeout_seconds,
                )
                response.raise_for_status()
                return response.json()
            except requests.HTTPError as exc:
                errors.append(self._build_http_error_message(response))
                if response.status_code not in (401, 403, 404):
                    raise JiraAssetsClientError(errors[-1]) from exc
            except requests.RequestException as exc:
                errors.append(f"{url}: {exc}")

        raise JiraAssetsClientError(
            "No se pudo leer Jira Assets con AQL. " + " | ".join(errors)
        )

    @staticmethod
    def _extract_collection(payload: Any) -> list[dict[str, Any]]:
        """Normalize Atlassian list responses that may use different keys."""
        if isinstance(payload, list):
            return payload

        if not isinstance(payload, dict):
            return []

        for key in ("values", "entries", "objectSchemas", "schemas"):
            value = payload.get(key)
            if isinstance(value, list):
                return value

        return []

    @staticmethod
    def _build_http_error_message(response: requests.Response) -> str:
        try:
            details = response.json()
        except ValueError:
            details = response.text

        return (
            "Jira Assets respondió con error "
            f"{response.status_code}: {details}"
        )
