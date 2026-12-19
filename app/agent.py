"""The Strands agent that turns a rambling spoken recipe into a recipe card.

Flow for one transcript:
  1. pantry.scan (plain code) lists every food word it recognises, with the
     amount words nearest to it, and pre-fills the ingredient list.
  2. The Strands agent reads the transcript and that list, then calls tools:
     add_ingredient / remove_ingredient to correct the list,
     estimate_vague_quantity for each vague amount,
     record_steps for the method in English, flag_sensory_cue for each
     "you'll know it's ready when..." moment.
  3. A code check fills anything the small model skipped, labelled as such.

Tool arguments are deliberately flat (strings, ints, a list of strings): a
3B model on a laptop handles those reliably, nested objects it does not.
Each request gets fresh tools bound to its own draft, so requests never mix.
"""

import os
import re
import time

from strands import Agent, tool
from strands.models.ollama import OllamaModel
from strands.types.exceptions import MaxTokensReachedException

from . import pantry, quantities

MODEL_ID = os.environ.get("ANDAAZ_MODEL", "qwen2.5:3b")
OLLAMA_HOST = os.environ.get("OLLAMA_HOST", "http://localhost:11434")

SYSTEM_PROMPT = """You turn a grandmother's spoken recipe (Hindi, English or Hinglish) into a recipe a first-time cook can follow, written in simple ENGLISH.

You get her words as numbered sentences (CUE marks a sentence where she says how to tell something is ready) and an ingredient list that a pantry scan already recorded. Call tools in this order:
1. Only if the list is wrong: add_ingredient for a real food she mentions that is missing, remove_ingredient for an item that is not an ingredient. Usually skip this.
2. estimate_vague_quantity once, with the names of ALL ingredients marked VAGUE.
3. record_steps once: the dish name and the method translated into English, following her sentences in order, one short action per step. Use the ingredient she names (ghee is not oil). Keep separate stages separate: if she waits for something before the next addition, that is a new step. Keep her "until..." conditions in the step. Only actions she describes.
4. flag_sensory_cue once for EACH CUE sentence: its sentence number and the cue in short simple English.

Kitchen Hindi: daalna/daalo = add; dhona/dho ke = wash; chheelna = peel; kaddukas = grate; kaatna = chop; bhoonna = roast/saute; pakana/pakao = cook; chalate rehna = keep stirring; ubaalna = boil; masalna = crumble by hand; kootna = crush; aanch = heat (dheemi = low, tez = high); sukh jaana = dry up; gaadha = thick; patla = thin; kinare = edges; alag = separate; chamakdaar = glossy; upar se = on top; garam garam = hot; phir = then; jab tak = until.

Example.
Ingredient list: water "ek glass" exact / ginger (adrak) "thodi si" VAGUE / tea leaves "ek chammach" VAGUE / milk (doodh) "aadha cup" exact / sugar (cheeni) "swaad anusaar" VAGUE
Her sentences:
1. Haan beta, sun lo
2. Chai ke liye ek glass paani ubaalo
3. Adrak kootke daalo thodi si, phir chai patti ek chammach
4. [CUE] Jab rang gehra ho jaaye tab doodh daalo aadha cup
5. Cheeni swaad anusaar
Calls:
estimate_vague_quantity(ingredients=["ginger (adrak)", "tea leaves", "sugar (cheeni)"])
record_steps(dish_name="Masala Chai", steps=["Boil one glass of water.", "Crush the ginger and add it.", "Add the tea leaves.", "Boil until the colour turns deep brown.", "Add the milk.", "Add sugar to taste."])
flag_sensory_cue(sentence_number=4, cue="The tea turns a deep brown colour")

Never add an ingredient or step she did not mention. No other reply is needed."""

NOT_FOOD = {"swaad", "taste", "khushboo", "aroma", "kootke", "crushed", "aanch", "heat", "flame",
            "time", "garnish", "kadhai", "pan", "tawa"}


def _clean(text) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip(" .")


def _new_draft() -> dict:
    return {"title": "", "ingredients": [], "steps": [], "cues": [], "trace": []}


