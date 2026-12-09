"""Module 1 - Story and script generator.

Two ways in:
  * "script" mode: the user's own text. Each line is narration, or dialogue written as  Name: "words".
  * "idea"   mode: a short idea ("a kitten helps an old bear, teach kindness") is turned into a full
    moral story with a rule-based template writer (offline, no paid AI).
Then every line becomes a scene with an action, expressions, a prop, camera and effect hints chosen from keywords.
"""
import random, re

WPS = {"en": 2.45, "bn": 2.0}       # narration speed (words per second) used for estimates

# keyword -> meaning, English + Bangla stems
KW = {
    "walk": ["walk", "stroll", "went", "go to", "wander", "lived", "হাঁট", "যাচ্ছিল", "থাকত"],
    "run": ["run", "running", "ran", "hurr", "rush", "race", "dash", "দৌড়"],
    "drop": ["trip", "fell", "fall", "drop", "spill", "rolled", "slipp", "পড়ে", "ছড়িয়ে", "হোঁচট"],
    "notice": ["suddenly", "stopped", "saw", "noticed", "heard", "wait", "হঠাৎ", "থেমে", "দেখল"],
    "help": ["help", "picked", "pick up", "gather", "carry", "lift", "collect", "fix", "সাহায্য", "তুলে", "কুড়িয়ে"],
    "jump": ["jump", "leap", "hop", "bounce", "লাফ"],
    "together": ["together", "walked home", "side by side", "একসাথে"],
    "learn": ["learn", "lesson", "always remember", "from that day", "শিখ", "সেদিন থেকে"],
    "happy": ["happy", "smile", "laugh", "thank", "kind", "glad", "bright", "joy", "খুশি", "হাস", "ধন্যবাদ"],
    "sad": ["sad", "cry", "tears", "worried", "oh no", "hurt", "দুঃখ", "কাঁদ", "চিন্তা"],
    "surprised": ["suddenly", "wow", "oh!", "surpris", "everywhere", "হঠাৎ", "অবাক"],
}
PROPS = {
    "apple": ["apple", "আপেল"], "mango": ["mango", "আম"], "orange": ["orange", "কমলা"], "flower": ["flower", "ফুল"],
    "ball": ["ball", "বল"], "book": ["book", "বই"], "box": ["box", "parcel", "gift", "বাক্স", "উপহার"],
}
ACTIONS = ["walk", "run", "drop", "notice", "talk", "help", "jump", "celebrate", "together", "idle"]
CAMERAS = ["establish", "track_side", "track_front", "low_wide", "closeup", "two_shot", "low_hero", "orbit", "crane_out",
           "medium", "ots", "dolly_in"]
FX = ["leaves", "dust", "freeze", "slowmo", "shake", "zoom_punch", "sparkle"]
ACTION_CAMERA = {"walk": "track_side", "run": "track_front", "drop": "low_wide", "notice": "closeup", "talk": "closeup",
                 "help": "two_shot", "jump": "low_hero", "celebrate": "orbit", "together": "crane_out", "idle": "two_shot"}
ACTION_FX = {"walk": ["leaves"], "run": ["leaves", "dust"], "drop": ["dust", "shake", "zoom_punch"], "notice": ["freeze", "zoom_punch"],
             "talk": ["leaves"], "help": ["dust", "slowmo"], "jump": ["dust", "slowmo", "shake"], "celebrate": ["sparkle", "leaves"],
             "together": ["leaves", "sparkle"], "idle": ["leaves"]}


def has(text, key):
    t = text.lower()
    return any(k in t for k in KW[key])


def word_count(text):
    # Bangla vowel signs (া ি ে ...) are not \w in Python, so the whole Bangla block counts as word letters
    return len(re.findall(r"[\w\u0980-\u09FF]+", text))


DIALOGUE = re.compile(r"^\s*([^\s:\"“][^:\"“]{0,30}?)\s*[:：]\s*[\"“']?(.+?)[\"”']?\s*$")


def parse_script(text, names=()):
    """Split the user's text into lines. 'Name: "words"' becomes dialogue for that speaker."""
    lines = []
    for raw in text.replace("\r", "").split("\n"):
        raw = raw.strip()
        if not raw:
            continue
        m = DIALOGUE.match(raw)
        if m and len(m.group(1).split()) <= 3:
            lines.append({"speaker": m.group(1).strip(), "text": m.group(2).strip().strip('"“”')})
            continue
        # long paragraphs: split into sentences so every scene stays short
        parts = re.split(r"(?<=[.!?।])\s+", raw)
        buf = ""
        for p in parts:
            if buf and word_count(buf + " " + p) > 18:
                lines.append({"speaker": None, "text": buf.strip()})
                buf = p
            else:
                buf = (buf + " " + p).strip()
        if buf:
            lines.append({"speaker": None, "text": buf})
    return lines


