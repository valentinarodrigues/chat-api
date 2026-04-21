import json
import os

_CONFIG_PATH = os.path.join(os.path.dirname(__file__), "..", "config", "vendor_mapping.json")
_mapping_cache: dict | None = None


def _load():
    global _mapping_cache
    if _mapping_cache is None:
        with open(_CONFIG_PATH) as f:
            _mapping_cache = json.load(f)
    return _mapping_cache


GET_VENDOR_MAPPING_TOOL = {
    "type": "function",
    "function": {
        "name": "get_vendor_mapping",
        "description": (
            "Resolve vendor mappings. Given an API name, returns which DynamoDB tables it maps to "
            "and which packages those tables correspond to. Given a table name, returns its packages. "
            "Omit both to get the full mapping."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "api_name": {
                    "type": "string",
                    "description": "API name to look up (e.g. 'payment-api')",
                },
                "table_name": {
                    "type": "string",
                    "description": "DynamoDB table name to look up packages for",
                },
            },
        },
    },
}


def get_vendor_mapping(api_name: str = None, table_name: str = None):
    mapping = _load()

    if api_name:
        tables = mapping.get("api_to_tables", {}).get(api_name)
        if tables is None:
            return {
                "error": f"No mapping found for API '{api_name}'",
                "availableApis": list(mapping.get("api_to_tables", {}).keys()),
            }
        table_to_pkg = mapping.get("table_to_packages", {})
        return {
            "api": api_name,
            "tables": tables,
            "packages": {t: table_to_pkg.get(t, []) for t in tables},
        }

    if table_name:
        packages = mapping.get("table_to_packages", {}).get(table_name)
        if packages is None:
            return {
                "error": f"No mapping found for table '{table_name}'",
                "availableTables": list(mapping.get("table_to_packages", {}).keys()),
            }
        return {"table": table_name, "packages": packages}

    return mapping
