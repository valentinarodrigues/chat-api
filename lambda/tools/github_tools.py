import json
import os
import boto3
import requests

_token_cache: dict = {}

GITHUB_API = "https://api.github.com"


def _headers():
    arn = os.environ["GITHUB_SECRET_ARN"]
    if arn not in _token_cache:
        raw = boto3.client("secretsmanager").get_secret_value(SecretId=arn)
        _token_cache[arn] = json.loads(raw["SecretString"])["token"]
    return {
        "Authorization": f"Bearer {_token_cache[arn]}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }


SEARCH_GITHUB_TOOL = {
    "type": "function",
    "function": {
        "name": "search_github",
        "description": "Search GitHub repositories, code, issues, or commits (read-only).",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "GitHub search query string",
                },
                "search_type": {
                    "type": "string",
                    "enum": ["repositories", "code", "issues", "commits"],
                    "description": "What to search (default: repositories)",
                },
                "org": {
                    "type": "string",
                    "description": "GitHub org to scope the search (optional)",
                },
            },
            "required": ["query"],
        },
    },
}

GET_GITHUB_PR_TOOL = {
    "type": "function",
    "function": {
        "name": "get_github_pr",
        "description": "Get details of a specific GitHub pull request (read-only).",
        "parameters": {
            "type": "object",
            "properties": {
                "owner": {"type": "string", "description": "Repo owner or org"},
                "repo": {"type": "string", "description": "Repository name"},
                "pr_number": {"type": "integer", "description": "Pull request number"},
            },
            "required": ["owner", "repo", "pr_number"],
        },
    },
}


def search_github(query: str, search_type: str = "repositories", org: str = None):
    if org:
        query = f"org:{org} {query}"

    resp = requests.get(
        f"{GITHUB_API}/search/{search_type}",
        headers=_headers(),
        params={"q": query, "per_page": 10},
        timeout=10,
    )
    resp.raise_for_status()
    data = resp.json()

    if search_type == "repositories":
        items = [
            {
                "name": i["full_name"],
                "description": i.get("description"),
                "stars": i.get("stargazers_count"),
                "url": i["html_url"],
                "language": i.get("language"),
            }
            for i in data.get("items", [])
        ]
    elif search_type == "issues":
        items = [
            {
                "title": i["title"],
                "number": i["number"],
                "state": i["state"],
                "url": i["html_url"],
                "repo": i["repository_url"].split("/")[-1],
            }
            for i in data.get("items", [])
        ]
    elif search_type == "code":
        items = [
            {
                "path": i["path"],
                "repo": i["repository"]["full_name"],
                "url": i["html_url"],
            }
            for i in data.get("items", [])
        ]
    else:
        items = [
            {
                "sha": i["sha"][:7],
                "message": i["commit"]["message"].split("\n")[0],
                "repo": i["repository"]["full_name"],
                "url": i["html_url"],
            }
            for i in data.get("items", [])
        ]

    return {"total": data.get("total_count", 0), "items": items}


def get_github_pr(owner: str, repo: str, pr_number: int):
    resp = requests.get(
        f"{GITHUB_API}/repos/{owner}/{repo}/pulls/{pr_number}",
        headers=_headers(),
        timeout=10,
    )
    resp.raise_for_status()
    data = resp.json()
    return {
        "number": data["number"],
        "title": data["title"],
        "state": data["state"],
        "author": data["user"]["login"],
        "created_at": data["created_at"],
        "merged_at": data.get("merged_at"),
        "body": (data.get("body") or "")[:1000],
        "url": data["html_url"],
        "additions": data.get("additions"),
        "deletions": data.get("deletions"),
        "changed_files": data.get("changed_files"),
        "head_branch": data.get("head", {}).get("ref"),
        "base_branch": data.get("base", {}).get("ref"),
    }