def match_speaker(speaker, hero, friend):
    """Map a written speaker name to 'hero' / 'friend' (or None for narrator)."""
    if not speaker:
        return None
    s = speaker.lower()
    for role, c in (("hero", hero), ("friend", friend)):
        for n in (c["name"].lower(), (c.get("name_bn") or "").lower()):
            if n and (s == n or s in n or n in s or s.split()[-1] in n.split()):
                return role
    return "friend" if s != "narrator" else None


def detect_prop(text):
    t = text.lower()
    for prop, words in PROPS.items():
        if any(w in t for w in words):
            return prop
    return None


def choose_action(line, i, n, prev):
    t = line["text"]
    if line.get("role"):                         # dialogue
        return "talk"
    if has(t, "learn") or (i == n - 1 and not has(t, "together")):
        return "celebrate" if prev != "celebrate" else "together"
    if has(t, "help"):
        return "help"
    if has(t, "drop"):
        return "drop"
    if has(t, "jump"):
        return "jump"
    if has(t, "together"):
        return "together"
    if has(t, "run"):
        return "run"
    if has(t, "notice"):
        return "notice"
    if has(t, "walk") or i == 0:
        return "walk"
    return "idle"


ANGRY = ("angry", "shout", "never listen", "always late", "always angry", "go away", "fine!", "not true", "রাগ", "চিৎকার")
WORRY = ("worried", "sorry", "afraid", "scared", "why did i", "maybe he", "maybe she", "চিন্তা", "ভয়")


def expressions(action, text, role):
    low = text.lower()
    if role in ("hero", "friend") and any(w in low for w in ("do not be sad", "don't be sad", "do not worry", "don't worry", "মন খারাপ কোরো না")):
        # comforting someone: the speaker is warm and steady, the listener is still sad
        return ("determined", "sad") if role == "hero" else ("sad", "determined")
    if role in ("hero", "friend") and any(w in low for w in WORRY) and "love" not in low:
        return ("worried", "neutral") if role == "hero" else ("neutral", "worried")
    if role in ("hero", "friend") and any(w in low for w in ANGRY):
        # the speaker is angry, the listener is hurt
        return ("angry", "sad") if role == "hero" else ("sad", "angry")
    if has(text, "sad"):
        hero, friend = ("sad", "sad")
    elif has(text, "surprised") or action in ("drop", "notice"):
        hero, friend = ("surprised", "sad" if action == "drop" else "surprised")
    elif has(text, "happy") or action in ("celebrate", "together", "jump"):
        hero, friend = ("happy", "happy")
    else:
        hero, friend = ("happy", "neutral")
    if action == "help":
        friend = "happy"
    return hero, friend


def build_scenes(lines, hero, friend, language="en"):
    """Turn script lines into scene dicts (one scene per line)."""
    out, prev, prop = [], None, None
    for ln in lines:
        ln["role"] = match_speaker(ln.get("speaker"), hero, friend)
        prop = prop or detect_prop(ln["text"])
    prop = prop or "apple"
    n = len(lines)
    for i, ln in enumerate(lines):
        a = choose_action(ln, i, n, prev)
        eh, ef = expressions(a, ln["text"], ln["role"])
        cam = ACTION_CAMERA[a]
        if i == 0:
            cam = "establish"
        fx = list(ACTION_FX[a])
        if a == "talk" and has(ln["text"], "help"):
            fx.append("zoom_punch")
        out.append({
            "id": i + 1, "text": ln["text"], "speaker": ln.get("speaker"), "role": ln["role"],
            "action": a, "expr_hero": eh, "expr_friend": ef, "camera": cam, "fx": fx, "prop": prop,
            "est": round(max(2.2, word_count(ln["text"]) / WPS.get(language, 2.4) + 0.8), 2),
        })
        prev = a
    from . import shots
    return shots.direct(out)


# --------------------------------------------------------------------------------------- idea -> story
LESSONS = {
    "en": {
        "kind": ["helping others makes every day brighter", "a little kindness can make a big smile",
                 "kind hearts make the best friends"],
        "share": ["sharing makes happiness grow", "when we share, everyone wins"],
        "honest": ["telling the truth always feels right", "honesty makes friends trust you"],
        "patient": ["being patient makes hard things easier", "slow and kind is better than fast and rude"],
    },
    "bn": {
        "kind": ["অন্যকে সাহায্য করলে প্রতিটি দিন আরও সুন্দর হয়", "একটু দয়া অনেক বড় হাসি এনে দেয়"],
        "share": ["ভাগ করে নিলে আনন্দ বাড়ে"],
        "honest": ["সত্যি বললে সবাই বিশ্বাস করে"],
        "patient": ["ধৈর্য ধরলে কঠিন কাজও সহজ হয়"],
    },
}
GOAL_SHORT_BN = {"গ্রামের মেলায়": "মেলা", "বড় বাজারে": "বাজার", "ফুলের উৎসবে": "উৎসব"}
NOUN_BN = {"girl": "মেয়ে", "boy": "ছেলে", "grandpa": "দাদু", "grandma": "নানু", "child": "শিশু", "woman": "মহিলা", "man": "লোক"}
SPECIES = {"en": {"human": "child", "cat": "kitten", "bunny": "bunny", "bear": "bear cub", "pup": "puppy", "fox": "fox"},
           "bn": {"human": "শিশু", "cat": "বিড়ালছানা", "bunny": "খরগোশ", "bear": "ভালুকছানা", "pup": "কুকুরছানা", "fox": "শিয়ালছানা"}}
