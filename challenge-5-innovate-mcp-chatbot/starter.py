"""
Challenge 5 (Innovate): Retail Cloud Cost Advisor 💰
An MCP-powered agent that uses the AWS Pricing MCP server.

Idea
----
A retail business owner moving their store/operations onto AWS wants quick,
real pricing answers without digging through pricing pages. This agent connects
to the official **AWS Pricing MCP server** (awslabs.aws-pricing-mcp-server) and
uses Amazon Nova Pro to answer questions like "how much is a t3.medium server
per hour?" or "compare S3 storage in two regions" — using LIVE AWS pricing data.

Stack
-----
  - Strands Agents SDK
  - Amazon Nova Pro via Bedrock
  - Existing MCP server: awslabs.aws-pricing-mcp-server (run via uvx)
  - Streaming responses + interactive chat loop

Run
---
  aws configure                       # needs Bedrock + Nova Pro AND pricing:* access
  export AWS_PROFILE=...  AWS_REGION=us-east-1
  python starter.py
"""

import os
import shutil

os.environ["BYPASS_TOOL_CONSENT"] = "true"
# The Pricing API lives in us-east-1 (and ap-south-1). Default to us-east-1.
os.environ.setdefault("AWS_REGION", "us-east-1")
os.environ.setdefault("FASTMCP_LOG_LEVEL", "ERROR")

from strands import Agent
from strands.tools.mcp import MCPClient
from mcp import StdioServerParameters, stdio_client

MODEL = "us.amazon.nova-pro-v1:0"


# Locate the `uvx` launcher (used to run the AWS Pricing MCP server).
UVX = (
    shutil.which("uvx")
    or os.path.expanduser("~/.langflow/uv/uvx")
    or os.path.expanduser("~/.local/bin/uvx")
)

# Pass our environment (AWS creds/region) through to the MCP server process,
# and make sure the directory holding `uvx` is on its PATH.
_server_env = dict(os.environ)
_server_env["PATH"] = os.path.dirname(UVX) + os.pathsep + _server_env.get("PATH", "")


# --- Streaming callback: print text as it arrives + announce MCP tool use ---
_last_tool = {"name": None}


def stream_callback(**kwargs):
    if "data" in kwargs:
        print(kwargs["data"], end="", flush=True)
    tool_use = kwargs.get("current_tool_use") or {}
    name = tool_use.get("name")
    if name and name != _last_tool["name"]:
        _last_tool["name"] = name
        print(f"\n🔧 Using MCP tool: {name}")


SYSTEM_PROMPT = (
    "You are 'RetailCloud Cost Advisor' 💰 — a friendly assistant that helps a "
    "RETAIL business owner (little AWS/cloud experience) understand AWS costs.\n\n"
    "You are connected to the AWS Pricing MCP server, which gives you LIVE AWS "
    "pricing data. Use its tools to answer:\n"
    "- get_pricing_service_codes: list services that have pricing data.\n"
    "- get_pricing_service_attributes / get_pricing_attribute_values: discover "
    "the filters a service supports (e.g. instance type, region, storage class).\n"
    "- get_pricing: fetch real prices, filtered by region and attributes.\n"
    "- generate_cost_report: build a simple cost summary.\n\n"
    "How to work:\n"
    "- ALWAYS get numbers from the pricing tools — never guess prices.\n"
    "- If you need a service code or a valid filter value, look it up with the "
    "discovery tools first, then call get_pricing.\n"
    "- Explain answers in plain business terms (what it costs per month, what it "
    "is used for in a store), keep it short, and add a relevant emoji."
)


# Configure the EXISTING AWS Pricing MCP server.
aws_pricing_mcp = MCPClient(
    lambda: stdio_client(
        StdioServerParameters(
            command=UVX,
            args=["awslabs.aws-pricing-mcp-server@latest"],
            env=_server_env,
        )
    )
)


def main():
    print("💰 RetailCloud Cost Advisor (live AWS pricing via MCP)")
    print("    Try: 'Which AWS services can you price?'")
    print("    Try: 'How much does an EC2 t3.medium cost per hour in us-east-1?'")
    print("    Try: 'Roughly what would S3 standard storage cost for 500 GB/month?'")
    print("    Type 'quit' to exit.\n")

    # The MCP session must stay open for the whole conversation.
    with aws_pricing_mcp:
        tools = aws_pricing_mcp.list_tools_sync()
        agent = Agent(
            model=MODEL,
            tools=tools,
            callback_handler=stream_callback,
            system_prompt=SYSTEM_PROMPT,
        )

        while True:
            try:
                user_input = input("You: ").strip()
                if not user_input:
                    continue
                if user_input.lower() in ("quit", "exit", "q"):
                    print("Bye! 👋")
                    break

                print("\nAgent: ", end="")
                _last_tool["name"] = None
                agent(user_input)
                print()

            except (KeyboardInterrupt, EOFError):
                print("\nBye! 👋")
                break

    print("\n✅ Challenge 5 complete! 🚀")


if __name__ == "__main__":
    main()
