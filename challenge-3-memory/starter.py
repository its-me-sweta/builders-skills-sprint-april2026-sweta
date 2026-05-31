"""
Challenge 3: Agent with Persistent Memory
Give your agent memory that survives restarts using FAISS.
Model: Amazon Nova Pro via Bedrock

Instructions:
  1. Fill in the TODO sections below
  2. Run: python starter.py
  3. Store some facts, then quit and restart to verify persistence
"""

import os
os.environ["BYPASS_TOOL_CONSENT"] = "true"

MODEL = "us.amazon.nova-pro-v1:0"

# ------------------------------------------------------------
# Use Amazon Nova (not the default Anthropic Claude) for mem0's internal
# fact-extraction LLM. mem0_memory reads these env vars at import time:
#   MEM0_LLM_MODEL    -> the model used to extract/summarise memories
#   MEM0_EMBEDDER_MODEL -> the model used to embed memories for FAISS
# We set them BEFORE importing strands_tools so Nova is used everywhere.
# ------------------------------------------------------------
os.environ.setdefault("MEM0_LLM_PROVIDER", "aws_bedrock")
os.environ.setdefault("MEM0_LLM_MODEL", "us.amazon.nova-pro-v1:0")
os.environ.setdefault("MEM0_EMBEDDER_PROVIDER", "aws_bedrock")
os.environ.setdefault("MEM0_EMBEDDER_MODEL", "amazon.titan-embed-text-v2:0")


# ------------------------------------------------------------
# Compatibility shims for mem0ai 0.1.118 + Amazon Nova (Bedrock Converse).
# mem0's Amazon/Nova code path has two bugs that break it with Nova:
#   1) it sends message content as a plain string and uses a "system" role,
#      but Bedrock's Converse API needs content as [{"text": ...}] blocks and
#      has no "system" role inside messages.
#   2) it parses the Converse reply as if it were an invoke_model body stream.
# These two patches fix both so mem0 works with Nova only (no Anthropic access
# required). Remove them once mem0 ships native Nova/Converse support.
# ------------------------------------------------------------
from mem0.llms import aws_bedrock as _bedrock


def _format_messages_amazon_nova(self, messages):
    """Wrap content in Converse blocks and fold system text into the user turn."""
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
    """Read text from a Converse response; fall back to mem0's original parser."""
    if not tools and isinstance(response, dict) and "output" in response:
        try:
            return response["output"]["message"]["content"][0]["text"]
        except (KeyError, IndexError, TypeError):
            pass
    return _orig_parse_response(self, response, tools)


_bedrock.AWSBedrockLLM._format_messages_amazon = _format_messages_amazon_nova
_bedrock.AWSBedrockLLM._parse_response = _parse_converse_response

from strands import Agent


# ============================================================
# TODO 1: Import mem0_memory from strands_tools
# ============================================================
from strands_tools import mem0_memory


# ============================================================
# TODO 2: Create an agent with mem0_memory tool
# ============================================================
# mem0_memory stores facts as vectors in a local FAISS index on disk, so they
# survive after the program quits. We give the agent a steady USER_ID so every
# store/recall uses the same memory bucket, and tell it (in the system prompt)
# to store new preferences and look them up before answering.
USER_ID = "retail_user"

agent = Agent(
    model=MODEL,
    tools=[mem0_memory],
    system_prompt=(
        "You are a friendly assistant with long-term memory.\n"
        f"Always use the mem0_memory tool with user_id='{USER_ID}'.\n"
        "- When the user shares a fact or preference about themselves "
        "(name, favourite food, etc.), call mem0_memory with action='store' "
        "to remember it, then confirm briefly (e.g. \"✅ I'll remember that!\").\n"
        "- When the user asks about something they told you before, call "
        "mem0_memory with action='retrieve' to look it up, then answer using "
        "what you found.\n"
        "Be concise."
    ),
)


# ============================================================
# TODO 3: Interactive loop — chat with the memory agent
# ============================================================

print("🧠 Memory Agent Ready!")
print("Try: 'Remember that my name is [your name] and I love [food]'")
print("Then: 'What's my name and what food do I like?'")
print("Type 'quit' to exit.\n")

while True:
    try:
        user_input = input("You: ").strip()
        if not user_input:
            continue
        if user_input.lower() in ("quit", "exit", "q"):
            print("Bye! 👋")
            break

        # Send the user's message to the agent. The agent decides on its own
        # whether to store a new memory or recall an existing one.
        print("Agent: ", end="")
        agent(user_input)
        print()

    except KeyboardInterrupt:
        print("\nBye! 👋")
        break

print("\n✅ Challenge 3 complete!")
