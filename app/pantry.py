"""Pantry scan: find every food word in a transcript before the agent reads it.

A 3B model reading two minutes of Hinglish tends to drop items mentioned in
passing ("ek paav khoya hai toh..."). This scan lists every food word it
recognises with the words around it, so the agent has a checklist. It also
finds the nearest amount phrase, which the safety net uses if the agent still
misses an ingredient.
"""

import re

from . import quantities

# Display name -> spoken variants (Hinglish, Devanagari, English).
LEXICON = {
    "carrots (gajar)": ["gajar", "gaajar", "गाजर", "carrot", "carrots"],
    "ghee": ["clarified butter", "desi ghee", "ghee", "घी"],
    "milk (doodh)": ["doodh", "dudh", "दूध", "milk"],
    "sugar (cheeni)": ["cheeni", "chini", "चीनी", "shakkar", "शक्कर", "sugar"],
    "khoya (milk solids)": ["khoya", "khoa", "mawa", "khoye", "खोया", "मावा"],
    "cardamom (elaichi)": ["elaichi", "ilaichi", "इलायची", "cardamom"],
    "cashews (kaju)": ["kaju", "काजू", "cashew", "cashews"],
    "almonds (badam)": ["badam", "baadam", "बादाम", "almond", "almonds"],
    "raisins (kishmish)": ["kishmish", "किशमिश", "raisin", "raisins"],
    "pistachios (pista)": ["pista", "पिस्ता", "pistachio", "pistachios"],
    "dry fruits (mewa)": ["mewa", "meva", "मेवा", "dry fruit", "dry fruits", "dryfruits"],
    "saffron (kesar)": ["kesar", "केसर", "saffron"],
    "jaggery (gud)": ["gud", "gur", "गुड़", "jaggery"],
    "edible gum (gond)": ["gond", "गोंद"],
    "sesame (til)": ["til", "तिल", "sesame"],
    "whole wheat flour (atta)": ["atta", "aata", "आटा"],
    "maize flour (makki ka atta)": ["makki ka atta", "makki ka aata", "मक्की का आटा"],
    "gram flour (besan)": ["besan", "बेसन"],
    "semolina (suji)": ["suji", "sooji", "rava", "सूजी"],
    "mustard greens (sarson)": ["sarson ka saag", "sarson", "सरसों"],
    "spinach (palak)": ["palak", "पालक", "spinach"],
    "fenugreek (methi)": ["methi", "मेथी"],
    "ginger (adrak)": ["adrak", "अदरक", "ginger"],
    "garlic (lehsun)": ["lehsun", "lahsun", "लहसुन", "garlic"],
    "onion (pyaaz)": ["pyaaz", "pyaz", "kanda", "प्याज", "onion", "onions"],
    "tomato (tamatar)": ["tamatar", "टमाटर", "tomato", "tomatoes"],
    "green chilli (hari mirch)": ["hari mirch", "हरी मिर्च", "green chilli", "green chillies"],
    "red chilli powder (lal mirch)": ["lal mirch", "लाल मिर्च", "red chilli"],
    "turmeric (haldi)": ["haldi", "हल्दी", "turmeric"],
    "cumin (jeera)": ["jeera", "zeera", "जीरा", "cumin"],
    "garam masala": ["garam masala", "गरम मसाला"],
    "coriander (dhaniya)": ["dhaniya", "dhania", "धनिया", "coriander"],
    "salt (namak)": ["namak", "नमक", "salt"],
    "oil": ["tel", "तेल", "oil"],
    "butter (makhan)": ["makhan", "makkhan", "मक्खन", "butter"],
    "cream (malai)": ["malai", "मलाई"],
    "paneer": ["paneer", "पनीर"],
    "curd (dahi)": ["dahi", "दही", "curd", "yogurt", "yoghurt"],
    "potato (aloo)": ["aloo", "alu", "आलू", "potato", "potatoes"],
    "moong dal": ["moong dal", "moong", "मूंग"],
    "rice (chawal)": ["chawal", "चावल", "rice"],
    "asafoetida (hing)": ["hing", "हींग"],
    "carom seeds (ajwain)": ["ajwain", "अजवाइन"],
}

_EDGE = r"[\wऀ-ॿ]"
_VARIANTS = sorted(((v, name) for name, vs in LEXICON.items() for v in vs), key=lambda x: -len(x[0]))
_AMOUNT_WORDS = sorted({v for fam in quantities.PHRASES for v in fam["variants"]}
                       | {v for words, _ in quantities.EXACT for v in words}, key=len, reverse=True)