def _log(draft: dict, tool_name: str, args: dict, result: str, by: str = "agent") -> None:
    draft["trace"].append({"tool": tool_name, "args": args, "result": result, "by": by, "t": round(time.time(), 2)})


def _key(name: str) -> str:
    return pantry.canon(name) or name.lower().strip()


def _find_ingredient(draft: dict, name: str):
    key = _key(name)
    return next((ing for ing in draft["ingredients"] if _key(ing["name"]) == key), None)


def _mentioned(name: str, transcript_lower: str, heard: set) -> bool:
    """Did she actually say this? Known foods must be in the scan; others need a word in the transcript."""
    display = pantry.canon(name)
    if display:
        return display in heard
    words = [w for w in re.findall(r"[a-zऀ-ॿ]{4,}", name.lower())]
    return any(w in transcript_lower for w in words)


def _overlap(a: str, b: str) -> float:
    """Share of the content words of a that also appear in b."""
    wa = set(re.findall(r"[a-z]{3,}", (a or "").lower())) - {"the", "and", "are", "until", "when"}
    wb = set(re.findall(r"[a-z]{3,}", (b or "").lower()))
    return len(wa & wb) / len(wa) if wa else 0.0


def _set_amount(ing: dict) -> None:
    est = quantities.estimate(ing["name"], ing.get("said", ""))
    ing.update(amount=est["guess"], is_guess=est["is_guess"], confidence=est["confidence"], why=est["why"])


def _apply_estimate(draft: dict, ingredient: str, said: str, by: str) -> str:
    target = _find_ingredient(draft, ingredient)
    if target is None:
        return f"'{ingredient}' is not on the ingredient list. Use add_ingredient first if she mentioned it."
    # Her words as the scan heard them beat whatever the model passed in.
    target["said"] = target.get("said") or said
    _set_amount(target)
    tag = f"(guess, {target['confidence']} confidence)" if target["is_guess"] else "(exact)"
    result = f"{target['name']}: '{target['said'] or 'no amount'}' -> {target['amount']} {tag}. {target['why']}"
    _log(draft, "estimate_vague_quantity", {"ingredient": target["name"], "said": target["said"]}, result, by)
    return result


