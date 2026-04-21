import json
import os
import re
import boto3
import requests
from requests.auth import HTTPBasicAuth

_secret_cache: dict = {}


def _confluence_config():
    arn = os.environ["CONFLUENCE_SECRET_ARN"]
    if arn not in _secret_cache:
        raw = boto3.client("secretsmanager").get_secret_value(SecretId=arn)
        _secret_cache[arn] = json.loads(raw["SecretString"])
    cfg = _secret_cache[arn]
    return cfg["base_url"].rstrip("/"), HTTPBasicAuth(cfg["email"], cfg["api_token"])


SEARCH_CONFLUENCE_TOOL = {
    "type": "function",
    "function": {
        "name": "search_confluence",
        "description": "Search Confluence pages and documentation (read-only).",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Search text or CQL query",
                },
                "space_key": {
                    "type": "string",
                    "description": "Confluence space key to scope search (optional)",
                },
                "limit": {
                    "type": "integer",
                    "description": "Max results to return (default 10)",
                },
            },
            "required": ["query"],
        },
    },
}

GET_CONFLUENCE_PAGE_TOOL = {
    "type": "function",
    "function": {
        "name": "get_confluence_page",
        "description": "Get the content of a Confluence page by page ID (read-only).",
        "parameters": {
            "type": "object",
            "properties": {
                "page_id": {
                    "type": "string",
                    "description": "Confluence page ID (numeric string)",
                },
            },
            "required": ["page_id"],
        },
    },
}


def search_confluence(query: str, space_key: str = None, limit: int = 10):
    base_url, auth = _confluence_config()
    cql = f'text ~ "{query}" AND type IN (page, blogpost)'
    if space_key:
        cql += f' AND space = "{space_key}"'

    resp = requests.get(
        f"{base_url}/wiki/rest/api/content/search",
        auth=auth,
        params={"cql": cql, "limit": int(limit or 10)},
        timeout=10,
    )
    resp.raise_for_status()
    data = resp.json()
    return {
        "total": data.get("totalSize", 0),
        "results": [
            {
                "id": r["id"],
                "title": r["title"],
                "type": r["type"],
                "url": f"{base_url}/wiki{r['_links']['webui']}",
            }
            for r in data.get("results", [])
        ],
    }


def get_confluence_page(page_id: str):
    base_url, auth = _confluence_config()
    resp = requests.get(
        f"{base_url}/wiki/rest/api/content/{page_id}",
        auth=auth,
        params={"expand": "body.view,version,space"},
        timeout=10,
    )
    resp.raise_for_status()
    data = resp.json()

    body_html = (data.get("body") or {}).get("view", {}).get("value", "")
    body_text = re.sub(r"<[^>]+>", " ", body_html)
    body_text = re.sub(r"\s+", " ", body_text).strip()

    return {
        "id": data["id"],
        "title": data["title"],
        "space": (data.get("space") or {}).get("key"),
        "version": (data.get("version") or {}).get("number"),
        "url": f"{base_url}/wiki{data['_links']['webui']}",
        "body": body_text[:4000],
    }
