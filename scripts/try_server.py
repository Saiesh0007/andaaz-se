"""Smoke-test the running server: submit a sample, poll the job, print the card.

Usage:  python -m scripts.try_server samples/methi_thepla_english.txt
"""

import json
import sys
import time

import httpx

http = httpx.Client(timeout=60)  # the server can be slow to answer while the model has the CPU

BASE = "http://localhost:8000"
text = open(sys.argv[1], encoding="utf-8").read()
job = {"id": sys.argv[2]} if len(sys.argv) > 2 else http.post(f"{BASE}/api/jobs", json={"transcript": text, "cook": "Nani"}).json()
print("job", job["id"])
seen = 0
while True:
    try:
        s = http.get(f"{BASE}/api/jobs/{job['id']}").json()
    except httpx.TransportError:  # a dropped keep-alive connection; just ask again
        time.sleep(1)
        continue
    for t in s["trace"][seen:]:
        print(f"  [{s['elapsed']:4}s] {t['by']:>10} {t['tool']}: {t['result'][:110]}")
    seen = len(s["trace"])
    if s["status"] in ("done", "error"):
        break
    time.sleep(2)
if s["status"] == "error":
    sys.exit(f"ERROR {s['error']}")
r = s["recipe"]
print(f"\n{r['title']} ({r['seconds']}s) saved as {r['id']}")
for i in r["ingredients"]:
    print(f"  {i['amount']:<34} {i['name']}   [{i['said']}]{' GUESS' if i['is_guess'] else ''}")
for n, step in enumerate(r["steps"], 1):
    print(f"  {n}. {step}")
for c in r["cues"]:
    print("  CUE", json.dumps(c, ensure_ascii=False))
print("saved recipes:", [x["id"] for x in http.get(f"{BASE}/api/recipes").json()])
