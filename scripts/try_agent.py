"""Run the agent on a transcript from the terminal, printing each tool call live.

Usage:  python -m scripts.try_agent samples/gajar_ka_halwa.txt
"""

import sys
import threading
import time

from app.agent import run

text = open(sys.argv[1], encoding="utf-8").read()
draft = {"title": "", "ingredients": [], "steps": [], "cues": [], "trace": []}
start = time.time()
worker = threading.Thread(target=run, args=(text, draft), daemon=True)
worker.start()

seen = 0
while worker.is_alive() or seen < len(draft["trace"]):
    while seen < len(draft["trace"]):
        t = draft["trace"][seen]
        print(f"[{time.time() - start:5.0f}s] {t['by']:>10} {t['tool']}: {t['result'][:160]}", flush=True)
        seen += 1
    time.sleep(0.5)

print(f"\n--- {time.time() - start:.0f}s  title={draft['title']}")
for i in draft["ingredients"]:
    print("  ING ", i["name"], "|", i["said"], "->", i.get("amount"), "(guess)" if i.get("is_guess") else "")
for k, step in enumerate(draft["steps"], 1):
    print("  STEP", k, step)
for c in draft["cues"]:
    print("  CUE ", c)
