# Andaaz Se · अंदाज़ से

**Record dadi or nani explaining a recipe out loud. Get a recipe a first-timer can actually follow.**

Andaaz Se listens to a grandmother talking through a dish in Hindi, English or Hinglish ("thoda sa ghee daalna, jab tak gajar chamakdaar na dikhne lage…") and turns that rambling commentary into a clean recipe card:

- **Ingredients with real measurements.** Vague amounts like *thoda sa*, *mutthi bhar* or *andaaz se* become a best guess (*~1 tbsp*, *~1/4 cup*), always marked **guess**, with her original words printed beside it: *Dadi said: "thoda sa"*.
- **Numbered steps in plain English**, one action each.
- **Sensory cues kept, not lost.** "Look for this: the carrots turn glossy" sits right under the step it belongs to, with her own words quoted.
- **A family cookbook** saved as JSON files on your own computer.

Built solo for **WeMakeDevs × AWS Winter Hacks 2026**.

---

## Who it's for

- **The grandchild** who has eaten gajar ka halwa every December for twenty years and has no idea how to make it.
- **The grandmother** who has never measured anything in her life and shouldn't have to start now. She just talks.
- **Families spread across cities**, who want the recipe to outlive the one person who carries it in her head.

## Why winter

Winter is when these dishes happen: gajar ka halwa when the red Delhi carrots arrive, gond ke laddoo, sarson ka saag, til-gud for Sankranti. It's also when families gather in one kitchen. That's the moment to record her, and the recipes that exist only "andaaz se" are the ones most likely to be lost.

---

## How it works

```mermaid
flowchart LR
    subgraph Browser["Browser (Chrome / Edge)"]
        Mic["🎙️ Web Speech API<br/>hi-IN / en-IN"] --> TA["Transcript<br/>(or paste / sample)"]
        Card["Recipe card<br/>+ live agent trace"]
    end

    subgraph Laptop["Your laptop, no cloud"]
        API["FastAPI server<br/>app/server.py"]
        Scan["Pantry scan<br/>app/pantry.py"]
        subgraph Strands["Strands Agents (AWS open source)"]
            Agent["Agent loop<br/>app/agent.py"]
            T1["add_ingredient /<br/>remove_ingredient"]
            T2["estimate_vague_quantity<br/>→ kitchen knowledge table"]
            T3["record_steps"]
            T4["flag_sensory_cue"]
            Agent --> T1 & T2 & T3 & T4
        end
        Check["Code check<br/>(fills gaps, labelled)"]
        Ollama["Ollama<br/>qwen2.5:3b"]
        Store[("recipes/*.json")]
    end

    TA -- "POST /api/jobs" --> API --> Scan --> Agent
    Agent <-- "model calls" --> Ollama
    Agent --> Check --> Store
    API -- "poll trace + result" --> Card
```

