import base64
import json
import os
from pathlib import Path

import boto3
import requests
import yaml

_CATALOG_PATH = Path(__file__).parent.parent / "config" / "catalog.yaml"
_catalog_cache: list | None = None


def _catalog() -> list:
    global _catalog_cache
    if _catalog_cache is None:
        with open(_CATALOG_PATH) as f:
            _catalog_cache = (yaml.safe_load(f) or {}).get("apis", [])
    return _catalog_cache


def _score(api: dict, query: str) -> int:
    q = query.lower()
    score = 0
    if q in api.get("name", "").lower():        score += 4
    if q in api.get("description", "").lower(): score += 2
    for tag in api.get("tags", []):
        if q in tag.lower(): score += 2
    for ep in api.get("endpoints", []):
        if q in ep.get("summary", "").lower(): score += 1
    return score


def _format(api: dict) -> dict:
    return {
        "id":               api["id"],
        "name":             api["name"],
        "description":      api.get("description", ""),
        "product_page_url": api.get("product_page_url", ""),
        "tags":             api.get("tags", []),
        "version":          api.get("version", ""),
        "endpoints":        api.get("endpoints", []),
    }


# ── Tool definitions ──────────────────────────────────────────────────────────

DISCOVER_APIS_TOOL = {
    "type": "function",
    "function": {
        "name": "discover_apis",
        "description": (
            "Search the internal API catalog for APIs matching a keyword, use case, or domain. "
            "Returns matched APIs with their name, description, product page URL, and endpoint list. "
            "Use this when the user asks what APIs exist, needs a specific capability, or wants to explore."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Keyword or use-case description (e.g. 'weather', 'process a payment')",
                },
                "tags": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional tag filters (e.g. ['finance', 'billing'])",
                },
            },
            "required": ["query"],
        },
    },
}

BROWSE_TAGS_TOOL = {
    "type": "function",
    "function": {
        "name": "browse_api_tags",
        "description": (
            "List all available API categories and tags in the catalog. "
            "Use when the user wants to explore what domains or types of APIs are available."
        ),
        "parameters": {"type": "object", "properties": {}},
    },
}

GET_API_SPEC_TOOL = {
    "type": "function",
    "function": {
        "name": "get_api_spec",
        "description": (
            "Fetch the full OpenAPI 3.0 specification for an API by its catalog ID. "
            "Use this before drafting a request body so you understand the exact schema, "
            "required fields, and available endpoints."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "api_id": {
                    "type": "string",
                    "description": "API catalog ID (e.g. 'weather-product')",
                },
            },
            "required": ["api_id"],
        },
    },
}


# ── Tool implementations ───────────────────────────────────────────────────────

def discover_apis(query: str, tags: list | None = None) -> dict:
    apis = _catalog()

    if tags:
        tags_lower = [t.lower() for t in tags]
        apis = [a for a in apis if any(t in a.get("tags", []) for t in tags_lower)]

    scored = sorted(
        [(a, _score(a, query)) for a in apis],
        key=lambda x: x[1],
        reverse=True,
    )
    matched = [(a, s) for a, s in scored if s > 0]

    if not matched:
        return {
            "message": f"No exact matches for '{query}'. Showing full catalog.",
            "apis": [_format(a) for a in apis],
        }

    return {
        "query": query,
        "results": [_format(a) for a, _ in matched],
    }


def browse_api_tags() -> dict:
    counts: dict[str, int] = {}
    apis = _catalog()
    for api in apis:
        for tag in api.get("tags", []):
            counts[tag] = counts.get(tag, 0) + 1
    return {
        "total_apis": len(apis),
        "tags": sorted(counts.items(), key=lambda x: x[1], reverse=True),
    }


def get_api_spec(api_id: str) -> dict:
    apis = _catalog()
    api = next((a for a in apis if a["id"] == api_id), None)
    if not api:
        return {
            "error": f"API '{api_id}' not found in catalog",
            "available_ids": [a["id"] for a in apis],
        }

    parts = api["github_path"].split("/", 2)
    if len(parts) != 3:
        return {"error": f"Malformed github_path: {api['github_path']}"}
    owner, repo, file_path = parts

    secret = boto3.client("secretsmanager").get_secret_value(SecretId=os.environ["GITHUB_SECRET_ARN"])
    token = json.loads(secret["SecretString"])["token"]

    resp = requests.get(
        f"https://api.github.com/repos/{owner}/{repo}/contents/{file_path}",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        },
        timeout=10,
    )
    if resp.status_code == 404:
        return {"error": f"{file_path} not found in {owner}/{repo}"}
    resp.raise_for_status()

    raw = base64.b64decode(resp.json()["content"]).decode("utf-8")
    spec = yaml.safe_load(raw)

    return {"api_id": api_id, "base_url": api["base_url"], "spec": spec}
