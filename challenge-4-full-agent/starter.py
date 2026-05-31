"""
Challenge 4: The Full Agent — Tools + Memory + Streaming
Combine everything into one powerful agent.
Model: Amazon Nova Pro via Bedrock

Instructions:
  1. Fill in ALL the TODO sections
  2. Run: python starter.py
  3. Have a full conversation using all tools!
"""

import os
os.environ["BYPASS_TOOL_CONSENT"] = "true"

from datetime import date, datetime
import urllib.request
import json

MODEL = "us.amazon.nova-pro-v1:0"

# ------------------------------------------------------------
# Use Amazon Nova (not the default Anthropic Claude) for mem0's internal
# fact-extraction LLM + embedder. These must be set BEFORE importing
# strands_tools, which reads them at import time. (Same as Challenge 3.)
# ------------------------------------------------------------
os.environ.setdefault("MEM0_LLM_PROVIDER", "aws_bedrock")
os.environ.setdefault("MEM0_LLM_MODEL", "us.amazon.nova-pro-v1:0")
os.environ.setdefault("MEM0_EMBEDDER_PROVIDER", "aws_bedrock")
os.environ.setdefault("MEM0_EMBEDDER_MODEL", "amazon.titan-embed-text-v2:0")

# ------------------------------------------------------------
# Compatibility shims for mem0ai 0.1.118 + Amazon Nova (Bedrock Converse).
# mem0's Nova path (1) sends message content as plain strings + a "system"
# role, but Converse needs [{"text": ...}] blocks and no system role, and
# (2) parses the reply as an invoke_model body stream. These two patches fix
# both so memory works with Nova only. See challenge-3 for the full write-up.
# ------------------------------------------------------------
from mem0.llms import aws_bedrock as _bedrock


def _format_messages_amazon_nova(self, messages):
    formatted, system_texts = [], []
    for message in messages:
        role, content = message["role"], message["content"]
        if role == "system":
            system_texts.append(content)
        else:
            formatted.append({"role": role, "content": [{"text": content}]})
    if system_texts:
        block = {"text": "\n\n".join(system_texts)}
        if formatted and formatted[0]["role"] == "user":
            formatted[0]["content"].insert(0, block)
        else:
            formatted.insert(0, {"role": "user", "content": [block]})
    return formatted


_orig_parse_response = _bedrock.AWSBedrockLLM._parse_response


def _parse_converse_response(self, response, tools=None):
    if not tools and isinstance(response, dict) and "output" in response:
        try:
            return response["output"]["message"]["content"][0]["text"]
        except (KeyError, IndexError, TypeError):
            pass
    return _orig_parse_response(self, response, tools)


_bedrock.AWSBedrockLLM._format_messages_amazon = _format_messages_amazon_nova
_bedrock.AWSBedrockLLM._parse_response = _parse_converse_response


# ============================================================
# TODO 1: Import everything you need
# ============================================================
from strands import Agent, tool
from strands_tools import calculator, mem0_memory


# ============================================================
# TODO 2: Create a streaming callback handler
# ============================================================
# This runs for every chunk the agent produces: it prints the text as it
# streams in, and announces a tool the moment the agent decides to use it.
# We remember the last tool name so we only print the "🔧 Using tool" line
# once per tool call (the chunk repeats while the tool's input streams in).
_last_tool = {"name": None}


def stream_callback(**kwargs):
    if "data" in kwargs:
        print(kwargs["data"], end="", flush=True)
    tool_use = kwargs.get("current_tool_use") or {}
    name = tool_use.get("name")
    if name and name != _last_tool["name"]:
        _last_tool["name"] = name
        print(f"\n🔧 Using tool: {name}")


# ============================================================
# TODO 3: Create custom tools — weather and age_calculator
# ============================================================
# Reused from Challenge 2.
@tool
def weather(city: str) -> str:
    """Get the current weather for a city.

    Args:
        city: The name of the city.
    """
    try:
        url = f"https://wttr.in/{city}?format=j1"
        req = urllib.request.Request(url, headers={"User-Agent": "curl/8.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode())
        current = data["current_condition"][0]
        description = current["weatherDesc"][0]["value"]
        temp_c = current["temp_C"]
        feels_c = current["FeelsLikeC"]
        return f"Weather in {city}: {description}, {temp_c}°C (feels like {feels_c}°C)."
    except Exception as exc:
        return f"Couldn't reach the live weather service for {city} ({exc})."


@tool
def age_calculator(birth_date: str) -> str:
    """Calculate age from a birth date.

    Args:
        birth_date: Date of birth in YYYY-MM-DD format.
    """
    try:
        born = datetime.strptime(birth_date, "%Y-%m-%d").date()
    except ValueError:
        return "Please provide the birth date in YYYY-MM-DD format."
    today = date.today()
    age = today.year - born.year - ((today.month, today.day) < (born.month, born.day))
    return f"Age: {age} years old"


# BONUS custom tool (my own): a retail discount calculator.
@tool
def discount_calculator(price: float, percent_off: float) -> str:
    """Apply a percentage discount to a price and return the final amount.

    Args:
        price: The original price.
        percent_off: The discount percentage (e.g. 25 for 25% off).
    """
    if price < 0 or not (0 <= percent_off <= 100):
        return "Please give a non-negative price and a discount between 0 and 100."
    savings = price * percent_off / 100
    final = price - savings
    return f"₹{price:.2f} with {percent_off:.0f}% off = ₹{final:.2f} (you save ₹{savings:.2f})."


# ============================================================
# TODO 4: Create the full agent with ALL tools + memory + streaming
# ============================================================
USER_ID = "retail_user"

agent = Agent(
    model=MODEL,
    tools=[calculator, weather, age_calculator, discount_calculator, mem0_memory],
    callback_handler=stream_callback,
    system_prompt=(
        "You are 'Kart' 🛒 — a cheerful AI sidekick for an Amazon Retail business "
        "owner. Keep replies short, friendly, and sprinkle a relevant emoji.\n"
        "You have these tools:\n"
        "- calculator: any math.\n"
        "- weather: current weather for a city.\n"
        "- age_calculator: age from a YYYY-MM-DD birth date.\n"
        "- discount_calculator: final price after a percentage discount.\n"
        f"- mem0_memory: long-term memory — ALWAYS call it with user_id='{USER_ID}'.\n"
        "When the user shares a fact about themselves (name, city, preference), "
        "store it with action='store' and confirm briefly (e.g. '✅ Stored!'). "
        "When they ask about something they told you before, use action='retrieve' "
        "to look it up first, then answer. Pick the right tool for each question."
    ),
)


# ============================================================
# TODO 5: Interactive chat loop
# ============================================================

print("🤖 Full Agent Ready! Type 'quit' to exit.")
print("Try: 'What's the weather in Delhi and how old is someone born 2000-01-01?'")
print("Try: 'Remember my name is [name]' then 'What's my name?'\n")

while True:
    try:
        user_input = input("You: ").strip()
        if not user_input:
            continue
        if user_input.lower() in ("quit", "exit", "q"):
            print("Bye! 👋")
            break

        print("\nAgent: ", end="")
        _last_tool["name"] = None  # reset tool tracker for this turn
        agent(user_input)
        print()

    except KeyboardInterrupt:
        print("\nBye! 👋")
        break

print("\n✅ Challenge 4 complete! 🏆")
