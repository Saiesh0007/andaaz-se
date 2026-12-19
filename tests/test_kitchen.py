r"""Checks for the deterministic parts (no model needed).

Run:  .\.venv\Scripts\python -m tests.test_kitchen
"""

from pathlib import Path

from app.pantry import scan, sentences
from app.quantities import estimate, is_vague

SAMPLES = Path(__file__).resolve().parent.parent / "samples"


def check(label, got, want):
    ok = got == want
    print(("PASS " if ok else "FAIL ") + label + ("" if ok else f"   got {got!r}, want {want!r}"))
    return ok


results = [
    # Exact traditional measures are not guesses.
    check("ek kilo", estimate("carrots", "ek kilo")["guess"], "1 kg"),
    check("aadha litre", estimate("milk", "aadha litre")["guess"], "1/2 litre"),
    check("ek paav", estimate("khoya", "ek paav")["guess"], "250 g"),
    check("chaar paanch", estimate("cardamom", "chaar paanch")["guess"], "4-5"),
    check("half a cup", estimate("curd", "half a cup")["guess"], "1/2 cup"),
    check("two cups", estimate("atta", "two cups")["guess"], "2 cups"),
    check("ek kilo not vague", is_vague("ek kilo"), False),
    # Vague amounts depend on what the ingredient is.
    check("thoda sa ghee", estimate("ghee", "thoda sa")["guess"], "~1 tbsp"),
    check("thoda sa salt", estimate("salt (namak)", "thoda sa")["guess"], "~1/4 tsp"),
    check("mutthi bhar raisins", estimate("raisins (kishmish)", "mutthi bhar")["guess"], "~1/4 cup (about 30 g)"),
    check("do katori", estimate("milk", "do katori")["guess"], "~1 1/2 cup (about 360 ml)"),
    check("thoda sa is a guess", estimate("ghee", "thoda sa")["is_guess"], True),
    check("Devanagari thoda sa", estimate("घी", "थोड़ा सा")["guess"], "~1 tbsp"),
]

gajar = {i["name"]: i["said"] for i in scan((SAMPLES / "gajar_ka_halwa.txt").read_text("utf-8"))}
results += [
    check("scan finds khoya", gajar.get("khoya (milk solids)"), "ek paav"),
    check("scan finds sugar", gajar.get("sugar (cheeni)"), "andaaz se"),
    check("shared amount: kaju", gajar.get("cashews (kaju)"), "mutthi bhar"),
    check("shared amount: badam", gajar.get("almonds (badam)"), "mutthi bhar"),
    check("no false 'cream'", "cream (malai)" in gajar, False),
    check("cue sentences", sum(s["cue"] for s in sentences((SAMPLES / "gajar_ka_halwa.txt").read_text("utf-8"))) >= 4, True),
]

thepla = {i["name"]: i["said"] for i in scan((SAMPLES / "methi_thepla_english.txt").read_text("utf-8"))}
results += [
    check("English: methi bunch", thepla.get("fenugreek (methi)"), "one big bunch"),
    check("English: salt to taste", thepla.get("salt (namak)"), "to taste"),
    check("English: oil two spoons", thepla.get("oil"), "two spoons"),
]

print(f"\n{sum(results)}/{len(results)} passed")
raise SystemExit(0 if all(results) else 1)
