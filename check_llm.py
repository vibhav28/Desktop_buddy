"""Quick health check for the local model connection.

Run from the project root:   python check_llm.py
"""

import time

from chopper import llm

print("Ollama reachable:", llm.is_available())

msgs = llm.build_messages([], "Hi! Who are you, in one sentence?")
start = time.time()
reply = llm.complete(msgs)
print(f"\n--- {llm.DEFAULT_MODEL} ({time.time() - start:.1f}s) ---")
print(reply)

msgs2 = llm.build_messages([], "In one sentence, what is a virtual environment?")
start = time.time()
reply2 = llm.complete(msgs2, model="qwen3:4b", think=False)
print(f"\n--- qwen3:4b, think=False via API ({time.time() - start:.1f}s) ---")
print(reply2)
print("\nLeaked thinking?", "<think>" in reply2 or "</think>" in reply2)
