r"""Make the demo voiceover: dadi (aged hi-IN voice) and a male narrator (en-IN).

Run:  .\.venv\Scripts\python voiceover\make_voices.py
Needs: pip install edge-tts, and ffmpeg on PATH.
"""
import asyncio
import subprocess
from pathlib import Path

import edge_tts

OUT = Path(__file__).parent
DADI = dict(voice="hi-IN-SwaraNeural", rate="-24%", pitch="-12Hz")
NARRATOR = dict(voice="en-IN-PrabhatNeural", rate="+2%", pitch="-4Hz")

# Her words, in Devanagari so the Hindi voice pronounces them right.
# Same content as samples/gajar_ka_halwa.txt.
DADI_LINES = {
    "dadi_full": (
        "हाँ बेटा, सुन। गाजर का हलवा बनाना है ना, तो पहले एक किलो लाल वाली गाजर लेना, "
        "वो Delhi वाली, सर्दी में ही मिलती है। अच्छे से धो के छील लेना और कद्दूकस कर लेना, मोटा वाला साइड से। हाँ।\n"
        "फिर कढ़ाई में थोड़ा सा घी डालना, और गाजर डाल के medium आँच पे भूनते रहना। चलाते रहना, बीच बीच में। "
        "जब तक गाजर का कच्चापन ना चला जाए और वो चमकदार सी ना दिखने लगे, glossy, तब तक। लगभग दस मिनट।\n"
        "फिर दूध डालना, आधा लीटर, full cream वाला। और अब धीमी आँच पे पकने दो, जब तक सारा दूध सूख ना जाए। "
        "हाँ, इसमें टाइम लगता है, आधा घंटा, चलाते रहना नहीं तो नीचे लग जाएगा। "
        "जब कढ़ाई के साइड छोड़ने लगे ना, तब समझ लेना दूध सूख गया।\n"
        "अब चीनी डालो, अंदाज़ से। चीनी डालते ही हलवा फिर से पतला हो जाएगा, घबराना मत, वो पानी छोड़ती है। "
        "फिर से पकाओ जब तक गाढ़ा ना हो जाए।\n"
        "एक पाव खोया है तो हाथ से मसल के डाल देना, स्वाद डबल हो जाता है। और एक चम्मच घी और डाल देना ऊपर से, ख़ुशबू आएगी।\n"
        "इलायची चार पाँच, कूट के डालना। और काजू बादाम किशमिश, मुट्ठी भर, थोड़ा घी में हल्का सा भून के। "
        "बस जब घी किनारों से अलग दिखने लगे, तो समझो हलवा तैयार है। गरम गरम खाना, ऊपर से थोड़ा सा और मेवा।"
    ),
    # Shot 1: her answer when asked for the recipe.
    "dadi_intro": "थोड़ा सा घी डालना… और चीनी? अंदाज़ से।",
    # Shot 2: a short taste of her voice under the opening.
    "dadi_shot2_clip": (
        "हाँ बेटा, सुन। थोड़ा सा घी डालना, और चीनी, अंदाज़ से। "
        "जब तक चमकदार ना दिखे, भूनते रहना।"
    ),
    # Shot 3: play this from the speakers while the page is listening.
    "dadi_shot3_mic": (
        "कढ़ाई में थोड़ा सा घी डालना, और गाजर को भूनते रहना, जब तक चमकदार ना दिखने लगे।"
    ),
}

# Narrator lines, one file per shot of DEMO_SCRIPT.md.
NARRATOR_LINES = {
    "narrator_shot1a": (
        "Every winter my dadi makes gajar ka halwa. Ask her for the recipe, and this is what you get."
    ),
    "narrator_shot1b": "That recipe exists only in her head.",
    "narrator_shot2": (
        "Andaaz Se is for the grandchild who wants to learn it, and for the dadi who should never "
        "have to measure anything. She just talks; it writes a recipe a first-timer can follow."
    ),
    "narrator_shot3": (
        "It listens in Hindi, English or Hinglish, using the browser's built-in speech recognition. "
        "Free, nothing to install."
    ),
    "narrator_shot4": (
        "For the demo I'll use a full transcript: about two minutes of dadi explaining the whole dish, "
        "rambling and all."
    ),
    "narrator_shot5": (
        "Now a Strands agent, AWS's open-source agent SDK, takes over. It's running on this laptop "
        "through Ollama with a small Qwen model. No cloud, no API key."
    ),
    "narrator_shot6": (
        "You can watch it work. This part is sped up. First a quick pantry scan finds every ingredient "
        "in her words. Then the agent calls tools: estimate vague quantity for each vague amount, "
        "record steps to write the method in English, and flag sensory cue for every "
        "you'll-know-it's-ready-when moment."
    ),
    "narrator_shot7": (
        "Here's the card. Every vague amount becomes a best guess, clearly marked, with her original "
        "words right beside it. Ek paav is a real measure, two hundred and fifty grams, so that's not a "
        "guess. And the cues that actually matter, like: carrots should look glossy before the milk "
        "goes in, stay attached to the step, in her words."
    ),
    "narrator_shot8": (
        "Under the hood: Strands tools with simple, flat arguments, because a small model on a laptop "
        "handles those reliably. The quantity guesses come from a kitchen table: chutki, mutthi, katori, "
        "andaaz se, crossed with ingredient type, so a guess is never a hallucination. And if the small "
        "model skips something, a code check fills it in, and the trace says so."
    ),
    "narrator_shot9": (
        "Every recipe is saved locally as JSON: a family cookbook that outlives the person who carried it. "
        "Andaaz Se. Record her this winter."
    ),
}

# Age the voice: a slight tremble, softer highs, a touch of breathiness in tone.
# asetrate lowers pitch and formants together and slows her down a little more
# (an older, heavier voice); vibrato + tremolo give the age quaver.
DADI_FILTER = (
    "asetrate=24000*0.91,aresample=48000,"
    "vibrato=f=5:d=0.22,tremolo=f=4.5:d=0.15,"
    "lowpass=f=5000,highpass=f=110,volume=1.2,alimiter=limit=0.8:level=false"
)
NARRATOR_FILTER = "highpass=f=70,acompressor=threshold=-18dB:ratio=2.5,volume=1.1"


async def speak(text, raw, voice, rate, pitch):
    await edge_tts.Communicate(text, voice, rate=rate, pitch=pitch).save(str(raw))


def finish(raw, out, flt):
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw), "-af", flt,
         "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(out)],
        check=True,
    )
    raw.unlink()


async def main():
    jobs = [(n, t, DADI, DADI_FILTER) for n, t in DADI_LINES.items()]
    jobs += [(n, t, NARRATOR, NARRATOR_FILTER) for n, t in NARRATOR_LINES.items()]
    for name, text, v, flt in jobs:
        raw = OUT / f"{name}.raw.mp3"
        await speak(text, raw, v["voice"], v["rate"], v["pitch"])
        finish(raw, OUT / f"{name}.wav", flt)
        print("made", name)


if __name__ == "__main__":
    asyncio.run(main())