_NUM = "|".join(sorted(map(re.escape, list(quantities.HINDI_NUMBERS) + list(quantities.FRACTIONS)), key=len, reverse=True))
_UNITS = "|".join(sorted(map(re.escape, quantities.UNITS), key=len, reverse=True))
_AMOUNT_RE = re.compile(
    rf"(?<!{_EDGE})(?:(?:\d+(?:[-/]\d+)?|{_NUM})(?:\s+(?:{_NUM}))?(?:\s+a)?\s*(?:{_UNITS})?"
    rf"(?:\s+(?:{'|'.join(map(re.escape, _AMOUNT_WORDS))}))?(?:\s+(?:bhar|sa|si|भर|सा|सी))?"
    rf"|(?:{'|'.join(map(re.escape, _AMOUNT_WORDS))})(?:\s+(?:bhar|sa|si|se|भर|सा|सी|से))?)(?!{_EDGE})", re.I)


def _sentences(text: str):
    start = 0
    for m in re.finditer(r"[.?!।\n]+", text):
        yield start, text[start:m.start()]
        start = m.end()
    yield start, text[start:]


def _gap(a: tuple, b: tuple) -> int:
    """Characters between two spans (0 if touching or overlapping)."""
    return max(0, max(a[0], b[0]) - min(a[1], b[1]))


def _assign_amounts(sentence: str, mentions: list) -> dict:
    """Give each amount phrase to the food word nearest to it (max 45 chars away)."""
    out = {}
    for m in _AMOUNT_RE.finditer(sentence):
        words, span = m.group(0).strip(), (m.start(), m.end())
        if not words or words in ("a", "ek", "one"):
            continue
        dist, owner = min(((_gap(span, s), s) for s in mentions), default=(10**9, None))
        if owner and dist <= 45 and (owner not in out or dist < out[owner][1]):
            out[owner] = (words, dist)
    return {k: v[0] for k, v in out.items()}


def scan(text: str) -> list[dict]:
    """Every food word found: [{name, heard, snippets, said}] in order of first mention."""
    found: dict[str, dict] = {}
    for offset, sentence in _sentences(text):
        taken = []
        lower = sentence.lower()
        for variant, name in _VARIANTS:
            for m in re.finditer(rf"(?<!{_EDGE}){re.escape(variant)}(?!{_EDGE})", lower):
                if any(m.start() < e and s < m.end() for s, e, _ in taken):
                    continue
                taken.append((m.start(), m.end(), name))
                item = found.setdefault(name, {"name": name, "heard": variant, "snippets": [],
                                               "said": "", "pos": offset + m.start()})
                snippet = re.sub(r"\s+", " ", sentence).strip()
                if len(snippet) > 110:
                    a = max(0, m.start() - 50)
                    snippet = "…" + re.sub(r"\s+", " ", sentence[a:a + 100]).strip() + "…"
                if snippet not in item["snippets"] and len(item["snippets"]) < 2:
                    item["snippets"].append(snippet)
        # "kaju badam kishmish, mutthi bhar": a run of food words shares one amount.
        groups = []
        for s, e, name in sorted(taken):
            if groups and re.fullmatch(r"[\s,]*(?:aur|and|or|&)?[\s,]*", lower[groups[-1][1]:s]):
                groups[-1] = (groups[-1][0], e, groups[-1][2] + [name])
            else:
                groups.append((s, e, [name]))
        single = _assign_amounts(lower, [(s, e) for s, e, _ in taken])
        own = {name: single[(s, e)] for s, e, name in taken if (s, e) in single}
        for _, _, names in groups:
            shared = next((own[n] for n in names if n in own), "")
            for name in names:
                if not found[name]["said"]:
                    found[name]["said"] = own.get(name, shared)
    return sorted(found.values(), key=lambda x: x["pos"])


_CUE_RE = re.compile(
    r"jab tak|\bjab\b|\btab tak\b|dikhne lage|dikhe|chhodne lage|chhod de|alag|gaadha|gadha|chamak|"
    r"khushboo|khushbu|sunehra|sunehri|bhoora|halka bhoora|naram|kurkura|sukh|"
    r"जब तक|खुशबू|दिखने|गाढ़ा|सुनहरा|"
    r"\buntil\b|\btill\b|when you see|when (?:it|they)|should look|looks|smell|aroma|bubbles|"
    r"spots|golden|brown|glossy|shiny|sticky|\bsoft\b|crisp|thick|separate", re.I)


def sentences(text: str) -> list[dict]:
    """Her transcript as numbered sentences, each marked if it is a readiness cue.

    One- and two-word filler ("Haan.", "Haan beta, sun.") is dropped.
    """
    out = []
    for _, sentence in _sentences(text):
        s = re.sub(r"\s+", " ", sentence).strip(" ,")
        if len(s.split()) < 3 and not _CUE_RE.search(s):
            continue
        out.append({"n": len(out) + 1, "text": s, "cue": bool(_CUE_RE.search(s))})
    return out


def canon(name: str):
    """Map any spelling of an ingredient to its display name, or None if unknown."""
    lower = (name or "").lower()
    for variant, display in _VARIANTS:
        if re.search(rf"(?<!{_EDGE}){re.escape(variant)}(?!{_EDGE})", lower):
            return display
    return None


def hints(items: list[dict]) -> str:
    lines = [f'- {i["name"]}: "{" / ".join(i["snippets"])}"' for i in items]
    return "\n".join(lines)