ITEMS = {"en": {"apple": "apples", "mango": "mangoes", "orange": "oranges", "flower": "flowers", "ball": "balls", "book": "books", "box": "boxes"},
         "bn": {"apple": "আপেল", "mango": "আম", "orange": "কমলা", "flower": "ফুল", "ball": "বল", "book": "বই", "box": "বাক্স"}}


def lesson_kind(idea):
    t = idea.lower()
    for k, words in (("share", ["shar", "ভাগ"]), ("honest", ["honest", "truth", "সত্য"]), ("patient", ["patien", "ধৈর্য"])):
        if any(w in t for w in words):
            return k
    return "kind"


def write_story(idea, hero, friend, env, duration=30, language="en", seed=7):
    """Rule-based moral story writer. Returns script text (narration lines + Name: "dialogue" lines)."""
    rng = random.Random(f"{seed}-{idea}")
    lang = "bn" if language == "bn" else "en"
    item = detect_prop(idea) or rng.choice(["apple", "mango", "orange", "flower", "ball"])
    items = ITEMS[lang][item]
    lesson = rng.choice(LESSONS[lang][lesson_kind(idea)])
    H, Fr = hero["name"], friend["name"]
    if lang == "bn":       # Bangla stories use the Bangla spelling of the names when the character has one
        H, Fr = hero.get("name_bn") or H, friend.get("name_bn") or Fr
    sp = SPECIES[lang].get(hero.get("species"), SPECIES[lang]["cat"])
    if hero.get("species") == "human" and hero.get("noun"):
        sp = hero["noun"] if lang == "en" else NOUN_BN.get(hero["noun"], sp)
    place = env.get("name", "village")
    if lang == "en":
        adj = rng.choice(["cheerful", "curious", "little", "brave"])
        goal = rng.choice(["the village fair", "the big market", "the flower festival", "the music show"])
        lines = [
            f"In {place.lower() if place.lower().startswith('the') else 'a ' + place.lower()}, lived a {adj} {sp} named {H}.",
            f"One morning, {H} was running to {goal}.",
            f"Suddenly, {Fr} tripped, and the {items} rolled everywhere!",
            f"{H} stopped. {goal[0].upper() + goal[1:]} could wait.",
            f'{H}: "Don\'t worry, {Fr}! I will help you!"',
            f"{H} picked up every one, and jumped to catch the last one.",
            f'{Fr}: "Thank you, {H}. You have a kind heart."',
            f"{H} learned that {lesson}.",
        ]
        extra = [f"Then {H} and {Fr} walked to {goal} together.", f'{H}: "Helping you was the best part of my day!"',
                 f"Everyone in the village smiled at the two happy friends."]
    else:
        goal = rng.choice(["গ্রামের মেলায়", "বড় বাজারে", "ফুলের উৎসবে"])
        lines = [
            f"{env.get('name_bn') or 'ছোট্ট এক'} গ্রামে থাকত {H} নামের এক হাসিখুশি {sp}।",
            f"এক সকালে {H} দৌড়ে যাচ্ছিল {goal}।",
            f"হঠাৎ {Fr} হোঁচট খেলেন, আর সব {items} চারদিকে ছড়িয়ে পড়ল!",
            f"{H} থেমে গেল। {GOAL_SHORT_BN.get(goal, 'মেলা')} একটু পরে হলেও চলবে।",
            f'{H}: "চিন্তা করবেন না, {Fr}! আমি সাহায্য করছি!"',
            f"{H} সব {items} কুড়িয়ে তুলল, আর লাফ দিয়ে শেষটাও ধরল।",
            f'{Fr}: "ধন্যবাদ, {H}। তোমার মনটা খুব ভালো।"',
            f"{H} শিখল, {lesson}।",
        ]
        extra = [f"তারপর {H} আর {Fr} একসাথে {goal} গেল।", f"গ্রামের সবাই দুই বন্ধুকে দেখে হাসল।"]
    # fit the target duration
    words = lambda ls: sum(word_count(l) for l in ls) / WPS[lang] + 1.3 * len(ls)
    if duration <= 20:
        lines = [lines[i] for i in (0, 2, 4, 5, 7)]
    for e in extra:
        if words(lines) + word_count(e) / WPS[lang] + 1.3 < duration:
            lines.insert(len(lines) - 1, e)
    return "\n".join(lines)


def estimate_seconds(scenes):
    return sum(s["est"] for s in scenes)
