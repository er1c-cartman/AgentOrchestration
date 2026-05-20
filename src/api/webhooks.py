"""Webhook management storage."""

import uuid
from dataclasses import dataclass, field
from typing import Dict, Optional


@dataclass
class WebhookStore:
    _items: Dict[str, Dict[str, Dict[str, str]]] = field(default_factory=dict)

    def create(
        self,
        workspace_id: str,
        url: str,
        description: Optional[str],
        created_by: str,
    ) -> Dict[str, str]:
        webhook = {
            "id": str(uuid.uuid4()),
            "url": url,
            "description": description or "",
            "created_by": created_by,
        }
        self._items.setdefault(workspace_id, {})[webhook["id"]] = webhook
        return webhook

    def list(self, workspace_id: str):
        return list(self._items.get(workspace_id, {}).values())

    def delete(self, workspace_id: str, webhook_id: str) -> bool:
        return (
            self._items.get(workspace_id, {}).pop(webhook_id, None)
            is not None
        )

    def clear(self) -> None:
        self._items.clear()
