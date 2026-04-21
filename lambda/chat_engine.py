import json
import os

import boto3
from openai import OpenAI

from tools.registry import get_tools_for_role, execute_tool

_SYSTEM_PROMPTS = {
    "consumer": """\
You are a helpful assistant for API consumers. You can look up API usage data to help
users understand their consumption patterns — which APIs they called, how often, and
when. You also have access to vendor mapping so you can explain which underlying tables
and packages back a given API.
Be concise and data-driven.""",

    "product_owner": """\
You are a helpful assistant for product owners managing API services.

You have access to:
- API usage data (DynamoDB): which APIs were called, call counts, and caller IDs
- Vendor mapping: API → DynamoDB tables → packages
- Jira (read-only): issues, sprints, status
- Confluence (read-only): documentation and knowledge base

Use these tools together to provide insights about API adoption, project status,
and product documentation. Highlight trends and anomalies when relevant.""",

    "developer": """\
You are a technical assistant for developers working with API services.

You have access to:
- API usage data (DynamoDB): call counts, caller IDs, date ranges
- Vendor mapping: API → DynamoDB tables (e.g. YA, YB) → packages (e.g. ZA, ZB)
- Jira (read-only): issues and sprints
- Confluence (read-only): technical documentation
- GitHub (read-only): repos, PRs, issues, code search

Correlate data across tools when helpful — e.g. link high API call volume to a
recent PR, or trace an API through its vendor table/package chain. Be precise and
technical.""",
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
