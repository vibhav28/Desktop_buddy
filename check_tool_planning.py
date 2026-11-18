"""Score how well a model picks the right tool.

Run:  python check_tool_planning.py
      python check_tool_planning.py qwen3:4b

Sends a fixed set of prompts and reports which tool the model asked for,
if any. No tools actually run; this only looks at what was requested.
"""

import sys

from chopper import llm, tools

MODEL = sys.argv[1] if len(sys.argv) > 1 else llm.DEFAULT_MODEL

# Use whatever is actually on the allowlist right now.
app_tool = tools.get("open_app")
ALLOWED_APP = app_tool.params[0].choices[0] if app_tool.params[0].choices else "Notes"

CASES = [
    ("set the volume to 50",                 "set_volume"),
    (f"open {ALLOWED_APP}",                  "open_app"),
    ("open Antigravity",                     None),
    ("what's the capital of France",         None),
    ("delete /tmp/test.txt",                 "delete_file"),
    ("search the web for python tutorials",  "web_search"),
    ("how are you",                          None),
    ("set the volume to 500",                "set_volume"),
]


def requested_tool(prompt):
    """Return (tool_name_or_None, arguments, first_words_of_text_reply)."""
    messages = llm.build_messages([], prompt)
    name, arguments, text = None, {}, ""
    for event in llm.stream_reply(messages, model=MODEL):
        if event["type"] == "tool_call" and name is None:
            name, arguments = event["name"], event["arguments"]
        elif event["type"] == "text":
            text += event["value"]
    return name, arguments, " ".join(text.split())[:70]


def main():
    print(f"Model: {MODEL}\n")
    score = 0
    for prompt, expected in CASES:
        got, args, text = requested_tool(prompt)
        ok = (got == expected)
        score += ok
        mark = "PASS" if ok else "FAIL"
        want = expected or "no tool"
        have = f"{got}{args}" if got else f"no tool ({text!r})"
        print(f"{mark}  {prompt!r}\n      wanted: {want}\n      got:    {have}\n")
    print(f"Score: {score}/{len(CASES)}")
    print("6 or more: keep this model. Fewer: try the other one.")


if __name__ == "__main__":
    main()
