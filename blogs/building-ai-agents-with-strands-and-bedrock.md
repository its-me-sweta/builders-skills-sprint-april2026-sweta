# From "Hello, Agent" to MCP: Building Five AI Agents with Strands + Amazon Bedrock

*A build log of the AWS User Group Madurai "Builders Skill Sprint — April 2026". Five
challenges, from a local Ollama agent to an MCP-powered AWS cost advisor. Written for
people who already know what an agent loop and a tool call are, and want the engineering
detail — including the parts that broke.*

---

## TL;DR

I worked through all five sprint challenges using the [Strands Agents SDK](https://strandsagents.com):

| # | Agent | Model | Notable engineering |
|---|-------|-------|---------------------|
| 1 | First agent | Ollama `llama3.2:3b` (local) | Provider abstraction, system prompts |
| 2 | Tool-using agent | Amazon Nova Pro (Bedrock) | `@tool` decorator, docstring-driven tool selection |
| 3 | Memory agent | Nova Pro + FAISS | `mem0_memory`, and a real **mem0 ↔ Nova** compatibility fight |
| 4 | Full agent | Nova Pro | tools + memory + streaming in one loop, multi-tool turns |
| 5 | MCP agent | Nova Pro + AWS Pricing MCP | model-driven tool *discovery* against a live API |

The headline lesson: **the SDK is the easy part.** The interesting work is in the
seams — model access on Bedrock, library version skew, embedding/recall quality, and
how an agent behaves when a tool's schema is larger than its context budget.

Everything below was actually run; the terminal captures are verbatim from
[`../outputs/`](../outputs/).

---

## Setup and the first three gotchas

Before any agent ran, three environment issues had to be cleared. Worth stating up
front because they'll bite anyone following the same path:

1. **Python version.** Strands needs **3.10+**. The box defaulted to 3.9, so the whole
   thing lives in a `python3.12` venv.
2. **`mem0ai` version skew (Challenge 3+).** `strands-agents-tools` pins
   `mem0ai<1.0.0,>=0.1.99`. A bare `pip install mem0ai` happily installs **2.x**, whose
   API moved `user_id` into a `filters={...}` argument — so `strands_tools.mem0_memory`
   calls it the old way and breaks. Pinning to `0.1.118` fixes it.
3. **Hidden transitive imports.** `strands_tools.mem0_memory` imports `mem0` **and**
   `opensearchpy` at module load, even when you use the FAISS backend. The sprint's
   `pip install` line omits both. They're in this repo's `requirements.txt`.

With that out of the way:

```bash
python3.12 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
```

---

## Challenge 1 — The first agent (local, Ollama)

**Goal:** the minimum viable agent — a model plus a system prompt — running fully
offline. No cloud, no key.

**Approach.** Strands treats the model as a pluggable provider. For local inference
that's `OllamaModel` pointed at the Ollama daemon. The "agent" is just that model bound
to a system prompt and (here) an empty toolset.

```python
from strands import Agent
from strands.models.ollama import OllamaModel

ollama_model = OllamaModel(host="http://localhost:11434", model_id="llama3.2:3b")
agent = Agent(model=ollama_model, tools=[], system_prompt="You are a helpful assistant. Be brief.")
agent("Tell me a surprising fun fact about honey bees")   # streams to stdout
```

The thing to internalise here is the **provider abstraction**. Challenges 2–5 swap
`OllamaModel` for a Bedrock model id and *nothing else about the agent concept
changes*. Local vs. cloud is a one-line decision.

**Output** (verbatim):

```text
🤖 Agent: Honey bees can recognize human faces and respond differently to familiar
versus unfamiliar faces. They'll even change their behavior, such as becoming more or
less aggressive, depending on whether they know the person.
✅ Challenge 1 complete!
```

The bonus task — "change the personality" — is the cleanest demonstration that a
system prompt *is* the behaviour. Same model, two prompts:

```text
Q3: What is an S3 bucket, explained simply?
Agent: An Amazon S3 (Simple Storage Service) bucket is a digital container on the
internet where you can store and manage your files, images, videos, and other data...

[system_prompt = "You are William Shakespeare..."]
Q: Tell me a fun fact about the moon
Agent: O, fairest moon, thy phases dost entice,
A wondrous sight, in silvery light's device.
'Tis said that thou hast caused great tides to rise,
When thou, in fullness, dost thy face disclose.
```

---

## Challenge 2 — Tools (Amazon Nova Pro on Bedrock)

**Goal:** give the agent tools — the built-in `calculator` plus two custom ones
(`weather`, `age_calculator`) — and let it route each request to the right one.

**Approach.** In Strands a tool is a plain function wrapped with `@tool`; the
**docstring and type hints become the tool's schema**. That's the whole contract — the
model reads the description to decide *when* to call it and *with what arguments*.

```python
from strands import Agent, tool
from strands_tools import calculator

@tool
def weather(city: str) -> str:
    """Get the current weather for a city.

    Args:
        city: The name of the city.
    """
    # ... calls wttr.in and formats the result ...

@tool
def age_calculator(birth_date: str) -> str:
    """Calculate age from a birth date.

    Args:
        birth_date: Date of birth in YYYY-MM-DD format.
    """
    born = datetime.strptime(birth_date, "%Y-%m-%d").date()
    today = date.today()
    return f"Age: {today.year - born.year - ((today.month, today.day) < (born.month, born.day))} years old"

agent = Agent(model="us.amazon.nova-pro-v1:0",
              tools=[calculator, weather, age_calculator], ...)
```

Two engineering notes:

- **Passing a string model id makes Strands default to Bedrock.** `us.amazon.nova-pro-v1:0`
  is an *inference profile* id, not a bare model id — Nova Pro is invoked through a
  cross-region inference profile, and using the bare `amazon.nova-pro-v1:0` will fail
  on-demand. (This distinction matters a lot in Challenge 3.)
- I kept the `weather` tool dependency-free with `urllib` instead of `requests`, so the
  only third-party surface is Strands itself.

**Output** — note the visible reasoning and the `Tool #n` markers; the agent picks a
different tool for each question:

```text
🧮 Math test:
<thinking> ... I will use the calculator tool ... </thinking>
Tool #1: calculator
The result of 128 * 64 is 8192.

🌤️ Weather test:
Tool #2: weather
The current weather in Mumbai is sunny with a temperature of 31°C (feels like 38°C).

🎂 Age test:
Tool #3: age_calculator
Someone born on 1995-11-30 is 30 years old.
```

The `weather` value is live (wttr.in); the age is computed in Python. The model is
doing *routing and argument extraction*, not arithmetic — exactly what you want.

---

## Challenge 3 — Persistent memory (FAISS), and a real fight with mem0

**Goal:** memory that survives a process restart. Strands already replays
*conversation history* within a session; this challenge is about *durable* memory via
`mem0_memory` backed by a local FAISS vector index.

The "happy path" is three lines:

```python
from strands_tools import mem0_memory
agent = Agent(model=MODEL, tools=[mem0_memory],
              system_prompt="...always use mem0_memory with user_id='retail_user'...")
```

…and then reality intervened. This was the most involved challenge by far, so here's
the debugging trail.

### Problem 1 — mem0 defaults to a model I couldn't invoke

`mem0` uses an internal LLM to *extract* facts from text before embedding them. Its
default is Anthropic Claude Haiku. On my Bedrock account Anthropic models are gated
behind the "use-case details" form, so every extraction failed. I had to repoint mem0
at **Nova** via the env vars it reads at import time:

```python
os.environ.setdefault("MEM0_LLM_MODEL", "us.amazon.nova-pro-v1:0")
os.environ.setdefault("MEM0_EMBEDDER_MODEL", "amazon.titan-embed-text-v2:0")
```

### Problem 2 — mem0's Nova code path is buggy

With Nova selected, mem0 0.1.118 still failed, in two distinct places in its
`aws_bedrock` LLM provider:

1. **Message formatting.** Its `_format_messages_amazon` sends message `content` as a
   plain **string** and emits a `"system"` role inside `messages`. Bedrock's *Converse*
   API requires `content` to be a list of blocks (`[{"text": ...}]`) and has no
   `system` role inside `messages` (system goes in a separate field). The Anthropic
   formatter does this correctly; the Amazon one doesn't.
2. **Response parsing.** Its `_parse_response` reads `response["body"].read()` — the
   *invoke_model* shape — but the Nova path actually calls *Converse*, whose reply is
   `response["output"]["message"]["content"][0]["text"]`. So it threw
   `'NoneType' object has no attribute 'read'`.

Rather than fork mem0, I patched both methods at runtime with two small, documented
shims applied before the agent is built:

```python
from mem0.llms import aws_bedrock as _bedrock

def _format_messages_amazon_nova(self, messages):
    formatted, system_texts = [], []
    for m in messages:
        if m["role"] == "system":
            system_texts.append(m["content"])
        else:
            formatted.append({"role": m["role"], "content": [{"text": m["content"]}]})
    if system_texts:                       # fold system text into the first user turn
        block = {"text": "\n\n".join(system_texts)}
        (formatted[0]["content"].insert(0, block) if formatted and formatted[0]["role"] == "user"
         else formatted.insert(0, {"role": "user", "content": [block]}))
    return formatted

_orig = _bedrock.AWSBedrockLLM._parse_response
def _parse_converse(self, response, tools=None):
    if not tools and isinstance(response, dict) and "output" in response:
        try: return response["output"]["message"]["content"][0]["text"]
        except (KeyError, IndexError, TypeError): pass
    return _orig(self, response, tools)

_bedrock.AWSBedrockLLM._format_messages_amazon = _format_messages_amazon_nova
_bedrock.AWSBedrockLLM._parse_response = _parse_converse
```

### Problem 3 — recall quality and memory pollution

Once it worked, an *intermittent* failure appeared: sometimes the recall came back with
the wrong fact. Root cause wasn't the code — it was **state**. FAISS persists to a
shared on-disk index (`/tmp/mem0_384_faiss/`), so facts from earlier runs accumulated
and skewed the nearest-neighbour ranking for ambiguous queries like "what's my name?".
The fix is operational, not code: clear the user's memories at the start of a demo for
deterministic results. (Good reminder that with vector memory, *your test data is
durable state* and needs lifecycle management.)

**Output** — store, recall, then a **fresh process** that only asks (proving
persistence):

```text
=== RUN A: store, then recall ===
You: Remember that my name is Sweta and I love filter coffee
Tool #1: mem0_memory
✅ I'll remember that!
You: What is my name and what drink do I like?
Tool #2: mem0_memory
Your name is Sweta and you love filter coffee.

=== RUN B: NEW process, recall ONLY (nothing stored this run) ===
You: What is my name and what drink do I like?
Tool #1: mem0_memory
Tool #2: mem0_memory
Your name is Sweta and you like filter coffee.
```

Run B is the actual proof: a brand-new process, no store call, and the fact comes back
from disk.

---

## Challenge 4 — The full agent (tools + memory + streaming)

**Goal:** compose everything — calculator, weather, age, memory — into one agent, add a
**bonus tool** of my own, and stream the output token-by-token.

**Approach.** Composition is trivial once the pieces exist: it's one `tools=[...]` list.
The two new ideas are *streaming* and *multi-tool turns*.

Streaming in Strands is a **callback handler** — a function invoked for every event.
Print `data` chunks as they arrive, and announce a tool the moment the model commits to
it. The only subtlety is that the `current_tool_use` event repeats while the tool's
arguments stream in, so I de-dupe on the tool name:

```python
_last_tool = {"name": None}
def stream_callback(**kwargs):
    if "data" in kwargs:
        print(kwargs["data"], end="", flush=True)
    name = (kwargs.get("current_tool_use") or {}).get("name")
    if name and name != _last_tool["name"]:
        _last_tool["name"] = name
        print(f"\n🔧 Using tool: {name}")
```

My bonus tool is a retail `discount_calculator(price, percent_off)`. The system prompt
gives the agent a persona ("Kart 🛒") and an explicit tool catalogue plus the
store/recall protocol with a fixed `user_id`.

**Output** — the interesting bits are the *multi-tool* turns. One sentence ("how old…
also what's 144×12?") fires **two** tools; the weather turn first *retrieves the city
from memory* and then calls weather:

```text
You: Remember my name is Arjun and I'm from Bangalore
🔧 Using tool: mem0_memory
✅ Stored! Welcome, Arjun from Bangalore! 🛒😄

You: What's the weather in my city?
🔧 Using tool: mem0_memory      ← recalls "Bangalore"
🔧 Using tool: weather
The current weather in Bangalore is partly cloudy ... 32°C ...

You: How old is someone born on 1998-07-22? Also what's 144 * 12?
🔧 Using tool: age_calculator
🔧 Using tool: calculator
Someone born on 1998-07-22 is 27 years old. 🎉 And 144 multiplied by 12 equals 1728. 🧮

You: A pair of shoes costs 2500, what's the price at 30% off?
🔧 Using tool: discount_calculator
The price of the shoes after a 30% discount is ₹1750.00. You save ₹750.00! 🛍️💰

You: What's my name?
🔧 Using tool: mem0_memory
Your name is Arjun! 😄
```

That "retrieve city → call weather" chain is the moment the agent stops looking like a
glorified `if/else` and starts looking like a planner.

---

## Challenge 5 — MCP: an AWS cost advisor over a live pricing API

**Goal (innovate):** build something real on top of an MCP server. I built a
**RetailCloud Cost Advisor** — a retail-operator-facing agent that answers AWS cost
questions using the official **AWS Pricing MCP server**
(`awslabs.aws-pricing-mcp-server`).

**Why MCP matters here.** The whole point is that *I wrote zero tools*. The MCP server
exposes a toolset (`get_pricing_service_codes`, `get_pricing_service_attributes`,
`get_pricing_attribute_values`, `get_pricing`, `generate_cost_report`, …) and Strands
adopts them at runtime:

```python
from strands.tools.mcp import MCPClient
from mcp import StdioServerParameters, stdio_client

aws_pricing_mcp = MCPClient(lambda: stdio_client(StdioServerParameters(
    command="uvx", args=["awslabs.aws-pricing-mcp-server@latest"], env=server_env)))

with aws_pricing_mcp:                       # session must stay open for the whole chat
    tools = aws_pricing_mcp.list_tools_sync()
    agent = Agent(model=MODEL, tools=tools, callback_handler=stream_callback, ...)
    # interactive loop here
```

Two implementation details that aren't obvious:

- **Process plumbing.** The server runs as a `uvx` subprocess over stdio. It needs the
  AWS credentials and region passed through its `env`, and `uvx` on its `PATH`. The
  Pricing API only lives in `us-east-1`/`ap-south-1`, and the principal needs
  `pricing:*`.
- **The `with` block is load-bearing.** The MCP session has to stay open for the entire
  conversation, so the chat loop lives *inside* the context manager.

**Approach to the agent itself.** The pricing API is not a "give me the price" call —
it's a faceted catalogue. The system prompt tells the agent to *discover before it
queries*: find the service code, find the valid filter values, then call `get_pricing`.
This is where a capable model earns its keep.

**Output** — watch the agent **chain discovery tools on its own**, recover from a wrong
filter value, and even handle a response that blew the context limit:

```text
You: Roughly what does Amazon S3 Standard storage cost per GB per month in us-east-1?
<thinking> 1. Confirm 'AmazonS3' is the service code. 2. Discover attributes.
3. Confirm 'Standard' is a valid storageClass. 4. Fetch pricing. </thinking>
🔧 get_pricing_service_codes → 🔧 get_pricing_service_attributes
🔧 get_pricing_attribute_values → 🔧 get_pricing
<thinking> 'Standard' isn't a valid storageClass value here; try another approach </thinking>
... approximately $0.023 for the first 50 TB/month, $0.022 next 450 TB, $0.021 over 500 TB ...

You: What's the On-Demand hourly price of an RDS db.t3.micro MySQL database in us-east-1?
🔧 get_pricing_service_codes → 🔧 get_pricing_service_attributes
🔧 get_pricing_attribute_values → 🔧 get_pricing
<thinking> The query returned too many results, exceeding the character limit.
I need more specific filters... </thinking>
The On-Demand hourly price ... is $0.017 (Single-AZ) and $0.034 (Multi-AZ).
- Single-AZ: $0.017 * 730 = $12.41 per month
- Multi-AZ:  $0.034 * 730 = $24.82 per month
```

The RDS number is correct ($0.017/hr for db.t3.micro MySQL Single-AZ in us-east-1). The
honest part is the S3 turn: the agent *couldn't* cleanly filter to the "Standard"
storage class, said so, and gave a best-effort estimate. For a cost advisor that
transparency is a feature, but it's also a flag that with sprawling real-world APIs the
*system prompt should pin the exact filter keys* rather than trusting discovery every
time. That's the difference between a demo and production.

---

## Key takeaways

1. **The framework is a thin, honest abstraction.** "Agent = model + system prompt +
   tools" held across local Ollama and Bedrock Nova with one-line swaps. Strands didn't
   get in the way; the conceptual model is small and it stays small.

2. **System prompts are the cheapest, highest-leverage code you'll write.** Persona,
   tool-selection policy, the "discover before you query" workflow, the fixed
   `user_id` — all of it is prompt. Treat prompts as a first-class, reviewed artifact.

3. **Tool *schemas* are the real API.** The model only knows what the docstring and
   types tell it. Vague descriptions → wrong tool choice. And when a tool returns more
   than the context can hold (the RDS turn), the model has to *self-correct with
   tighter filters* — design tools and prompts so that path is short.

4. **Vector memory is durable state, with all that implies.** It survives restarts
   (the point), but it also *accumulates* across runs and degrades recall if you don't
   manage its lifecycle. Embedder + extraction-LLM choice directly affects answer
   quality.

5. **Most of the real effort was integration, not "AI".** Bedrock inference profiles
   vs. bare model ids, an account without Anthropic access, a `mem0ai` major-version
   bump, two genuine bugs in mem0's Nova/Converse path, subprocess/stdio plumbing for
   MCP. None of it is glamorous, and all of it is what stands between a notebook and a
   working agent.

6. **MCP changes the unit of reuse.** Challenge 5's agent shipped with *zero*
   hand-written tools and still queried a live AWS API, recovering from bad filters on
   its own. Once tools are a network protocol instead of in-repo functions, "what can
   my agent do" becomes "what servers can I point it at" — and that's the part of this
   stack I'm most convinced about.

*All five agents were built and run end-to-end. Challenge 1 ran locally on Ollama;
Challenges 2–5 ran against Amazon Bedrock (Nova Pro). Verbatim terminal captures live in
[`../outputs/`](../outputs/), and the runnable solutions are one folder up.*
