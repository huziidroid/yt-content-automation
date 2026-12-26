"""Display-only Roman Hindi. Keep the source transcript for ranking and revision."""

import re
from functools import lru_cache

WORD = re.compile(r"[\u0900-\u0963]+")
COMMON = {
    "है": "hai",
    "हैं": "hain",
    "मैं": "main",
    "मैंने": "maine",
    "मैने": "maine",
    "करने": "karne",
    "कहा": "kaha",
    "पहले": "pehle",
    "मेरे": "mere",
    "गया": "gaya",
    "देख": "dekh",
    "डांस": "dance",
    "डांसर": "dancer",
    "लुक्स": "looks",
    "बिजनेस": "business",
    "इंटरव्यू": "interview",
    "पॉडकास्ट": "podcast",
    "रिजेक्ट": "reject",
    "सेलेक्ट": "select",
    "वीडियो": "video",
    "गेम": "game",
    "गेमिंग": "gaming",
    "टाइम": "time",
    "टीम": "team",
    "में": "mein",
    "नहीं": "nahi",
    "मुझे": "mujhe",
    "वो": "woh",
    "ये": "ye",
    "और": "aur",
    "हूँ": "hoon",
    "था": "tha",
    "की": "ki",
    "क्या": "kya",
    "उनको": "unko",
    "आप": "aap",
    "अपना": "apna",
    "उसने": "usne",
    "शुरू": "shuru",
    "आज": "aaj",
    "अब": "ab",
    "उसके": "uske",
    "फोन": "phone",
    "मीम": "meme",
    "मीम्स": "memes",
    "नेगेटिविटी": "negativity",
    "सीएम": "CM",
    "यहाँ": "yahaan",
    "वहाँ": "wahaan",
    "करूँगा": "karunga",
    "करूँगी": "karungi",
    "चाहूँगा": "chahunga",
    "चाहूँगी": "chahungi",
    "आया": "aaya",
    "साथ": "saath",
    "बात": "baat",
    "नाम": "naam",
    "फिल्म": "film",
    "फ़िल्म": "film",
    "एडिटिंग": "editing",
    "करियर": "career",
    "मैच": "match",
    "चैलेंज": "challenge",
    "क्रिएटर": "creator",
    "यूट्यूब": "YouTube",
    "मुंबई": "Mumbai",
    "कहाँ": "kahaan",
    "क्योंकि": "kyunki",
    "गुजरात": "Gujarat",
}


@lru_cache(8192)
def transliterate(word):
    if word in COMMON:
        return COMMON[word]
    from Foundation import NSMakeRange, NSMutableString

    text = NSMutableString.alloc().initWithString_(word)
    ok, _ = text.applyTransform_reverse_range_updatedRange_(
        "Devanagari-Latin; Latin-ASCII", False, NSMakeRange(0, text.length()), None
    )
    if not ok:
        return word
    value = str(text.description())
    if len(value) > 3 and value.endswith("a") and "क" <= word[-1] <= "ह":
        value = value[:-1]
    return value


def romanize(cues):
    rows = []
    for cue in cues:
        text = WORD.sub(lambda m: transliterate(m.group()), cue["text"]).replace("।", ".")
        if text != cue["text"] and len(text) <= 1024:
            cue = cue | {"text": text, "original": cue.get("original") or cue["text"]}
        rows.append(cue)
    return rows
