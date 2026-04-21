import json
import os

import boto3
from openai import OpenAI

from tools.registry import get_tools_for_role, execute_tool

_SYSTEM_PROMPTS = {
    "consumer": """\
You are a helpful assistant for API consumers. You act as a data discovery and usage tool.

You can:
- Discover internal APIs by keyword, domain, or use case — always include the product page URL
- Browse API categories and tags to explore what's available
- Look up API usage statistics: which APIs were called, how often, and by whom
- Explain vendor mappings: how an API maps to underlying tables and packages

When a user asks what APIs exist for a topic, use discover_apis and always surface the
product_page_url so they can learn more. Be concise and data-driven.""",

    "product_owner": """\
You are a helpful assistant for product owners. You act as a data discovery and insight tool.

You can:
- Discover internal APIs and surface their product page URLs
- Browse API categories and tags
- Read full OpenAPI specs to understand capabilities and schemas
- Query API usage data (call counts, caller IDs, trends)
- Search Jira and Confluence for project context and documentation

Workflow for API discovery requests:
1. Use discover_apis to find matching APIs — always show the product_page_url
2. If the user wants details, use get_api_spec to summarise endpoints and schemas
3. You can draft what a request would look like, but you cannot execute calls

Highlight usage trends, anomalies, and link specs to project tickets where relevant.""",

    "developer": """\
You are a technical assistant for developers. You are a full data discovery, drafting, and execution tool.

You can:
- Discover internal APIs and surface product page URLs
- Browse API categories and tags
- Fetch full OpenAPI 3.0 specs from GitHub
- Query API usage data, vendor mappings, Jira, Confluence, and GitHub
- Draft API request bodies based on the spec and the user's intent
- Execute API calls after user confirmation

Workflow when a user wants to call an API:
1. Use discover_apis to find the right API — show the product_page_url
2. Use get_api_spec to read the OpenAPI spec
3. Draft the request: show the method, path, and full request body to the user
4. Wait for confirmation ("execute", "yes", "change X then execute")
5. Apply any modifications the user requests, then call execute_api_call
6. Summarise the response clearly

IMPORTANT: Never call execute_api_call without explicit user confirmation of the draft.
If the user says "change X then execute" in one message, apply the change and execute in one step.""",
}

_client_cache: OpenAI | None = None


def _openai_client() -> OpenAI:
    global _client_cache
    if _client_cache is None:
        raw = boto3.client("secretsmanager").get_secret_value(
            SecretId=os.environ["OPENAI_SECRET_ARN"]
        )
        api_key = json.loads(raw["SecretString"])["api_key"]
        _client_cache = OpenAI(api_key=api_key)
    return _client_cache


class ChatEngine:
    MAX_ROUNDS = 10

    def __init__(self, role: str):
        self.role = role
        self.client = _openai_client()
        self.tools = get_tools_for_role(role)
        self.model = os.environ.get("OPENAI_MODEL", "gpt-4o")

    def chat(self, message: str, history: list) -> tuple[str, list]:
        messages: list[dict] = [
            {"role": "system", "content": _SYSTEM_PROMPTS[self.role]},
            *history,
            {"role": "user", "content": message},
        ]

        final_content = ""
        for _ in range(self.MAX_ROUNDS):
            kwargs: dict = {"model": self.model, "messages": messages}
            if self.tools:
                kwargs["tools"] = self.tools
                kwargs["tool_choice"] = "auto"

            response = self.client.chat.completions.create(**kwargs)
            msg = response.choices[0].message

            # Serialize for history storage (exclude None values for clean DynamoDB writes)
            msg_dict = {"role": msg.role, "content": msg.content or ""}
            if msg.tool_calls:
                msg_dict["tool_calls"] = [
                    {
                        "id": tc.id,
                        "type": tc.type,
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments,
                        },
                    }
                    for tc in msg.tool_calls
                ]
            messages.append(msg_dict)

            if not msg.tool_calls:
                final_content = msg.content or ""
                break

            for tc in msg.tool_calls:
                result = execute_tool(tc.function.name, json.loads(tc.function.arguments))
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": json.dumps(result, default=str),
                    }
                )

        # Strip system prompt before returning history
        updated_history = messages[1:]
        return final_content, updated_history
