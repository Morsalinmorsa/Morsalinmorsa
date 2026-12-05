"""Script Writer: idea or script -> scenes (English / Bangla), fitted to the speech rate."""
import re
from ..modules import story
from .base import Agent, Score, band, weighted

BN = re.compile(r"[ঀ-৿]")
LATIN = re.compile(r"[A-Za-z]")
LESSON_WORDS = ["learned", "lesson", "kind", "help", "honest", "share", "patien", "sorry", "together", "শিখ", "শিক্ষা", "দয়া",
                "সাহায্য", "সত্য", "ভাগ", "ধৈর্য", "একসাথে"]


def split_line(line, max_words):
    """Split a long narration line at a sentence end or comma near the middle. Dialogue keeps its speaker."""
    m = story.DIALOGUE.match(line)
    speaker, text = (m.group(1), m.group(2)) if m else (None, line)
    if story.word_count(text) <= max_words:
        return [line]
    words = text.split()
    best, best_d = None, 1e9
    for i in range(3, len(words) - 2):
        if re.search(r"[,.!?;।]$", words[i - 1]):
            d = abs(i - len(words) / 2)
            if d < best_d:
                best, best_d = i, d
    cut = best or len(words) // 2
    parts = [" ".join(words[:cut]), " ".join(words[cut:])]
    parts = [p[0].upper() + p[1:] if p and p[0].islower() else p for p in parts]
    if speaker:
        parts = [f'{speaker}: "{p.strip(chr(34))}"' for p in parts]
    out = []
    for p in parts:
        out += split_line(p, max_words)
    return out


class ScriptWriter(Agent):
    id = "script_writer"
    title = "Script Writer"

    @staticmethod
    def fit(lines, duration, language, slack=1.1):
        """Drop optional lines until the story can be spoken in the duration (min 3 lines: problem/help, dialogue, lesson).
        Plain narration goes first (longest first); the problem line, the first dialogue line and the lesson line are kept longest."""
        wps = story.WPS.get(language, 2.4)
        need = lambda ls: sum(story.word_count(l) for l in ls) / wps + 0.75 * len(ls) + 2.4
        lines = list(lines)
        while len(lines) > 3 and need(lines) > duration * slack:
            first_dialogue = next((i for i, l in enumerate(lines) if story.DIALOGUE.match(l)), -1)
            cand = [i for i in range(len(lines) - 1) if i != first_dialogue]
            # drop first: plain narration, then the problem line ("tripped", "fell"...), then other dialogue; longest first
            cand.sort(key=lambda i: (bool(story.DIALOGUE.match(lines[i])), story.has(lines[i], "drop"), -story.word_count(lines[i])))
            lines.pop(cand[0])
        return lines

    def write(self, text, mode, hero, friend, env, duration, language, seed):
        if mode == "idea" or not text.strip():
            text = story.write_story(text or "a kind child helps a friend", hero, friend, env, duration, language, seed)
            text = "\n".join(self.fit([l for l in text.splitlines() if l.strip()], duration, language, float(self.param("fit_slack", 1.1))))
        if self.param("split_long_lines", True):
            maxw = int(self.param("max_words_per_scene", 18))
            lines = []
            for ln in text.splitlines():
                if ln.strip():
                    lines += split_line(ln.strip(), maxw)
            text = "\n".join(lines)
        return text

    def run(self, ctx):
        p = ctx.project
        p.refresh_assets()
        hero, friend, env = p.asset("hero"), p.asset("friend"), p.asset("environment")
        mode = p["story_mode"]
        src = p["story_text"]

        def main():
            text = self.write(src, mode, hero, friend, env, int(p["duration"]), p["language"], p["seed"])
            lines = story.parse_script(text, (hero["name"], friend["name"]))
            if not lines:
                raise ValueError("The script has no lines.")
            return text, lines

        def from_idea(_):   # the given script could not be used: write one from it as an idea
            text = self.write(src, "idea", hero, friend, env, int(p["duration"]), p["language"], p["seed"])
            return text, story.parse_script(text, (hero["name"], friend["name"]))

        text, lines = self.attempt("write script", main, [("write a story from the text as an idea", from_idea)], project=p)
        p["script"] = text
        p["scenes"] = story.build_scenes(lines, hero, friend, p["language"])
        p.save()
        self.remember(p, script=text, scene_count=len(p["scenes"]))
        ctx.data["scenes"] = p["scenes"]
        return p["scenes"]

    def evaluate(self, ctx):
        p = ctx.project
        scenes = p["scenes"]
        lang = p["language"]
        dur = float(p["duration"])
        words = sum(story.word_count(s["text"]) for s in scenes)
        wps = words / max(1.0, dur - 0.75 * len(scenes) - 2.4)          # speaking time = length minus pauses per line and end card
        maxw = max((story.word_count(s["text"]) for s in scenes), default=0)
        est = story.estimate_seconds(scenes)
        has_dialogue = any(s.get("speaker") for s in scenes)
        lesson = any(w in scenes[-1]["text"].lower() for w in LESSON_WORDS) if scenes else False
        if lang == "bn":
            txt = " ".join(s["text"] for s in scenes)
            for n in (p.asset("hero")["name"], p.asset("friend")["name"]):
                txt = txt.replace(n, "")
            bn, la = len(BN.findall(txt)), len(LATIN.findall(txt))
            purity = bn / max(1, bn + la)
        else:
            purity = 1.0
        m = {"scenes": len(scenes), "words": words, "words_per_second": round(wps, 2), "max_words_line": maxw,
             "est_seconds": round(est, 1), "target_seconds": dur, "lesson": lesson, "dialogue": has_dialogue, "language_purity": round(purity, 3)}
        if p["story_mode"] == "idea":       # only stories the agent wrote itself teach it to fit tighter; a user's script is not cut
            m["idea_words_per_second"] = m["words_per_second"]
        issues, sug = [], []
        if wps > 2.9:
            issues.append(f"Too many words for {dur:.0f}s ({wps:.2f} words/s)")
            sug.append("Shorten lines or raise the duration.")
        if maxw > int(self.param("max_words_per_scene", 18)):
            issues.append(f"A line has {maxw} words")
        if not lesson:
            issues.append("The last scene does not state the lesson")
            sug.append("End with one sentence that says the lesson.")
        if not has_dialogue:
            issues.append("No dialogue lines")
            sug.append('Add at least one line like Name: "...".')
        if purity < 0.95:
            issues.append(f"Mixed languages in a Bangla script ({purity:.0%} Bangla letters)")
        s = weighted([(band(wps, 1.2, 2.7, 0.4, 3.6), 3), (band(est, dur * 0.6, dur * 1.15, dur * 0.3, dur * 1.6), 2),
                      (100 if lesson else 40, 2), (100 if has_dialogue else 60, 1), (purity * 100, 2),
                      (band(maxw, 3, int(self.param("max_words_per_scene", 18)), 0, 30), 1)])
        return Score(self.id, s, m, issues, sug)
