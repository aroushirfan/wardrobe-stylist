"""
Try prompt -> filters from the terminal, without the web app.

    python scripts/try_prompts.py                    # sample prompts, LLM if key set
    python scripts/try_prompts.py "beach day"        # your own prompt
    python scripts/try_prompts.py --keywords         # force the keyword fallback
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # import from project root

from dotenv import load_dotenv

load_dotenv()

import stylist  # noqa: E402  (must come after load_dotenv)

SAMPLES = [
    "cosy for a rainy day",
    "smart but comfy",
    "hot summer afternoon at the beach",
    "gym then errands",
    "job interview, something in navy",
    "I feel a bit sad today",
]

args = sys.argv[1:]
if "--keywords" in args:
    args.remove("--keywords")
    os.environ.pop("LLM_API_KEY", None)

for prompt in args or SAMPLES:
    result = stylist.prompt_to_filters(prompt)
    f = result["filters"]
    print(f"\n> {prompt}   [{result['source']}]")
    print(f"  {result['explanation']}")
    for key in ("categories", "warmth", "style", "colour"):
        print(f"  {key:<10} {f[key] or '(any)'}")
