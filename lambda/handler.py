import json
import uuid

from chat_engine import ChatEngine
from session_manager import SessionManager

VALID_ROLES = {"consumer", "product_owner", "developer"}


def lambda_handler(event, context):
    try:
        body = json.loads(event.get("body") or "{}")

        role = str(body.get("role", "")).lower()
        message = str(body.get("message", "")).strip()
        session_id = str(body.get("sessionId", "")).strip() or str(uuid.uuid4())

        if role not in VALID_ROLES:
            return _resp(400, {"error": f"role must be one of: {', '.join(sorted(VALID_ROLES))}"})
        if not message:
            return _resp(400, {"error": "message is required"})

        session = SessionManager(session_id=session_id, role=role)
        history = session.load()

        engine = ChatEngine(role=role)
        reply, updated_history = engine.chat(message=message, history=history)

        session.save(updated_history)

        return _resp(200, {"sessionId": session_id, "role": role, "reply": reply})

    except Exception as exc:
        print(f"Unhandled error: {exc}")
        return _resp(500, {"error": "Internal server error"})


def _resp(status: int, body: dict) -> dict:
    return {
        "statusCode": status,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
        },
        "body": json.dumps(body),
    }
