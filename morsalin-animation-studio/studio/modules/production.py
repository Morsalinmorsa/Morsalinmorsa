"""Story and emotion engine: the production timeline.

Turns the planned scenes into one structured document (output/production_timeline_<quality>.json) that lists,
for every scene: start and duration, environment, characters on screen, dialogue, emotions and facial
expressions, body movement, camera shot, lighting, sound effects, music cue and transition. It also marks the
story structure (hook, rising conflict, climax, resolution) so every department works from the same plan.
"""
import json

INTENSITY = {"angry": 3, "surprised": 2, "sad": 2, "worried": 1, "determined": 1, "happy": 0, "neutral": 0}
MOVES = {"walk": "walks along the path", "run": "runs", "drop": "trips and drops the basket", "notice": "stops and notices",
         "talk": "talks with hand gestures", "help": "helps pick things up", "jump": "jumps with joy",
         "celebrate": "celebrates", "together": "walk side by side", "idle": "stands"}


def music_cue(scene, mood):
    e = max(INTENSITY.get(scene.get("expr_hero"), 0), INTENSITY.get(scene.get("expr_friend"), 0))
    if "shake" in scene.get("fx", []) or e >= 3:
        return "tense"
    if e == 2:
        return "emotional"
    if scene.get("action") in ("celebrate", "together", "jump"):
        return "uplifting"
    return mood


def story_beats(scenes):
    """Hook, rising conflict, climax, resolution by emotional intensity."""
    n = len(scenes)
    inten = [max(INTENSITY.get(s.get("expr_hero"), 0), INTENSITY.get(s.get("expr_friend"), 0)) +
             (1 if "shake" in s.get("fx", []) else 0) for s in scenes]
    climax = max(range(n), key=lambda i: (inten[i], i)) if n else 0
    beats = []
    for i in range(n):
        if i == 0:
            beats.append("hook")
        elif i == n - 1:
            beats.append("resolution")
        elif i == climax:
            beats.append("climax")
        elif i < climax:
            beats.append("rising")
        else:
            beats.append("falling" if any(inten[j] >= 2 for j in range(i, n)) else "resolution")
    return beats


def build_timeline(project_title, scenes, plan, env_spec, hero, friend, events, mood):
    beats = story_beats(scenes)
    out = []
    for sc, ps, beat in zip(scenes, plan["scenes"], beats):
        t0, t1 = ps["start"], ps["start"] + ps["dur"]
        sfx = sorted({e["kind"] for e in events if t0 <= e["t"] < t1})
        mover = friend["name"] if sc.get("mover") == "friend" else hero["name"]
        on_screen = [mover] if sc.get("solo") else [hero["name"], friend["name"]]
        speaker = {"hero": hero["name"], "friend": friend["name"]}.get(sc.get("role"))
        spec = json.loads(open(ps["spec"], encoding="utf-8").read())
        out.append({
            "scene": sc["id"], "beat": beat, "start": round(t0, 2), "duration": round(ps["dur"], 2),
            "environment": {k: env_spec.get(k) for k in ("name", "type", "time", "weather")},
            "characters": on_screen,
            "dialogue": {"speaker": speaker or "Narrator", "text": sc["text"]},
            "emotions": {hero["name"]: sc.get("expr_hero"), friend["name"]: sc.get("expr_friend")},
            "body": f"{mover} {MOVES.get(sc['action'], sc['action'])}",
            "camera": sc["camera"],
            "lighting": spec.get("lighting") or {"key": "sun"},
            "sfx": sfx,
            "music": music_cue(sc, mood),
            "transition_in": ps.get("transition", "cut"),
            "effects": sc.get("fx", []),
        })
    return {"title": project_title, "total": plan["total"], "fps": plan["fps"], "size": [plan["W"], plan["H"]], "scenes": out}
