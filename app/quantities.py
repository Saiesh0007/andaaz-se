"""Kitchen knowledge for turning vague Indian home-cooking amounts into best guesses.

Deterministic on purpose: the agent decides *when* an amount is vague and calls
estimate_vague_quantity; this module decides *what* the guess is, so the same
words always give the same answer and nothing is left to model hallucination.
"""

import re

# Ingredient -> category. Keys are matched as substrings of the lowercased name,
# so "desi ghee" hits "ghee". Hindi (roman + Devanagari) and English names.
CATEGORIES = {
    "salt": ["salt", "namak", "नमक"],
    "spice": ["elaichi", "ilaichi", "cardamom", "इलायची", "haldi", "turmeric", "हल्दी",
              "jeera", "cumin", "जीरा", "mirch", "chilli", "chili", "मिर्च", "masala",
              "मसाला", "kesar", "saffron", "केसर", "dalchini", "cinnamon", "laung",
              "clove", "jaiphal", "nutmeg", "saunf", "fennel", "hing", "asafoetida",
              "ajwain", "methi", "rai", "mustard seed", "pepper", "kali mirch"],
    "fat": ["ghee", "घी", "oil", "tel", "तेल", "butter", "makkhan", "makhan", "मक्खन"],
    "sweet": ["sugar", "cheeni", "chini", "चीनी", "shakkar", "शक्कर", "gud", "gur",
              "गुड़", "jaggery", "honey", "shahad", "misri"],
    "liquid": ["milk", "doodh", "dudh", "दूध", "water", "pani", "paani", "पानी",
               "cream", "malai", "मलाई"],
    "nuts": ["kaju", "cashew", "काजू", "badam", "almond", "बादाम", "kishmish",
             "raisin", "किशमिश", "pista", "pistachio", "पिस्ता", "dry fruit",
             "dryfruit", "mewa", "meva", "मेवा", "akhrot", "walnut", "chironji"],
    "dairy_solid": ["khoya", "khoa", "mawa", "खोया", "मावा", "paneer", "पनीर"],
    "flour": ["atta", "aata", "आटा", "besan", "बेसन", "suji", "sooji", "rava",
              "सूजी", "maida", "मैदा", "flour", "rice", "chawal", "चावल"],
}

