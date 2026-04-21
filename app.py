#!/usr/bin/env python3
import aws_cdk as cdk
from stacks.chat_api_stack import ChatApiStack

app = cdk.App()

ChatApiStack(
    app,
    "ChatApiStack",
    env=cdk.Environment(
        account=app.node.try_get_context("account"),
        region=app.node.try_get_context("region") or "us-east-1",
    ),
)

app.synth()
