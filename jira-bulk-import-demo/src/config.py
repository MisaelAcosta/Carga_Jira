import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


@dataclass(frozen=True)
class JiraSettings:
    base_url: str
    email: str
    api_token: str
    workspace_id: str
    cloud_id: str
    loaded_env_path: str = ""

    @property
    def assets_api_base_url(self) -> str:
        """Build the Assets API base URL for read-only calls."""
        return self.assets_api_base_urls[0]

    @property
    def assets_api_base_urls(self) -> list[str]:
        """Return supported read-only Assets API base URLs in preferred order."""
        urls = []

        if self.cloud_id:
            urls.append(
                f"https://api.atlassian.com/ex/jira/{self.cloud_id}"
                f"/jsm/assets/workspace/{self.workspace_id}/v1"
            )

        urls.append(
            f"https://api.atlassian.com/jsm/insight/workspace/{self.workspace_id}/v1"
        )

        if self.base_url:
            urls.append(f"{self.base_url.rstrip('/')}/rest/assets/1.0")

        return list(dict.fromkeys(urls))

    def missing_values(self) -> list[str]:
        missing = []

        if not self.email:
            missing.append("JIRA_EMAIL")
        if not self.api_token:
            missing.append("JIRA_API_TOKEN")
        if not self.workspace_id:
            missing.append("JIRA_WORKSPACE_ID")
        if not self.cloud_id and not self.base_url:
            missing.append("JIRA_CLOUD_ID or JIRA_BASE_URL")

        return missing


def load_jira_settings() -> JiraSettings:
    """Load Jira configuration from local/parent .env and environment variables."""
    loaded_env_path = _load_first_available_env_file()

    return JiraSettings(
        base_url=os.getenv("JIRA_BASE_URL", "").strip(),
        email=os.getenv("JIRA_EMAIL", "").strip(),
        api_token=os.getenv("JIRA_API_TOKEN", "").strip(),
        workspace_id=os.getenv("JIRA_WORKSPACE_ID", "").strip(),
        cloud_id=os.getenv("JIRA_CLOUD_ID", "").strip(),
        loaded_env_path=loaded_env_path,
    )


def _load_first_available_env_file() -> str:
    candidate_paths = [
        Path.cwd() / ".env",
        Path.cwd().parent / ".env",
        Path(__file__).resolve().parents[1] / ".env",
        Path(__file__).resolve().parents[2] / ".env",
    ]

    for path in candidate_paths:
        if path.exists():
            load_dotenv(dotenv_path=path, override=False)
            return str(path)

    load_dotenv()
    return ""