# Vague phrase families. Each has spoken variants and a guess per category
# ("default" when the category has no specific entry). Confidence says how
# sure a cook would be: low = genuinely depends on taste.
PHRASES = [
    {
        "key": "chutki",
        "variants": ["chutki", "chuttki", "चुटकी", "pinch", "a pinch", "pinches"],
        "meaning": "a pinch (between thumb and two fingers)",
        "guess": {"default": "~1/8 tsp"},
        "confidence": "high",
    },
    {
        "key": "mutthi",
        "variants": ["mutthi", "muthi", "mutthi bhar", "मुट्ठी", "handful", "a handful"],
        "meaning": "a handful",
        "guess": {"default": "~1/2 cup", "nuts": "~1/4 cup (about 30 g)", "flour": "~1/3 cup", "sweet": "~1/4 cup"},
        "confidence": "medium",
    },
    {
        "key": "katori",
        "variants": ["katori", "katoree", "कटोरी", "bowl", "a bowl"],
        "meaning": "one small steel bowl (katori)",
        "guess": {"default": "~3/4 cup (about 180 ml)"},
        "confidence": "medium",
    },
    {
        "key": "glass",
        "variants": ["glass", "gilaas", "गिलास"],
        "meaning": "one drinking glass",
        "guess": {"default": "~1 cup (about 240 ml)"},
        "confidence": "medium",
    },
    {
        "key": "chhota_chammach",
        "variants": ["chhota chammach", "chota chammach", "chhota chamach", "chota chamach",
                     "छोटा चम्मच", "small spoon", "teaspoon"],
        "meaning": "a small spoon",
        "guess": {"default": "~1 tsp"},
        "confidence": "high",
    },
    {
        "key": "chammach",
        "variants": ["bada chammach", "chammach", "chamach", "chamcha", "चम्मच", "spoon", "spoons", "spoonful", "tablespoon", "tablespoons"],
        "meaning": "a household serving spoon",
        "guess": {"default": "~1 tbsp"},
        "confidence": "medium",
    },
    {
        "key": "gaddi",
        "variants": ["gaddi", "gaddii", "judi", "गड्डी", "bunch", "a bunch", "big bunch"],
        "meaning": "one bunch of greens",
        "guess": {"default": "~2 cups chopped (about 100 g)"},
        "confidence": "medium",
    },
    {
        "key": "tukda",
        "variants": ["tukda", "tukdaa", "tukra", "टुकड़ा", "small piece", "piece"],
        "meaning": "a small piece",
        "guess": {"default": "~1 inch piece"},
        "confidence": "medium",
    },
    {
        "key": "bahut",
        "variants": ["bahut saara", "bahut sara", "bahut", "khoob", "khub", "zyada", "jyada",
                     "बहुत", "ज़्यादा", "ज्यादा", "lots", "a lot", "plenty", "generous", "dil khol ke"],
        "meaning": "a generous amount",
        "guess": {"default": "~1/2 cup", "fat": "~4 tbsp", "nuts": "~1/2 cup", "sweet": "~3/4 cup",
                  "spice": "~1 tsp", "salt": "~1 tsp"},
        "confidence": "low",
    },
    {
        "key": "thoda",
        "variants": ["thoda sa", "thodi si", "thoda", "thodi", "thora", "zara sa", "zara",
                     "jara sa", "थोड़ा", "थोड़ी", "थोडा", "ज़रा", "a little", "little bit", "bit of", "some", "a bit"],
        "meaning": "a little",
        "guess": {"default": "~1 tsp", "salt": "~1/4 tsp", "spice": "~1/2 tsp", "fat": "~1 tbsp",
                  "sweet": "~2 tbsp", "liquid": "~1/4 cup", "nuts": "~2 tbsp", "dairy_solid": "~2 tbsp",
                  "flour": "~2 tbsp"},
        "confidence": "medium",
    },
    {
        "key": "andaaz",
        "variants": ["andaaz", "andaz", "andaaze", "अंदाज़", "अंदाज", "swaad anusar", "swad anusar",
                     "swaadanusar", "स्वादानुसार", "स्वाद अनुसार", "to taste", "as per taste",
                     "jitna chahiye", "jitna chahe", "जितना", "as needed", "as required", "eyeball",
                     "by feel", "dekh ke", "dekh kar"],
        "meaning": "by feel / to taste",
        "guess": {"default": "~1 tsp, then taste", "salt": "~1/2 tsp, then taste",
                  "spice": "~1/2 tsp, then taste", "fat": "~2 tbsp, more if dry",
                  "sweet": "~1/2 cup, then taste",
                  "liquid": "~1 cup (add slowly)", "nuts": "~1/4 cup", "dairy_solid": "~1/2 cup",
                  "flour": "~1/2 cup"},
        "confidence": "low",
    },
]

# Traditional measures that sound vague to a first-timer but are exact.
EXACT = [
    (["sawa kilo", "सवा किलो"], "1.25 kg"),
    (["dedh kilo", "डेढ़ किलो"], "1.5 kg"),
    (["aadha kilo", "adha kilo", "आधा किलो"], "500 g"),
    (["paav", "pav", "pao", "पाव"], "250 g"),
    (["chhatank", "छटांक"], "about 60 g"),
]

HINDI_NUMBERS = {"ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5,
                 "chhe": 6, "che": 6, "saat": 7, "aath": 8, "nau": 9, "das": 10,
                 "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पांच": 5, "one": 1, "two": 2, "three": 3}


FRACTIONS = {"aadha": "1/2", "adha": "1/2", "आधा": "1/2", "half": "1/2", "sawa": "1 1/4",
             "dedh": "1 1/2", "डेढ़": "1 1/2", "dhai": "2 1/2", "dhaai": "2 1/2", "ढाई": "2 1/2",
             "paune": "3/4", "पौने": "3/4"}


def category_of(ingredient: str) -> str:
    name = ingredient.lower()
    for cat, words in CATEGORIES.items():
        if any(re.search(rf"(?<![\w\u0900-\u097F]){re.escape(w)}(?:s|es)?(?![\w\u0900-\u097F])", name) for w in words):
            return cat
    return "default"


