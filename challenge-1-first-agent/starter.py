"""
Challenge 1: Your First AI Agent
Build a simple agent using Strands SDK + Ollama (runs locally!)

Instructions:
  1. Fill in the TODO sections below
  2. Run: python starter.py
  3. Make sure 'ollama serve' is running in another terminal
"""

# TODO 1: Import Agent from strands
from strands import Agent

# TODO 2: Import OllamaModel from strands
from strands.models.ollama import OllamaModel

# TODO 3: Create an OllamaModel instance
# Points Strands at the Ollama server running locally on your machine.
ollama_model = OllamaModel(
    host="http://localhost:11434",
    model_id="llama3.2:3b",
)

# TODO 4: Create an Agent with the ollama_model
# tools=[] because we are not giving the agent any tools yet (Challenge 2 does that).
agent = Agent(
    model=ollama_model,
    tools=[],
    system_prompt="You are a helpful assistant. Be brief.",
)

# TODO 5: Ask the agent a question and print the response
# Strands streams the answer to the console as the model generates it.
print("🤖 Agent: ", end="")
agent("Tell me a surprising fun fact about honey bees")

print("\n✅ Challenge 1 complete!")