**Where Strands Agents fits.** The [Strands Agents](https://github.com/strands-agents/sdk-python) SDK runs the agent loop: it sends the transcript and tool schemas to the local model (through Strands' built-in `OllamaModel` provider), executes the tool calls the model asks for, feeds results back, and stops when the work is recorded (a tool ends the loop with Strands' cooperative `agent.cancel(after_current_tools=True)`).

One request goes through three stages:

1. **Pantry scan** (plain Python, `app/pantry.py`). Finds every food word it knows in Hinglish, Devanagari or English (*gajar*, *गाजर*, *carrots*), plus the amount words nearest to it ("kaju badam kishmish, mutthi bhar" gives all three *mutthi bhar*). This pre-fills the ingredient list so a small model doesn't drop things mentioned in passing.
2. **The Strands agent** reads the transcript and that list and calls its tools:

| Tool | What it does |
|---|---|
| `add_ingredient` / `remove_ingredient` | Corrects the scanned list. Adding something she never said is refused by the tool. |
| `estimate_vague_quantity` | Turns *thoda sa ghee* into *~1 tbsp*. Uses a fixed table of Indian home-kitchen measures (*chutki*, *mutthi*, *katori*, *chammach*, *gaddi*, *andaaz se*…) crossed with the ingredient type (spice, fat, sweetener, nuts…), so the same words always give the same guess, with a confidence level. The model picks *which* amounts need it; it never makes up the number. Traditional exact measures (*ek paav* = 250 g, *aadha kilo* = 500 g) are recognised as exact, not guesses. |
| `record_steps` | Saves the dish name and the method, translated into plain-English steps. |
| `flag_sensory_cue` | Pins a "look for this" cue ("ghee separates at the edges") to its step, with her original words. |

3. **Code check.** If the small model skipped something, plain Python estimates any vague amount it missed and scans the steps for cue words. Every line it adds is labelled *"code check, not the agent"* in the trace, so you can always see what the agent did itself.

Tool arguments are kept flat (strings, numbers, a list of strings) on purpose: a 3B model on a laptop CPU calls those reliably; nested objects it fumbles.

**Everything is free and local.** No AWS account, no API keys, no credit card. The audio is transcribed by the browser and the recipe never leaves your computer.

---

## Setup (Windows, PowerShell)

You need:
- **Python 3.10+** ([python.org](https://www.python.org/downloads/))
- **Ollama** ([ollama.com/download](https://ollama.com/download)), free
- **Chrome or Edge** for voice input (Firefox can use the paste box)
- About 3 GB of free disk space and 8 GB+ of RAM. No GPU needed.

```powershell
git clone https://github.com/Saiesh0007/andaaz-se.git andaaz-se
cd andaaz-se
.\setup.ps1      # once: creates .venv, installs packages, downloads qwen2.5:3b (~2 GB)
.\run.ps1        # starts the server and opens http://localhost:8000
```

If PowerShell refuses to run scripts, allow them for this window only:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

### Using it

1. Click **Start listening** and let her talk, or click **Try a sample: gajar ka halwa**.
2. Click **Write the recipe**. You'll see each tool call the agent makes as it happens.
3. Read, print, or come back to it later under **Family cookbook**.

**Speed:** on a CPU-only laptop (tested on an Intel i5 with HD 520 graphics, 16 GB RAM), a two-minute Hinglish transcript takes **about 2 to 2.5 minutes** (115–170 s in testing) and a short English one about 1.5 minutes. The server warms the model up at startup so the system prompt is already cached. With a GPU it's much faster.

**Why qwen2.5:3b?** On this laptop it generates ~4.5 tokens/s. `qwen3:4b` was tested too: about half the speed (~2 tokens/s) and it rambled past the token limit before calling a tool. A 7B model would not leave enough free RAM. If you have a GPU, try `$env:ANDAAZ_MODEL="qwen2.5:7b"`.

### Options

| Environment variable | Default | Purpose |
|---|---|---|
| `ANDAAZ_MODEL` | `qwen2.5:3b` | Any Ollama model with tool calling, e.g. `qwen2.5:7b` if you have the RAM/GPU |
| `OLLAMA_HOST` | `http://localhost:11434` | Where Ollama is listening |

### Try the agent without the browser

```powershell
.\.venv\Scripts\python -m scripts.try_agent samples\gajar_ka_halwa.txt   # agent only, prints each tool call live
.\.venv\Scripts\python -m scripts.try_server samples\gajar_ka_halwa.txt  # through the running server, like the page does
.\.venv\Scripts\python -m tests.test_kitchen                              # checks for the scan and estimator (no model needed)
```

---

## Project layout

```
app/
  agent.py        Strands agent, its tools, and the code check
  pantry.py       Pantry scan: food words + nearest amount, Hinglish/Devanagari/English
  quantities.py   Kitchen knowledge: vague phrase → best-guess measurement
  server.py       FastAPI: jobs, saved recipes, samples, health check
static/           The page: index.html, style.css, app.js (no build step)
samples/          Sample transcripts for demos without a microphone
recipes/          Your saved recipes (JSON)
scripts/          try_agent.py, try_server.py: run it from the terminal
tests/            test_kitchen.py: checks for the pantry scan and estimator
DEMO_SCRIPT.md    Shot-by-shot script for the demo video
```

## Limits, honestly

- The guesses are guesses. *Andaaz se* sugar depends on the carrots, the family and the dadi. The card says so and shows her words so the cook can judge.
- A 3B model running on a CPU is modest. The ingredient list and amounts are reliable (the pantry scan and kitchen table do that work), but the model's English steps can come out in a slightly different order than she said them, or merge two stages. Her readiness cues are always quoted in her own words and placed by matching what they talk about, so the most important information survives even when the translation is imperfect. The trace shows exactly what the agent did and what the code check fixed.
- Browser speech recognition in Chrome/Edge uses the browser vendor's speech service. The paste box works fully offline.

## License

MIT