def _norm(text: str) -> str:
    return " " + re.sub(r"[^\w\u0900-\u097F]+", " ", (text or "").lower()).strip() + " "


def _has(s: str, variants) -> bool:
    return any(f" {v} " in s for v in variants)


def _find_phrase(said: str):
    s = _norm(said)
    for fam in PHRASES:
        if _has(s, fam["variants"]):
            return fam
    return None


def _multiplier(said: str) -> int:
    for word in re.findall(r"[\wऀ-ॿ]+", said.lower()):
        if word in HINDI_NUMBERS:
            return HINDI_NUMBERS[word]
        if word.isdigit():
            return int(word)
    return 1


UNITS = {"kilo": "kg", "kg": "kg", "किलो": "kg", "gram": "g", "gm": "g", "g": "g", "ग्राम": "g",
         "litre": "litre", "liter": "litre", "लीटर": "litre", "ml": "ml", "cup": "cup",
         "cups": "cup", "tsp": "tsp", "tbsp": "tbsp"}

# Countable units: (cups per unit, ml per unit) or a spoon size.
COUNTABLE = {"katori": ("cup", 0.75, 180), "glass": ("cup", 1.0, 240),
             "chammach": ("tbsp", 1, None), "chhota_chammach": ("tsp", 1, None)}


def _fmt(x: float) -> str:
    whole, frac = int(x), x - int(x)
    part = {0.25: "1/4", 0.5: "1/2", 0.75: "3/4"}.get(round(frac * 4) / 4, "")
    if not whole:
        return part or "0"
    return f"{whole} {part}".strip()


def _exact(said: str):
    """'ek kilo' -> '1 kg', 'do cup' -> '2 cup', 'aadha kilo' -> '500 g', else None."""
    s = _norm(said)
    for words, value in EXACT:
        if _has(s, words):
            return value
    tokens = s.split()
    nums = [str(HINDI_NUMBERS[t]) for t in tokens if t in HINDI_NUMBERS]
    if nums and len(nums) == len(tokens):  # "chaar paanch" -> "4-5"
        return "-".join(nums)
    for i, tok in enumerate(tokens):
        if tok in UNITS and i > 0:
            j = i - 1
            while j > 0 and tokens[j] in ("a", "of", "ek"):  # "half a cup", "aadha ek cup"
                j -= 1
            prev = tokens[j]
            n = FRACTIONS.get(prev) or HINDI_NUMBERS.get(prev, prev if prev.isdigit() else None)
            if n is not None:
                unit = UNITS[tok]
                if unit == "cup" and str(n) not in ("1", "1/2", "1/4", "3/4"):
                    unit = "cups"
                return f"{n} {unit}"
    return None


def is_vague(said: str) -> bool:
    """True when a first-timer could not measure this amount as written."""
    s = (said or "").strip().lower()
    if not s:
        return True
    if _exact(s):
        return False
    if _find_phrase(s):
        return True
    # A digit ("2 cup", "500 g", "4-5 elaichi") is measurable.
    return not re.search(r"\d", s)


def estimate(ingredient: str, said: str) -> dict:
    """Best-guess quantity for a spoken amount, with how sure we are."""
    said = (said or "").strip()
    exact = _exact(said)
    if exact:
        return {"guess": exact, "confidence": "high", "is_guess": False,
                "why": f'"{said}" is an exact measure'}
    if not is_vague(said):
        return {"guess": said, "confidence": "high", "is_guess": False,
                "why": "already a measurable amount"}

    cat = category_of(ingredient)
    fam = _find_phrase(said) or next(f for f in PHRASES if f["key"] == "andaaz")
    guess = fam["guess"].get(cat, fam["guess"]["default"])
    n = _multiplier(said)
    if fam["key"] in COUNTABLE and n > 1:
        unit, per, ml = COUNTABLE[fam["key"]]
        guess = f"~{_fmt(n * per)} {unit}" + (f" (about {n * ml} ml)" if ml else "")
    return {
        "guess": guess,
        "confidence": fam["confidence"],
        "is_guess": True,
        "why": f'"{said or "no amount given"}" usually means {fam["meaning"]}'
               + ("" if cat == "default" else f" for {cat.replace('_', ' ')}"),
    }
