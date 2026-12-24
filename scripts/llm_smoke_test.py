"""Milestone 3 / Evening 11 / Step 1 — check LiteLLM reaches your model.

Run:  python scripts/llm_smoke_test.py
"""

import os

from dotenv import load_dotenv
from litellm import completion

load_dotenv()
model = os.getenv("LITELLM_MODEL")

response = completion(model=model, messages=[{"role": "user", "content": "Say hello!"}])
print(response.choices[0].message.content)
print(f"✅ LiteLLM working with {model}!")
