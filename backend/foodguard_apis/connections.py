"""Backwards-compatible connection imports.

The implementation moved to ``repositories.connection``. This module remains
so existing imports (including ``ai.rag.retrieval``) keep working.
"""

from repositories.connection import (  # noqa: F401
    connect_gold,
    connect_lakebase,
    create_workspace_client,
)
