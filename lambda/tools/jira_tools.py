import json
import os
import boto3
import requests
from requests.auth import HTTPBasicAuth

_secret_cache: dict = {}


def _jira_config():
    arn = os.environ["JIRA_SECRET_ARN"]
    if arn not in _secret_cache:
        raw = boto3.client("secretsmanager").get_secret_value(SecretId=arn)
        _secret_cache[arn] = json.loads(raw["SecretString"])
    cfg = _secret_cache[arn]
    return cfg["base_url"].rstrip("/"), HTTPBasicAuth(cfg["email"], cfg["api_token"])


SEARCH_JIRA_TOOL = {
    "type": "function",
    "function": {
        "name": "search_jira",
        "description": "Search Jira issues using JQL or keyword text (read-only).",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": 'JQL or keyword (e.g. "project = API AND status = Open")',
                },
                "max_results": {
                    "type": "integer",
                    "description": "Max issues to return (default 10)",
                },
            },
            "required": ["query"],
        },
    },
}

GET_JIRA_ISSUE_TOOL = {
    "type": "function",
    "function": {
        "name": "get_jira_issue",
        "description": "Get full details of a Jira issue by its key, including last 5 comments (read-only).",
        "parameters": {
            "type": "object",
            "properties": {
                "issue_key": {
                    "type": "string",
                    "description": "Jira issue key e.g. PROJ-123",
                },
            },
            "required": ["issue_key"],
        },
    },
}


def search_jira(query: str, max_results: int = 10):
    base_url, auth = _jira_config()
    resp = requests.get(
        f"{base_url}/rest/api/3/issue/search",
        auth=auth,
        params={
            "jql": query,
            "maxResults": int(max_results or 10),
            "fields": "summary,status,assignee,priority,created,updated",
        },
        timeout=10,
    )
    resp.raise_for_status()
    data = resp.json()
    return {
        "total": data.get("total", 0),
        "issues": [
            {
                "key": i["key"],
                "summary": i["fields"].get("summary"),
                "status": (i["fields"].get("status") or {}).get("name"),
                "assignee": (i["fields"].get("assignee") or {}).get("displayName"),
                "priority": (i["fields"].get("priority") or {}).get("name"),
                "created": i["fields"].get("created"),
                "updated": i["fields"].get("updated"),
            }
            for i in data.get("issues", [])
        ],
    }


def get_jira_issue(issue_key: str):
    base_url, auth = _jira_config()
    resp = requests.get(
        f"{base_url}/rest/api/3/issue/{issue_key}",
        auth=auth,
        params={"fields": "summary,status,assignee,priority,description,comment,created,updated"},
        timeout=10,
    )
    resp.raise_for_status()
    data = resp.json()
    fields = data["fields"]
    comments = (fields.get("comment") or {}).get("comments", [])[-5:]
    return {
        "key": data["key"],
        "summary": fields.get("summary"),
        "status": (fields.get("status") or {}).get("name"),
        "assignee": (fields.get("assignee") or {}).get("displayName"),
        "priority": (fields.get("priority") or {}).get("name"),
        "description": fields.get("description"),
        "created": fields.get("created"),
        "updated": fields.get("updated"),
        "recentComments": [
            {
                "author": (c.get("author") or {}).get("displayName"),
                "body": c.get("body"),
                "created": c.get("created"),
            }
            for c in comments
        ],
    }
