"""Milestone 3 / Evening 11 / Step 2 — prompting basics (3 small LLM calls).

Run:  python scripts/llm_examples.py
"""

import os

from dotenv import load_dotenv
from litellm import completion

load_dotenv()
model = os.getenv("LITELLM_MODEL")


def ask(prompt: str) -> str:
    response = completion(model=model, messages=[{"role": "user", "content": prompt}])
    return response.choices[0].message.content


print("Example 1 (simple):", ask("Explain async/await in Python in one sentence"))

print(
    "\nExample 2 (JSON output):",
    ask(
        'Given this article title: "New AI Model Released"\n'
        "Output JSON with these fields: relevant (boolean), reason (string)\n\n"
        '{"relevant": true/false, "reason": "explanation"}'
    ),
)

print(
    "\nExample 3 (few-shot):",
    ask(
        "Classify articles as AI-related or not.\n\nExamples:\n"
        'Title: "GPT-4 Released" -> AI-related: Yes\n'
        'Title: "Recipe for Pasta" -> AI-related: No\n'
        'Title: "Machine Learning in Healthcare" -> AI-related: Yes\n\n'
        'Now classify:\nTitle: "New JavaScript Framework"'
    ),
)
