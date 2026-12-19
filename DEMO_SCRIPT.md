# Andaaz Se: demo video script (target 2:45, hard limit 3:00)

Recorded with OBS. Two scenes are enough:
- **Scene A, "Browser":** Chrome at http://localhost:8000, window 1280×800, zoom 110%.
- **Scene B, "Code":** VS Code with `app/agent.py` open, font size 18+.

Add a mic input for your voiceover. If you have a real recording of a dadi/nani, even 20 seconds from your phone, play it in shot 2: it's the single most convincing moment in the video.

## Before you hit record

1. Run `.\run.ps1` and wait until the page says **"Ready. Using qwen2.5:3b…"** (the warm-up). Then do one full practice run so the model and prompt cache are hot.
2. Delete the practice card from `recipes\` if you want an empty cookbook, or keep one card so the "Family cookbook" list isn't empty.
3. Close other heavy apps (the model runs on CPU).
4. **The agent takes about 2 to 2.5 minutes on this laptop.** Don't sit through it on camera. Record the run in full, then in editing cut from "agent starts" to "card appears" while keeping 3 to 4 seconds of the live trace scrolling (see shot 6). Say in the voiceover that the clip is sped up; judges respect that.

---

| # | Time | Scene | What's on screen | Voiceover (say roughly this) |
|---|---|---|---|---|
| 1 | 0:00–0:15 | A | Page loaded, empty. Slowly scroll past the title "Andaaz Se · अंदाज़ से". | "Every winter my dadi makes gajar ka halwa. Ask her for the recipe and you get: *thoda sa ghee, cheeni andaaz se, jab tak chamakdaar na ho jaaye.* That recipe exists only in her head." |
| 2 | 0:15–0:30 | A | *(Optional: play 5–10 s of a real voice recording.)* Cursor hovers over the mic button. | "Andaaz Se is for the grandchild who wants to learn it, and for the dadi who should never have to measure anything. She just talks; it writes a recipe a first-timer can follow." |
| 3 | 0:30–0:50 | A | Click **Start listening**. Speak 2–3 Hinglish lines yourself, e.g. *"Kadhai mein thoda sa ghee daalna, aur gajar ko bhoonte rehna jab tak chamakdaar na dikhne lage."* Words appear live in the box. Click **Stop listening**. | "It listens in Hindi, English or Hinglish, using the browser's built-in speech recognition. Free, nothing to install." |
| 4 | 0:50–1:00 | A | Click **Try a sample: gajar ka halwa**. The full transcript fills the box. Scroll it briefly. | "For the demo I'll use a full transcript: about two minutes of dadi explaining the whole dish, rambling and all." |
| 5 | 1:00–1:10 | A | Click **Write the recipe**. Panel 2 appears with the timer. | "Now a Strands agent, AWS's open-source agent SDK, takes over. It's running on this laptop through Ollama with a small Qwen model. No cloud, no API key." |
| 6 | 1:10–1:35 | A | Live trace fills in: `pantry_scan`, several `estimate_vague_quantity` lines (*"thoda sa" ghee → ~1 tbsp*), `record_steps`, `flag_sensory_cue`. **Edit: speed this up 8–10× and label it "sped up".** | "You can watch it work. First a quick pantry scan finds every ingredient in her words. Then the agent takes over and calls tools: `estimate_vague_quantity` for each vague amount, `record_steps` to write the method in English, and `flag_sensory_cue` for every *you'll know it's ready when* moment." |
| 7 | 1:35–2:10 | A | Card appears. Pause on **Ingredients**: point the cursor at *~1 tbsp* **guess** · *Dadi said: "thoda sa"*, then at *ek paav → 250 g* (no guess tag). Scroll to **Method**, stop on a yellow callout under a step (**Look for this** / **Dadi says to watch for**) with her quote. | "Here's the card. Every vague amount becomes a best guess, clearly marked, with her original words right beside it. *Ek paav* is a real measure, 250 grams, so that's not a guess. And the cues that actually matter, like *carrots should look glossy before the milk goes in*, stay attached to the step, in her words." |
| 8 | 2:10–2:35 | B | `app/agent.py`: show the `@tool` functions (scroll slowly), then `quantities.py` with the `thoda` row. | "Under the hood: Strands tools with simple, flat arguments, because a small model on a laptop handles those reliably. The model decides what's in the transcript. The quantity guesses come from a kitchen table, *chutki, mutthi, katori, andaaz se*, crossed with ingredient type, so a guess is never a hallucination. And if the small model skips a step, a code check fills it in and the trace says so." |
| 9 | 2:35–2:50 | A | Open **How the agent worked this out** on the card, then scroll to **Family cookbook** showing the saved recipe. | "Every recipe is saved locally as JSON: a family cookbook that outlives the person who carried it. Andaaz Se. Record her this winter." |

**End card (2:50–2:55):** "Andaaz Se · Strands Agents + Ollama · runs 100% locally · github.com/<you>/andaaz-se"

---

## If something goes wrong while recording

- **Mic does nothing / "network" error:** Chrome's speech service needs internet. Skip shot 3 and go straight to the sample (shot 4); the story still works.
- **Agent takes > 4 minutes:** another app is using the CPU. Close it and re-record shot 5–6, or show a saved card from **Family cookbook** for shot 7.
- **A wrong ingredient appears:** fine to keep. Mention "it's a 3B model on a laptop CPU; the transcript is editable and you can re-run." Honesty reads well.

## Checklist for the submission form

- Repo link, with the README's architecture diagram showing where Strands Agents fits
- This video (< 3:00)
- Mention: **AWS open-source tool used: Strands Agents (Python SDK), with its Ollama model provider**
