"""Challenge 2 (mixed-language / Hinglish): language detection + code-level normalisation.
Romanised Hindi words are mapped to English *hints* before the LLM call. Names, IDs and numbers are
untouched. The original text is always kept and passed alongside the hint."""
import re

from .llm import count_tokens

PHRASES = {
    "ke liye": "for", "kar do": "", "kar dijiye": "", "sabse pehle": "earliest",
    "baal kaatna": "haircut", "baal katwana": "haircut", "nakhoon kaatna": "nail trim",
    "nakhun kaatna": "nail trim", "poora grooming": "full groom", "full grooming": "full groom",
    "parso": "day after tomorrow", "kya yaad hai": "what do you remember",
    "mere baare mein": "about me",
}
WORDS = {
    "kal": "tomorrow", "aaj": "today", "subah": "morning", "shaam": "evening", "dopahar": "afternoon",
    "mujhe": "I", "mera": "my", "meri": "my", "mere": "my", "chahiye": "need", "aur": "and",
    "bhi": "also", "kya": "what", "batao": "tell", "bataiye": "tell", "dikhao": "show",
    "dikhaiye": "show", "kitna": "how much", "kitne": "how much", "kaunse": "which", "kaun": "which",
    "mein": "in", "se": "from", "nahlana": "bath", "nahlane": "bath", "nahlao": "bath",
    "nahana": "bath", "nakhoon": "nail trim", "nakhun": "nail trim", "shanivar": "saturday",
    "ravivar": "sunday", "somvar": "monday", "mangalvar": "tuesday", "budhvar": "wednesday",
    "guruvar": "thursday", "shukravar": "friday", "ek": "one", "radd": "cancel", "yaad": "remember",
    "bhool": "forget", "jao": "", "bhoolna": "forget", "pasand": "prefer",
    # fillers dropped (no semantic value for extraction, fewer tokens):
    "ko": "", "hai": "", "hain": "", "ka": "", "ki": "", "ke": "", "karni": "", "karna": "",
    "karo": "", "karein": "", "wale": "", "wala": "", "wali": "", "pe": "", "par": "", "ho": "",
    "hoga": "", "toh": "", "na": "", "dena": "",
}
HINDI_LEX = set(WORDS) | {w for p in PHRASES for w in p.split()} | {
    "haan", "ha", "nahi", "nahin", "theek", "achha", "accha", "kab", "kaise", "kyun", "lekin",
    "abhi", "baje", "mat", "dijiye", "namaste", "dhanyavaad", "shukriya", "bas", "jaldi"}
# 'do', 'ho', 'na', 'par', 'pe' etc. also exist in English; they are excluded from detection:
AMBIGUOUS = {"do", "ho", "na", "par", "se", "mein", "bas", "ek", "pe"}


def detect(text):
    """Returns ('en'|'hi-en'|'hi', hindi_ratio). Devanagari script => 'hi'."""
    if re.search(r"[\u0900-\u097F]", text):
        return "hi", 1.0
    toks = re.findall(r"[A-Za-z']+", text.lower())
    if not toks:
        return "en", 0.0
    hits = sum(1 for t in toks if t in HINDI_LEX and t not in AMBIGUOUS)
    ratio = hits / len(toks)
    return ("en" if hits == 0 else "hi-en" if ratio < 0.8 else "hi"), round(ratio, 3)


def _fix_times(text):
    """'subah 9 baje' -> '9 am', '2 baje' -> '2 pm' (shop opens 9, so 1-8 default to pm)."""
    low = text.lower()
    ctx_am = "subah" in low
    ctx_pm = any(w in low for w in ("shaam", "raat", "dopahar"))

    def repl(m):
        h = int(m.group(1))
        if ctx_am:
            ap = "am"
        elif ctx_pm:
            ap = "pm"
        else:
            ap = "pm" if (h <= 8 or h == 12) else "am"
        return f"{h} {ap}"
    out = re.sub(r"(\d{1,2})\s*baje", repl, text, flags=re.I)
    if "baje" in low:                       # context words consumed by the time
        out = re.sub(r"\b(subah|shaam|raat|dopahar)\b", "", out, flags=re.I)
    return out


def normalize(text):
    out = _fix_times(text)
    for p, e in PHRASES.items():
        out = re.sub(rf"\b{p}\b", e, out, flags=re.I)
    out = re.sub(r"[A-Za-z']+", lambda m: WORDS.get(m.group(0).lower(), m.group(0))
                 if m.group(0).lower() in WORDS else m.group(0), out)
    return re.sub(r"\s+", " ", out).strip(" ?!.")


def token_cost(text):
    return count_tokens(text)


YES = {"yes", "y", "yeah", "yep", "ok", "okay", "sure", "confirm", "confirmed", "go ahead", "please do",
       "haan", "ha", "haa", "han", "theek hai", "thik hai", "kar do", "karo", "ji haan", "ji"}
NO = {"no", "n", "nope", "nahi", "nahin", "mat karo", "cancel that", "stop", "rehne do", "ji nahi"}


def yes_no(text):
    t = re.sub(r"[^\w\s]", "", text.lower()).strip()
    if t in YES:
        return "yes"
    if t in NO:
        return "no"
    return None
