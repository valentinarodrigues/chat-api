#!/usr/bin/env python3
"""
Generate lambda/config/catalog.yaml by scanning GitHub repos owned by your org
that contain the word 'product' in their name and have an api-specification.yml.

Features:
  - Merges with existing catalog.yaml — preserves manually set product_page_url values
  - Extracts name, description, version, base_url, tags, and endpoint summaries from the spec
  - Preserves manually added entries not found in the current scan
  - Leaves product_page_url as a TODO placeholder for new entries

Usage:
  export GITHUB_TOKEN=<your-pat>
  export GITHUB_ORG=<your-org>          # or pass --org
  python3 scripts/generate_catalog.py
  python3 scripts/generate_catalog.py --org your-org
"""

import argparse
import base64
import os
import sys
from pathlib import Path

import requests
import yaml

GITHUB_API = "https://api.github.com"
SPEC_FILENAME = "api-specification.yml"
CATALOG_PATH = Path(__file__).parent.parent / "lambda" / "config" / "catalog.yaml"


def headers(token: str) -> dict:
    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }


def resolve_owner(token: str, org: str) -> str:
    if org:
        return org
    resp = requests.get(f"{GITHUB_API}/user", headers=headers(token), timeout=10)
    resp.raise_for_status()
    return resp.json()["login"]


def list_product_repos(token: str, owner: str) -> list[dict]:
    """Return all repos owned by owner that contain 'product' in the name."""
    hdrs = headers(token)
    repos, page = [], 1

    while True:
        # Try org endpoint first; fall back to user repos
        resp = requests.get(
            f"{GITHUB_API}/orgs/{owner}/repos",
            headers=hdrs,
            params={"per_page": 100, "page": page, "type": "all"},
            timeout=10,
        )
        if resp.status_code == 404:
            resp = requests.get(
                f"{GITHUB_API}/users/{owner}/repos",
                headers=hdrs,
                params={"per_page": 100, "page": page},
                timeout=10,
            )
        resp.raise_for_status()
        batch = resp.json()
        if not batch:
            break
        repos.extend(r for r in batch if "product" in r["name"].lower())
        if len(batch) < 100:
            break
        page += 1

    return repos


def fetch_spec(token: str, owner: str, repo_name: str) -> dict | None:
    resp = requests.get(
        f"{GITHUB_API}/repos/{owner}/{repo_name}/contents/{SPEC_FILENAME}",
        headers=headers(token),
        timeout=10,
    )
    if resp.status_code == 404:
        return None
    resp.raise_for_status()
    raw = base64.b64decode(resp.json()["content"]).decode("utf-8")
    return yaml.safe_load(raw)


def extract_tags(spec: dict) -> list[str]:
    tags: set[str] = set()
    for t in spec.get("tags", []):
        tags.add(t.get("name", "").lower())
    for t in spec.get("info", {}).get("x-tags", []):
        tags.add(t.lower())
    for path_item in spec.get("paths", {}).values():
        for op in path_item.values():
            if isinstance(op, dict):
                for t in op.get("tags", []):
                    tags.add(t.lower())
    return sorted(t for t in tags if t)


def extract_endpoints(spec: dict) -> list[dict]:
    methods = {"get", "post", "put", "patch", "delete"}
    eps = []
    for path, path_item in spec.get("paths", {}).items():
        for method, op in path_item.items():
            if method.lower() not in methods or not isinstance(op, dict):
                continue
            eps.append({
                "method": method.upper(),
                "path": path,
                "summary": op.get("summary", ""),
                "tags": op.get("tags", []),
            })
    return eps


def build_entry(owner: str, repo: dict, spec: dict, existing_url: str | None) -> dict:
    info = spec.get("info", {})
    servers = spec.get("servers", [])
    base_url = servers[0].get("url", "") if servers else ""
    repo_name = repo["name"]

    existing_url_clean = (
        existing_url
        if existing_url and not str(existing_url).startswith("TODO:")
        else None
    )

    return {
        "id": repo_name,
        "name": info.get("title", repo_name),
        "description": info.get("description", repo.get("description") or ""),
        "product_page_url": existing_url_clean or f"TODO: https://internal.co/products/{repo_name}",
        "github_path": f"{owner}/{repo_name}/{SPEC_FILENAME}",
        "base_url": base_url,
        "tags": extract_tags(spec),
        "version": info.get("version", "1.0.0"),
        "endpoints": extract_endpoints(spec),
    }


def load_existing() -> dict:
    if CATALOG_PATH.exists():
        with open(CATALOG_PATH) as f:
            return yaml.safe_load(f) or {}
    return {}


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate catalog.yaml from GitHub repos")
    parser.add_argument("--org", default=os.environ.get("GITHUB_ORG", ""))
    args = parser.parse_args()

    token = os.environ.get("GITHUB_TOKEN", "")
    if not token:
        print("Error: GITHUB_TOKEN env var is required", file=sys.stderr)
        sys.exit(1)

    owner = resolve_owner(token, args.org)
    print(f"Scanning repos for '{owner}' containing 'product'...")

    repos = list_product_repos(token, owner)
    print(f"Found {len(repos)} repos: {[r['name'] for r in repos]}\n")

    existing = load_existing()
    existing_by_id = {e["id"]: e for e in existing.get("apis", [])}

    scanned: list[dict] = []
    for repo in repos:
        name = repo["name"]
        print(f"  {owner}/{name} — fetching {SPEC_FILENAME}...", end=" ", flush=True)
        spec = fetch_spec(token, owner, name)
        if not spec:
            print("not found, skipping")
            continue
        print("ok")
        existing_url = (existing_by_id.get(name) or {}).get("product_page_url")
        scanned.append(build_entry(owner, repo, spec, existing_url))

    # Preserve manually added entries not found in this scan
    scanned_ids = {e["id"] for e in scanned}
    for entry in existing.get("apis", []):
        if entry["id"] not in scanned_ids:
            print(f"  Preserving manually added entry: {entry['id']}")
            scanned.append(entry)

    catalog = {"apis": sorted(scanned, key=lambda e: e["id"])}
    CATALOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(CATALOG_PATH, "w") as f:
        yaml.dump(catalog, f, default_flow_style=False, sort_keys=False, allow_unicode=True)

    todo_count = sum(1 for e in scanned if str(e.get("product_page_url", "")).startswith("TODO:"))
    print(f"\nWrote {CATALOG_PATH} — {len(scanned)} APIs indexed")
    if todo_count:
        print(f"  {todo_count} entries still need a product_page_url set manually")


if __name__ == "__main__":
    main()
