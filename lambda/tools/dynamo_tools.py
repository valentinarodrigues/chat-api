import os
import boto3
from boto3.dynamodb.conditions import Key, Attr

dynamodb = boto3.resource("dynamodb")

_MOCK_MODE = os.environ.get("MOCK_MODE", "false").lower() == "true"

QUERY_API_USAGE_TOOL = {
    "type": "function",
    "function": {
        "name": "query_api_usage",
        "description": (
            "Query API usage statistics. Returns records of which APIs were called, "
            "how many times, and by whom. Filter by API name, caller ID, or date range."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "api_name": {
                    "type": "string",
                    "description": "API name to filter by (e.g. 'payment-api')",
                },
                "caller_id": {
                    "type": "string",
                    "description": "Caller/consumer ID to filter by",
                },
                "start_date": {
                    "type": "string",
                    "description": "Start date filter, format YYYY-MM-DD",
                },
                "end_date": {
                    "type": "string",
                    "description": "End date filter, format YYYY-MM-DD",
                },
                "limit": {
                    "type": "integer",
                    "description": "Max records to return (default 20)",
                },
            },
        },
    },
}

GET_TOP_CALLERS_TOOL = {
    "type": "function",
    "function": {
        "name": "get_top_callers",
        "description": (
            "Get the top callers ranked by total call count, optionally scoped to one API."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "api_name": {
                    "type": "string",
                    "description": "Scope to this API name (optional — omit for all APIs)",
                },
                "limit": {
                    "type": "integer",
                    "description": "Number of top callers to return (default 10)",
                },
            },
        },
    },
}


def _table():
    return dynamodb.Table(os.environ["API_USAGE_TABLE"])


# ── Mock helpers ────────────────────────────────────────────────────────────

def _mock_query(api_name=None, caller_id=None, start_date=None, end_date=None, limit=20):
    from mocks.api_usage import MOCK_API_USAGE
    items = MOCK_API_USAGE
    if api_name:
        items = [i for i in items if i["apiName"] == api_name]
    if caller_id:
        items = [i for i in items if i["callerId"] == caller_id]
    if start_date:
        items = [i for i in items if i["date"] >= start_date]
    if end_date:
        items = [i for i in items if i["date"] <= end_date]
    items = sorted(items, key=lambda x: x["date"], reverse=True)[:int(limit or 20)]
    return {"items": items, "count": len(items), "source": "mock"}


def _mock_top_callers(api_name=None, limit=10):
    from mocks.api_usage import MOCK_API_USAGE
    items = MOCK_API_USAGE
    if api_name:
        items = [i for i in items if i["apiName"] == api_name]
    aggregated: dict = {}
    for item in items:
        caller = item["callerId"]
        api = item["apiName"]
        count = int(item["callCount"])
        if caller not in aggregated:
            aggregated[caller] = {"callerId": caller, "totalCalls": 0, "apis": {}}
        aggregated[caller]["totalCalls"] += count
        aggregated[caller]["apis"][api] = aggregated[caller]["apis"].get(api, 0) + count
    ranked = sorted(aggregated.values(), key=lambda x: x["totalCalls"], reverse=True)
    return {"topCallers": ranked[:int(limit or 10)], "source": "mock"}


# ── Public functions ─────────────────────────────────────────────────────────

def query_api_usage(api_name=None, caller_id=None, start_date=None, end_date=None, limit=20):
    if _MOCK_MODE:
        return _mock_query(api_name, caller_id, start_date, end_date, limit)

    limit = int(limit or 20)
    tbl = _table()

    if api_name and not caller_id:
        kwargs = {
            "KeyConditionExpression": Key("apiName").eq(api_name),
            "Limit": limit,
            "ScanIndexForward": False,
        }
        if start_date and end_date:
            kwargs["KeyConditionExpression"] &= Key("date").between(start_date, end_date)
        resp = tbl.query(**kwargs)

    elif caller_id:
        # Requires a GSI named 'callerIdIndex' with partition key 'callerId'
        kwargs = {
            "IndexName": "callerIdIndex",
            "KeyConditionExpression": Key("callerId").eq(caller_id),
            "Limit": limit,
            "ScanIndexForward": False,
        }
        if api_name:
            kwargs["FilterExpression"] = Attr("apiName").eq(api_name)
        if start_date and end_date:
            kwargs["FilterExpression"] = (kwargs.get("FilterExpression", Attr("date").gte(start_date))
                                          & Attr("date").lte(end_date))
        resp = tbl.query(**kwargs)

    else:
        kwargs = {"Limit": limit}
        filters = []
        if start_date:
            filters.append(Attr("date").gte(start_date))
        if end_date:
            filters.append(Attr("date").lte(end_date))
        if filters:
            expr = filters[0]
            for f in filters[1:]:
                expr &= f
            kwargs["FilterExpression"] = expr
        resp = tbl.scan(**kwargs)

    return {"items": resp.get("Items", []), "count": resp.get("Count", 0)}


def get_top_callers(api_name=None, limit=10):
    if _MOCK_MODE:
        return _mock_top_callers(api_name, limit)

    limit = int(limit or 10)
    tbl = _table()

    kwargs = {}
    if api_name:
        kwargs["FilterExpression"] = Attr("apiName").eq(api_name)

    resp = tbl.scan(**kwargs)
    items = resp.get("Items", [])

    aggregated: dict = {}
    for item in items:
        caller = item.get("callerId", "unknown")
        api = item.get("apiName", "unknown")
        count = int(item.get("callCount", 0))

        if caller not in aggregated:
            aggregated[caller] = {"callerId": caller, "totalCalls": 0, "apis": {}}
        aggregated[caller]["totalCalls"] += count
        aggregated[caller]["apis"][api] = aggregated[caller]["apis"].get(api, 0) + count

    ranked = sorted(aggregated.values(), key=lambda x: x["totalCalls"], reverse=True)
    return {"topCallers": ranked[:limit]}
