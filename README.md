# Builders Skill Sprint — April 2026 (Challenges 1–5)

My completed solutions for the [AWS User Group Madurai — Builders Skill Sprint, April 2026](https://github.com/AWS-User-Group-Madurai/builders-skill-sprint-challenges/tree/main/April-2026), built with the **Strands Agents SDK**.

Challenges 1–4 are done exactly as the challenge repo specifies (same tools, same expected behaviour). Challenge 5 is the "innovate" task — an MCP-powered **Amazon Retail brand/vendor** agent. I'm approaching all of this as a business person on Amazon Retail learning AI agents hands-on.

| # | Challenge | Model | Status |
|---|-----------|-------|--------|
| 1 | First Agent | Ollama `llama3.2:3b` (local) | ✅ Solved & **run** |
| 2 | Tools (calculator + weather + age) | Amazon Nova Pro (Bedrock) | ✅ Solved & **run** |
| 3 | Persistent Memory (FAISS) | Amazon Nova Pro (Bedrock) | ✅ Solved & **run** (incl. persistence across restart) |
| 4 | Full Agent (tools + memory + streaming) | Amazon Nova Pro (Bedrock) | ✅ Solved & **run** (all 5 tools + recall) |
| 5 | Innovate: MCP agent — **RetailCloud Cost Advisor** | Amazon Nova Pro (Bedrock) | ✅ Solved & **run** (AWS Pricing MCP) |

All five were run successfully — Challenge 1 locally via Ollama, Challenges 2–5
against Amazon Bedrock. Everything uses **Amazon Nova only** (no Anthropic Claude
access needed — see the Challenge 3 note below). Saved terminal outputs for every
challenge are in [`outputs/`](outputs/).

---

## Folder structure

```
builders-skill-sprint-april2026/
├── README.md                      ← you are here
├── requirements.txt               ← all Python deps (incl. ones the repo README omits)
├── outputs/                       ← saved terminal output for each challenge (for screenshots)
│   ├── challenge-1/output.txt ... challenge-5/output.txt
├── challenge-1-first-agent/
│   ├── README.md                  ← original challenge instructions
│   └── starter.py                 ← ✅ completed solution
├── challenge-2-tools/
│   ├── README.md
│   └── starter.py                 ← ✅ completed solution
├── challenge-3-memory/
│   ├── README.md
│   └── starter.py                 ← ✅ completed solution
├── challenge-4-full-agent/
│   ├── README.md
│   └── starter.py                 ← ✅ completed solution (tools + memory + streaming)
└── challenge-5-innovate-mcp-chatbot/
    ├── README.md
    └── starter.py                 ← ✅ RetailCloud Cost Advisor (AWS Pricing MCP)
```

---

## One-time setup

```bash
# From inside this folder. Strands needs Python 3.10+ (built/tested on 3.12).
python3.12 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

> 📌 **Heads-up:** the original challenge README's pip line is missing two packages
> that `mem0_memory` (Challenge 3) imports at load time: `mem0ai` and `opensearch-py`.
> They're already in `requirements.txt` here, so a single `pip install -r requirements.txt`
> covers all three challenges.

---

## Running Challenge 1 (local, no cloud) ✅

Challenge 1 runs 100% offline using Ollama.

```bash
# Terminal A — start the local model server
ollama serve

# Terminal B — one-time model download (~2 GB)
ollama pull llama3.2:3b

# Then run the agent
source venv/bin/activate
python challenge-1-first-agent/starter.py
```

Expected output (the answer streams in live):

```
🤖 Agent: Here's a fun fact: Python was named after the British comedy
group "Monty Python's Flying Circus", not the snake!
✅ Challenge 1 complete!
```

---

## Running Challenges 2 & 3 (need AWS Bedrock)

These use **Amazon Nova Pro** via Bedrock, so you need AWS set up first:

```bash
aws configure                       # enter your access key / secret / region
# In the AWS Bedrock console, enable model access for "Amazon Nova Pro"
# (model id used here: us.amazon.nova-pro-v1:0)

source venv/bin/activate
python challenge-2-tools/starter.py
python challenge-3-memory/starter.py
```

**Challenge 2** asks the agent three questions; it picks the right tool each time:
- `What is 42 * 17?` → built-in **calculator** → `714`
- `What's the weather in Chennai?` → custom **weather** tool (live data from wttr.in)
- `How old is someone born on 2000-05-15?` → custom **age_calculator** tool

**Challenge 3** is an interactive chat with persistent memory:
```
You: Remember that my name is Ravi and I love biryani
Agent: ✅ I'll remember that!
You: What's my name and what food do I like?
Agent: Your name is Ravi and you love biryani!
```
Quit (`quit`) and re-run — because the facts are stored in a local **FAISS**
vector index on disk (`/tmp/mem0_384_faiss/`), the agent still remembers them on
the next run. ✅ Verified: a fresh process that only *asks* (never stores) still
answers "Your name is Ravi, and you love biryani."

### ⚠️ Challenge 3 — Nova-only notes (important)

Out of the box, `mem0_memory` uses **Anthropic Claude Haiku** as its internal
fact-extraction model. To run on **Amazon Nova only**, the solution does two things
(both at the top of `challenge-3-memory/starter.py`):

1. **Points mem0 at Nova** via env vars (`MEM0_LLM_MODEL=us.amazon.nova-pro-v1:0`,
   `MEM0_EMBEDDER_MODEL=amazon.titan-embed-text-v2:0`).
2. **Applies two small compatibility shims** for a bug in `mem0ai` 0.1.118's
   Nova/Bedrock-Converse path: it sent message content as plain strings (Converse
   needs `[{"text": ...}]` blocks) and parsed the reply as an `invoke_model` stream.
   The shims fix both so Nova works end-to-end. Remove them once mem0 ships native
   Nova support.

Also note: `strands-agents-tools` requires **`mem0ai<1.0.0`** (the `requirements.txt`
here pins it). A bare `pip install mem0ai` grabs 2.x, whose changed API breaks the tool.

---

## Running Challenge 4 — Full Agent (needs AWS Bedrock)

Combines everything: **calculator + weather + age + a bonus discount tool +
mem0 memory + live streaming**, all in one interactive agent ("Kart 🛒").

```bash
source venv/bin/activate
python challenge-4-full-agent/starter.py
```

Example conversation (from `outputs/challenge-4/output.txt`):
```
You: Remember my name is Priya and I'm from Madurai   → ✅ Stored!
You: What's the weather in my city?                   → weather tool → Madurai 36°C
You: How old is someone born on 2002-03-15? Also 365*24? → age + calculator → 24 yrs, 8760
You: A jacket costs 4000, what's the price at 25% off?   → discount tool → ₹3000 (save ₹1000)
You: What's my name?                                   → memory recall → "Your name is Priya!"
```

> 💡 Memory tip: mem0 stores facts in a shared FAISS index, so old facts from
> earlier runs can pollute recall. The solution clears `retail_user`'s memory at
> the start of a demo for clean, reproducible results. It reuses the same
> Nova-only mem0 shims described above.

---

## Running Challenge 5 — RetailCloud Cost Advisor (needs AWS Bedrock + uvx)

The "innovate" challenge: an MCP-powered **AWS cost advisor** for a retail business
owner. It connects to the official **AWS Pricing MCP server**
(`awslabs.aws-pricing-mcp-server`, run via `uvx`) and uses Amazon Nova Pro to answer
AWS cost questions with **live pricing data**.

```bash
# Requires `uvx` (from the `uv` tool) on PATH — it downloads the MCP server on first run.
# The AWS credentials need pricing:* access (the Pricing API lives in us-east-1).
export AWS_PROFILE=...  AWS_REGION=us-east-1
source venv/bin/activate
python challenge-5-innovate-mcp-chatbot/starter.py
```

What it does (from `outputs/challenge-5/output.txt`):
- **Lists priceable AWS services** — via the `get_pricing_service_codes` MCP tool.
- **Answers real price questions** — e.g. "EC2 t3.medium per hour in us-east-1" → it
  chains `get_pricing_service_attributes` → `get_pricing_attribute_values` →
  `get_pricing` and returns the live figure (**$0.0416/hr**), explained in plain
  business terms.

All numbers come from the AWS Pricing API through MCP — nothing is hard-coded, so
prices stay current.

---

## What I learned (business-person notes)

- **Challenge 1** — an "agent" is just a model + a system prompt (its personality/instructions). Running it locally with Ollama means no cloud bill and no API key.
- **Challenge 2** — **tools** are plain Python functions tagged with `@tool`. The agent reads each function's *docstring* to decide which one to call. That's how it knows the weather question needs the weather tool, not the calculator.
- **Challenge 3** — there are two kinds of memory: short-term *conversation history* (forgotten when you quit) and *persistent memory* (FAISS on disk) that survives restarts — the difference between an assistant that forgets you every session and one that remembers your preferences.
- **Challenge 4** — these pieces *compose*: one agent can hold several tools + memory + streaming at once, and it figures out on its own which tool(s) each request needs (even two in one sentence). Streaming is just a callback that prints chunks as they arrive — that's what makes it feel "live".
- **Challenge 5** — **MCP** (Model Context Protocol) lets an agent plug into a ready-made tool server without me writing the tools. Here the same Nova agent connects to the official **AWS Pricing MCP server** and becomes a cost advisor that pulls *live* AWS prices — it even chains discovery tools (find the service → find the filters → fetch the price) on its own to answer "what does this server cost?".
