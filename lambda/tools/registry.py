from tools.dynamo_tools import (
    QUERY_API_USAGE_TOOL, query_api_usage,
    GET_TOP_CALLERS_TOOL, get_top_callers,
)
from tools.jira_tools import (
    SEARCH_JIRA_TOOL, search_jira,
    GET_JIRA_ISSUE_TOOL, get_jira_issue,
)
from tools.confluence_tools import (
    SEARCH_CONFLUENCE_TOOL, search_confluence,
    GET_CONFLUENCE_PAGE_TOOL, get_confluence_page,
)
from tools.github_tools import (
    SEARCH_GITHUB_TOOL, search_github,
    GET_GITHUB_PR_TOOL, get_github_pr,
)
from tools.vendor_mapping import GET_VENDOR_MAPPING_TOOL, get_vendor_mapping
from tools.catalog_tools import (
    DISCOVER_APIS_TOOL, discover_apis,
    BROWSE_TAGS_TOOL, browse_api_tags,
    GET_API_SPEC_TOOL, get_api_spec,
)
from tools.execution_tools import EXECUTE_API_CALL_TOOL, execute_api_call

_HANDLERS = {
    "query_api_usage":    query_api_usage,
    "get_top_callers":    get_top_callers,
    "search_jira":        search_jira,
    "get_jira_issue":     get_jira_issue,
    "search_confluence":  search_confluence,
    "get_confluence_page": get_confluence_page,
    "search_github":      search_github,
    "get_github_pr":      get_github_pr,
    "get_vendor_mapping": get_vendor_mapping,
    "discover_apis":      discover_apis,
    "browse_api_tags":    browse_api_tags,
    "get_api_spec":       get_api_spec,
    "execute_api_call":   execute_api_call,
}

# Discovery tools — all roles
_DISCOVERY_TOOLS  = [DISCOVER_APIS_TOOL, BROWSE_TAGS_TOOL]
# Usage / data tools
_USAGE_TOOLS      = [QUERY_API_USAGE_TOOL, GET_TOP_CALLERS_TOOL, GET_VENDOR_MAPPING_TOOL]
# Atlassian (read-only)
_ATLASSIAN_TOOLS  = [SEARCH_JIRA_TOOL, GET_JIRA_ISSUE_TOOL, SEARCH_CONFLUENCE_TOOL, GET_CONFLUENCE_PAGE_TOOL]
# GitHub (read-only)
_GITHUB_TOOLS     = [SEARCH_GITHUB_TOOL, GET_GITHUB_PR_TOOL]
# Spec + execution — product_owner can read spec; developer can also execute
_SPEC_TOOL        = [GET_API_SPEC_TOOL]
_EXECUTION_TOOL   = [EXECUTE_API_CALL_TOOL]

ROLE_TOOLS: dict[str, list] = {
    # discover & explore APIs, view product pages, query usage data
    "consumer": _DISCOVERY_TOOLS + _USAGE_TOOLS,

    # all of the above + Atlassian + read the OpenAPI spec + draft (but not execute)
    "product_owner": _DISCOVERY_TOOLS + _USAGE_TOOLS + _ATLASSIAN_TOOLS + _SPEC_TOOL,

    # full access: discovery, usage, Atlassian, GitHub, spec, and execution
    "developer": _DISCOVERY_TOOLS + _USAGE_TOOLS + _ATLASSIAN_TOOLS + _GITHUB_TOOLS + _SPEC_TOOL + _EXECUTION_TOOL,
}


def get_tools_for_role(role: str) -> list:
    return ROLE_TOOLS.get(role, [])


def execute_tool(name: str, args: dict) -> dict:
    handler = _HANDLERS.get(name)
    if not handler:
        return {"error": f"Unknown tool: {name}"}
    try:
        return handler(**args)
    except Exception as exc:
        return {"error": str(exc), "tool": name}
