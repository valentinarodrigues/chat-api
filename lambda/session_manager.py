import os
from datetime import datetime, timezone

import boto3

dynamodb = boto3.resource("dynamodb")


class SessionManager:
    def __init__(self, session_id: str, role: str):
        self.session_id = session_id
        self.role = role
        self._table = dynamodb.Table(os.environ["SESSIONS_TABLE"])

    def load(self) -> list:
        resp = self._table.get_item(Key={"sessionId": self.session_id})
        return resp.get("Item", {}).get("messages", [])

    def save(self, messages: list) -> None:
        self._table.put_item(
            Item={
                "sessionId": self.session_id,
                "role": self.role,
                "messages": messages,
                "updatedAt": datetime.now(timezone.utc).isoformat(),
            }
        )