def build_tools(draft: dict, transcript: str = "", scanned: list | None = None, sentences: list | None = None,
                stop=lambda: None) -> list:
    heard = {i["name"] for i in scanned or []}
    sentences = sentences or []
    lower = transcript.lower()

    @tool
    def add_ingredient(ingredient: str, said: str = "") -> str:
        """Add a food she mentions that is missing from the ingredient list.

        Args:
            ingredient: The food in English, e.g. "tea leaves".
            said: Her amount words copied exactly, e.g. "ek chammach", or "" if she gave none.
        """
        name, said = _clean(ingredient), _clean(said)
        if not name or name.lower() in NOT_FOOD:
            result = f"Skipped '{name}': not an ingredient."
        elif _find_ingredient(draft, name):
            result = f"'{name}' is already on the list."
        elif not _mentioned(name, lower, heard):
            result = f"Skipped '{name}': she never mentions it."
        else:
            if said and said.lower() not in lower:
                said = ""
            ing = {"name": pantry.canon(name) or name, "said": said}
            if not quantities.is_vague(said):
                _set_amount(ing)
            draft["ingredients"].append(ing)
            result = f"Added {ing['name']} ('{said or 'no amount'}')" + ("" if "amount" in ing else ". Amount is VAGUE.")
        _log(draft, "add_ingredient", {"ingredient": name, "said": said}, result)
        return result

    @tool
    def remove_ingredient(ingredient: str) -> str:
        """Remove a list item that is not really an ingredient of this dish.

        Args:
            ingredient: The item to remove, exactly as it appears on the list.
        """
        target = _find_ingredient(draft, _clean(ingredient))
        if target:
            draft["ingredients"].remove(target)
            result = f"Removed {target['name']}."
        else:
            result = f"'{ingredient}' is not on the list."
        _log(draft, "remove_ingredient", {"ingredient": ingredient}, result)
        return result

    @tool
    def estimate_vague_quantity(ingredients: list[str]) -> str:
        """Turn vague spoken amounts (thoda sa, andaaz se, mutthi bhar...) into best-guess measurements
        using Indian home-kitchen conventions. Her words for each ingredient are taken from the list.

        Args:
            ingredients: Names of the ingredients marked VAGUE, as they appear on the list.
        """
        if isinstance(ingredients, str):
            ingredients = [ingredients]
        return "\n".join(_apply_estimate(draft, _clean(name), "", "agent") for name in ingredients)

    @tool
    def record_steps(dish_name: str, steps: list[str]) -> str:
        """Save the dish name and the cooking method as ordered steps in simple English.

        Args:
            dish_name: Name of the dish, e.g. "Gajar ka Halwa".
            steps: The steps in English, in cooking order, one short action each.
        """
        if isinstance(steps, str):
            steps = [steps]
        draft["title"] = _clean(dish_name).title() or draft["title"]
        # Strip any "1." / "Step 2:" numbering the model adds itself.
        cleaned = (_clean(re.sub(r"^\s*(?:step\s*)?\d+\s*[:.)-]\s*", "", str(s or ""), flags=re.I)) for s in steps)
        draft["steps"] = [s for s in cleaned if s]
        numbered = "; ".join(f"{i}. {s}" for i, s in enumerate(draft["steps"], 1))
        result = f"Saved {len(draft['steps'])} steps for {draft['title']}: {numbered}"
        _log(draft, "record_steps", {"dish_name": draft["title"], "count": len(draft["steps"])}, result)
        # The method is the last big piece; finish this batch of calls, then stop.
        # (Cues in the same batch still run; anything left is filled by the code check.)
        stop()
        return result

    @tool
    def flag_sensory_cue(sentence_number: int, cue: str) -> str:
        """Mark one of her readiness cues (how to tell it's ready by look, smell or touch).
        Her exact words and the step are taken from the numbered sentence.

        Args:
            sentence_number: The number of her CUE sentence.
            cue: The cue in short simple English, e.g. "Carrots look glossy and no longer raw".
        """
        k = int(sentence_number or 0)
        used = {c["dadi_said"] for c in draft["cues"]}
        if not (1 <= k <= len(sentences) and sentences[k - 1]["cue"]):
            # Not a CUE sentence: snap to the nearest unused one.
            options = [s for s in sentences if s["cue"] and s["text"] not in used]
            k = min(options, key=lambda s: abs(s["n"] - k))["n"] if options else 0
        said = sentences[k - 1]["text"] if 1 <= k <= len(sentences) else ""
        # Small models sometimes give the wrong number. If her words are English and another
        # CUE sentence clearly matches the cue better, quote that one instead.
        best = max((s for s in sentences if s["cue"]), key=lambda s: _overlap(cue, s["text"]), default=None)
        if best and _overlap(cue, best["text"]) >= 0.4 and _overlap(cue, best["text"]) > _overlap(cue, said) + 0.2:
            said = best["text"]
        if said and any(c["dadi_said"] == said for c in draft["cues"]):
            result = f"Sentence {k} is already marked as a cue."
        else:
            k = next((s["n"] for s in sentences if s["text"] == said), k)
            draft["cues"].append({"sentence": k, "step": 1, "cue": _clean(cue), "dadi_said": said})
            result = f"Cue from sentence {k}: {_clean(cue)}"
        _log(draft, "flag_sensory_cue", {"sentence_number": k, "cue": cue, "dadi_said": said}, result)
        return result

    return [add_ingredient, remove_ingredient, estimate_vague_quantity, record_steps, flag_sensory_cue]


# Hindi cue words -> English words a translated step would use.
CUE_EN = {"chamak": "glossy shiny shine", "glossy": "glossy shiny", "gaadha": "thick thicken thickens",
          "gadha": "thick thicken", "sukh": "dry absorbed reduce reduced evaporate", "alag": "separate separates",
          "kinar": "edges sides", "side": "sides edges", "khushboo": "aroma smell fragrant", "sunehra": "golden",
          "bhoora": "brown", "naram": "soft", "kachcha": "raw soft", "patla": "thin", "bubbl": "bubbles",
          "spots": "spots brown", "sticky": "sticky soft", "soft": "soft", "upar": "top"}


