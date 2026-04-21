from datetime import date, timedelta

def _date(days_ago: int) -> str:
    return (date.today() - timedelta(days=days_ago)).isoformat()

MOCK_API_USAGE = [
    {"apiName": "payment-api",   "callerId": "consumer-001", "callCount": 4320, "date": _date(0)},
    {"apiName": "payment-api",   "callerId": "consumer-002", "callCount": 2100, "date": _date(0)},
    {"apiName": "payment-api",   "callerId": "consumer-003", "callCount":  980, "date": _date(0)},
    {"apiName": "payment-api",   "callerId": "consumer-001", "callCount": 3870, "date": _date(1)},
    {"apiName": "payment-api",   "callerId": "consumer-002", "callCount": 1950, "date": _date(1)},

    {"apiName": "user-api",      "callerId": "consumer-001", "callCount": 6100, "date": _date(0)},
    {"apiName": "user-api",      "callerId": "consumer-004", "callCount": 3300, "date": _date(0)},
    {"apiName": "user-api",      "callerId": "consumer-002", "callCount": 1200, "date": _date(0)},
    {"apiName": "user-api",      "callerId": "consumer-001", "callCount": 5900, "date": _date(1)},

    {"apiName": "inventory-api", "callerId": "consumer-003", "callCount": 2800, "date": _date(0)},
    {"apiName": "inventory-api", "callerId": "consumer-005", "callCount": 1750, "date": _date(0)},
    {"apiName": "inventory-api", "callerId": "consumer-003", "callCount": 2650, "date": _date(1)},

    {"apiName": "order-api",     "callerId": "consumer-002", "callCount": 5500, "date": _date(0)},
    {"apiName": "order-api",     "callerId": "consumer-001", "callCount": 4100, "date": _date(0)},
    {"apiName": "order-api",     "callerId": "consumer-004", "callCount": 2200, "date": _date(0)},
    {"apiName": "order-api",     "callerId": "consumer-002", "callCount": 5200, "date": _date(1)},

    {"apiName": "catalog-api",   "callerId": "consumer-005", "callCount": 3600, "date": _date(0)},
    {"apiName": "catalog-api",   "callerId": "consumer-003", "callCount": 1400, "date": _date(0)},
    {"apiName": "catalog-api",   "callerId": "consumer-005", "callCount": 3300, "date": _date(2)},
]
