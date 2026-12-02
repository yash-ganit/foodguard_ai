import logging
import os
from pathlib import Path
from urllib.parse import urlparse

import pg8000.native
from databricks import sql
from databricks.sdk import WorkspaceClient
from dotenv import load_dotenv

load_dotenv(Path(__file__).with_name(".env"))
logger = logging.getLogger(__name__)


def _required_setting(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"Set {name} in backend/foodguard_apis/.env.")
    return value


def create_workspace_client() -> WorkspaceClient:
    hostname = _required_setting("DATABRICKS_SERVER_HOSTNAME")
    profile = os.getenv("DATABRICKS_PROFILE", "foodguard_ai")
    return WorkspaceClient(host=f"https://{hostname}", profile=profile)


def connect_gold():
    logger.debug("Connecting to Databricks Gold")
    workspace = create_workspace_client()
    hostname = urlparse(workspace.config.host).hostname
    if not hostname:
        raise RuntimeError("The Databricks profile has no workspace hostname.")

    return sql.connect(
        server_hostname=hostname,
        http_path=_required_setting("DATABRICKS_HTTP_PATH"),
        credentials_provider=lambda: workspace.config.authenticate,
    )


def connect_lakebase(timeout: int = 30):
    logger.debug("Connecting to Lakebase")
    workspace = create_workspace_client()
    endpoint = _required_setting("LAKEBASE_ENDPOINT")
    credential = workspace.postgres.generate_database_credential(endpoint=endpoint)
    user = os.getenv("LAKEBASE_USER") or workspace.current_user.me().user_name

    return pg8000.native.Connection(
        user=user,
        password=credential.token,
        host=_required_setting("LAKEBASE_HOST"),
        port=int(os.getenv("LAKEBASE_PORT", "5432")),
        database=_required_setting("LAKEBASE_DATABASE"),
        ssl_context=True,
        timeout=timeout,
    )
