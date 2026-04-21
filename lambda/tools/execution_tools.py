import json
import os

import boto3
import requests

_auth_cache: str | None = None


def _bearer_token() -> str:
    global _auth_cache
    if not _auth_cache:
        secret = boto3.client("secretsmanager").get_secret_value(
            SecretId=os.environ["API_AUTH_SECRET_ARN"]
        )
        _auth_cache = json.loads(secret["SecretString"])["token"]
    return _auth_cache


def _base_url(api_id: str) -> str:
    from tools.catalog_tools import _catalog
    api = next((a for a in _catalog() if a["id"] == api_id), None)
    if not api:
        raise ValueError(f"API '{api_id}' not found in catalog")
    return api["base_url"].rstrip("/")


EXECUTE_API_CALL_TOOL = {
    "type": "function",
    "function": {
        "name": "execute_api_call",
        "description": (
            "Execute an HTTP call to an internal API after the user has confirmed the drafted request. "
            "Only call this tool once the user has explicitly confirmed ('execute', 'yes, go ahead', "
            "'change X then execute', etc.). Never call without user confirmation."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "api_id": {
                    "type": "string",
                    "description": "API catalog ID (e.g. 'weather-product')",
                },
                "method": {
                    "type": "string",
                    "enum": ["GET", "POST", "PUT", "PATCH", "DELETE"],
                    "description": "HTTP method",
                },
                "path": {
                    "type": "string",
                    "description": "Endpoint path (e.g. /forecast/daily)",
                },
                "path_params": {
                    "type": "object",
                    "description": "Values to substitute into path placeholders (e.g. {id} → '123')",
                },
                "query_params": {
                    "type": "object",
                    "description": "URL query string parameters",
                },
                "body": {
                    "type": "object",
                    "description": "JSON request body for POST / PUT / PATCH",
                },
            },
            "required": ["api_id", "method", "path"],
        },
    },
}


def execute_api_call(
    api_id: str,
    method: str,
    path: str,
    path_params: dict | None = None,
    query_params: dict | None = None,
    body: dict | None = None,
) -> dict:
    resolved = path
    for k, v in (path_params or {}).items():
        resolved = resolved.replace(f"{{{k}}}", str(v))

    url = f"{_base_url(api_id)}{resolved}"

    resp = requests.request(
        method=method.upper(),
        url=url,
        headers={
            "Authorization": f"Bearer {_bearer_token()}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        params=query_params or {},
        json=body or None,
        timeout=30,
    )

    content_type = resp.headers.get("content-type", "")
    response_body = resp.json() if "application/json" in content_type else resp.text

    return {
        "success":     resp.ok,
        "status_code": resp.status_code,
        "url":         url,
        "method":      method.upper(),
        "request_body": body,
        "response":    response_body,
    }