STOP = {"the", "and", "add", "until", "with", "then", "for", "into", "from", "keep", "cook", "stir", "aur",
        "jab", "tak", "toh", "hai", "na", "ke", "se", "mein", "phir", "dena", "lena", "jaaye", "lage", "it", "is"}


def _words(text: str) -> set:
    words = {w.rstrip("s") for w in re.findall(r"[a-z]{3,}", text.lower())}
    words = {w[:-2] + "y" if w.endswith("ie") else w for w in words} - STOP  # "dries" -> "dry"
    return {w[:5] for w in words}  # crude stem: "separated"/"separate", "thickens"/"thick"


def _sign_words(sentence: str) -> set:
    """English words for the signs she describes ("gaadha" -> thick); her own words if she spoke English."""
    lower = sentence.lower()
    signs = set()
    for hint, english in CUE_EN.items():
        if hint in lower:
            signs |= _words(english)
    return signs or _words(sentence)


def _dedupe_steps(draft: dict) -> None:
    """Drop a step whose words all appear in an earlier step (small models repeat themselves)."""
    kept, seen = [], []
    for step in draft["steps"]:
        w = _words(step)
        if w and any(w <= s for s in seen):
            _log(draft, "record_steps", {}, f"Dropped repeated step: '{step}'", "safety-net")
            continue
        kept.append(step)
        seen.append(w)
    draft["steps"] = kept


def _place_cues(steps: list, sentences: list) -> dict:
    """Put each CUE sentence on the step that talks about the same food and the same sign.

    Matching uses English food names (via the pantry) and a small cue glossary, and keeps
    cues in her order. Model-free, so a confused small model cannot misplace her words.
    """
    if not steps:
        return {}
    step_words = [_words(s) for s in steps]
    out, floor = {}, 1
    for s in sentences:
        if not s["cue"]:
            continue
        lower = s["text"].lower()
        keys = set()
        for item in pantry.scan(s["text"]):
            keys |= _words(item["name"])
        for hint, english in CUE_EN.items():
            if hint in lower:
                keys |= _words(english)
        keys |= _words(s["text"])  # English transcripts match directly
        # Highest overlap wins; on a tie, prefer steps after the previous cue (her order), then the earliest.
        score, _, neg_i = max((len(keys & w), i >= floor, -i) for i, w in enumerate(step_words, 1))
        step = -neg_i
        if score == 0:  # nothing matches: place it proportionally
            step = max(floor, min(len(steps), round(s["n"] * len(steps) / max(len(sentences), 1))))
        out[s["n"]] = step
        floor = step
    return out

def _finish(draft: dict, scanned: list, sentences: list) -> dict:
    """Make the card complete even when a small model slipped, and say so in the trace."""
    order = {i["name"]: i["pos"] for i in scanned}
    draft["ingredients"].sort(key=lambda i: order.get(i["name"], 10**9))
    for ing in draft["ingredients"]:
        if "amount" not in ing:
            _apply_estimate(draft, ing["name"], ing.get("said", ""), "safety-net")

    if not draft.get("steps_in_her_words"):
        _dedupe_steps(draft)
    n_steps = len(draft["steps"])
    step_of = _place_cues(draft["steps"], sentences)
    for c in draft["cues"]:
        c["step"] = min(step_of.get(c.get("sentence"), c["step"]), n_steps or 1)
        # The English must describe the sign she named (thick, separate, glossy...). If it does not,
        # the model mixed cues up: keep her words (always right) and drop the English.
        if c["cue"] and not (_words(c["cue"]) & _sign_words(c["dadi_said"])):
            _log(draft, "flag_sensory_cue", {"sentence_number": c.get("sentence")},
                 f"English cue '{c['cue']}' did not match its step; showing her words only", "safety-net")
            c["cue"] = ""
    # Any CUE sentence the agent did not mark: attach it to its step, quoting her words.
    marked = {c["dadi_said"] for c in draft["cues"]}
    for s in sentences:
        if s["cue"] and s["text"] not in marked and step_of.get(s["n"]) and not draft.get("steps_in_her_words"):
            step = min(step_of[s["n"]], n_steps)
            draft["cues"].append({"sentence": s["n"], "step": step, "cue": "", "dadi_said": s["text"]})
            _log(draft, "flag_sensory_cue", {"sentence_number": s["n"]},
                 f"Her cue in sentence {s['n']} attached to step {step}", "safety-net")
    draft["cues"].sort(key=lambda c: c["step"])
    draft["title"] = draft["title"] or "Dadi's Recipe"
    return draft


