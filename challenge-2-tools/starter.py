"""
Challenge 2: Adding Tools to Your Agent
Give your agent a calculator, weather tool, and age calculator.
Model: Amazon Nova Pro via Bedrock

Instructions:
  1. Fill in the TODO sections below
  2. Run: python starter.py
  3. Needs AWS credentials configured (aws configure)
"""

import os
os.environ["BYPASS_TOOL_CONSENT"] = "true"

from datetime import date, datetime
import urllib.request
import json

from strands import Agent, tool
from strands_tools import calculator

MODEL = "us.amazon.nova-pro-v1:0"


# ============================================================
# TODO 1: Create a custom weather tool
# ============================================================
# The @tool decorator turns this plain function into a tool the agent can call.
# The agent reads the docstring to understand WHAT the tool does and WHEN to use it.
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
        return (
            f"Weather in {city}: {description}, {temp_c}°C "
            f"(feels like {feels_c}°C)."
        )
    except Exception as exc:
        # Fall back to friendly dummy data if the API is unreachable.
        return f"Couldn't reach the live weather service for {city} ({exc}). "


# ============================================================
# TODO 2: Create a custom age calculator tool
# ============================================================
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
    # Subtract one year if this year's birthday hasn't happened yet.
    age = today.year - born.year - ((today.month, today.day) < (born.month, born.day))
    return f"Age: {age} years old"


# ============================================================
# TODO 3: Create an agent with all tools
# ============================================================
# Passing the model id as a string tells Strands to use Amazon Bedrock.
agent = Agent(
    model=MODEL,
    tools=[calculator, weather, age_calculator],
    system_prompt=(
        "You are a helpful assistant. Use the available tools to answer "
        "questions about math, weather, and ages. Be concise."
    ),
)


# ============================================================
# TODO 4: Test the agent with different questions
# ============================================================

# Test math (uses the built-in calculator tool)
print("🧮 Math test:")
agent("What is 128 * 64?")

# Test weather (uses our custom weather tool)
print("\n🌤️ Weather test:")
agent("What's the weather in Mumbai?")

# Test age (uses our custom age_calculator tool)
print("\n🎂 Age test:")
agent("How old is someone born on 1995-11-30?")


print("\n✅ Challenge 2 complete!")