def make_model() -> OllamaModel:
    # Qwen3 "thinks" out loud by default, which triples the wait on a CPU. Turn it off.
    extra = {"think": False} if MODEL_ID.startswith("qwen3") else None
    return OllamaModel(host=OLLAMA_HOST, model_id=MODEL_ID, temperature=0, max_tokens=1500,
                       keep_alive="30m", options={"num_ctx": 8192}, additional_args=extra)


def warm_up() -> None:
    """Same system prompt and tools as a real run, so Ollama caches that prefix."""
    agent = Agent(model=make_model(), tools=build_tools(_new_draft()), system_prompt=SYSTEM_PROMPT,
                  callback_handler=None)
    agent("No transcript yet. Do not call any tool. Reply with the single word: ready")


def _ingredient_list(draft: dict) -> str:
    lines = []
    for ing in draft["ingredients"]:
        state = "exact" if "amount" in ing else "VAGUE"
        lines.append(f'- {ing["name"]}: "{ing["said"] or "no amount"}" {state}')
    return "\n".join(lines) or "- (empty: add every ingredient she mentions)"


def run(transcript: str, draft: dict | None = None) -> dict:
    """Run the agent on a transcript. Pass a draft to watch its trace fill up live."""
    draft = draft if draft is not None else _new_draft()
    for k, v in _new_draft().items():
        draft.setdefault(k, v)

    scanned = pantry.scan(transcript)
    for item in scanned:
        ing = {"name": item["name"], "said": item["said"]}
        if not quantities.is_vague(item["said"]):
            _set_amount(ing)
        draft["ingredients"].append(ing)
    vague = sum("amount" not in i for i in draft["ingredients"])
    _log(draft, "pantry_scan", {"count": len(scanned), "vague": vague},
         f"Found {len(scanned)} ingredients ({vague} with vague amounts): "
         + ", ".join(f"{i['name']} '{i['said'] or '-'}'" for i in scanned), "code")

    holder: dict = {}
    sentences = pantry.sentences(transcript)
    tools = build_tools(draft, transcript, scanned, sentences,
                        stop=lambda: holder["agent"].cancel(after_current_tools=True))
    agent = Agent(model=make_model(), tools=tools, system_prompt=SYSTEM_PROMPT, callback_handler=None)
    holder["agent"] = agent

    numbered = "\n".join(f"{s['n']}. {'[CUE] ' if s['cue'] else ''}{s['text']}" for s in sentences)
    _ask(agent, draft, f"Ingredient list from the pantry scan:\n{_ingredient_list(draft)}\n\nHer sentences:\n{numbered}")

    # Small models sometimes stop before writing the method; nudge once.
    if not draft["steps"]:
        _log(draft, "nudge", {}, "Agent stopped before calling record_steps; asking it to continue.", "system")
        _ask(agent, draft, "You have not called record_steps yet. Call it now with the dish name and the steps in English.")

    # Last resort: never hand back a card with no method. Show her own sentences, in order.
    if not draft["steps"]:
        draft["steps"] = [s["text"] for s in sentences]
        draft["steps_in_her_words"] = True
        _log(draft, "record_steps", {"dish_name": draft["title"], "count": len(sentences)},
             "The agent did not write the method, so her own sentences are shown in order.", "safety-net")
    return _finish(draft, scanned, sentences)


def _ask(agent: Agent, draft: dict, prompt: str) -> None:
    """Call the agent; if the model runs out of room mid-answer, keep whatever its tools already saved."""
    try:
        agent(prompt)
    except MaxTokensReachedException:
        _log(draft, "nudge", {}, "The model hit its length limit; keeping what it already saved.", "system")
