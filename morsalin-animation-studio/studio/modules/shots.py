"""Camera director: picks a shot for every scene from the story, the dialogue and the emotions.

Rules (a small film grammar):
* open on an establishing shot (the hook), end on a crane-out;
* dialogue alternates over-the-shoulder shots between the two speakers (shot / reverse shot), with a medium
  shot to start a conversation, and close-ups or a slow dolly-in on emotional peaks (anger, tears, surprise);
* movement gets tracking shots (side for walking, front for running);
* never the same shot twice in a row, and no shot used more than twice in any four scenes.
The choice is deterministic, so a story always gets the same edit.
"""

EMOTIONAL = {"angry", "sad", "surprised", "worried"}
SHOTS = ["establish", "track_side", "track_front", "low_wide", "closeup", "two_shot", "low_hero", "orbit", "crane_out",
         "medium", "ots", "dolly_in"]
BY_ACTION = {"walk": ["track_side", "two_shot", "establish"], "run": ["track_front", "track_side", "low_hero"],
             "drop": ["low_wide", "two_shot"], "notice": ["closeup", "dolly_in", "medium"], "help": ["two_shot", "low_wide"],
             "jump": ["low_hero", "orbit"], "celebrate": ["orbit", "crane_out", "two_shot"],
             "together": ["crane_out", "track_side", "two_shot"], "idle": ["two_shot", "medium", "low_wide"]}


def emotion(scene):
    role = scene.get("role")
    e = scene.get("expr_hero") if role != "friend" else scene.get("expr_friend")
    if "shake" in scene.get("fx", []):
        return "angry" if e not in EMOTIONAL else e
    return e


def _ok(cam, prev, recent):
    return cam != prev and recent.count(cam) < 2


def direct(scenes):
    """Set scene['camera'] for every scene (keeps a camera the user locked with scene['camera_locked'])."""
    n = len(scenes)
    recent = []
    prev = None
    prev_role = None
    for i, sc in enumerate(scenes):
        if sc.get("camera_locked"):
            cam = sc["camera"]
        elif i == 0:
            cam = "establish"
        elif i == n - 1 and n > 2:
            cam = "crane_out" if prev != "crane_out" else "orbit"
        elif sc["action"] == "talk":
            emo = emotion(sc)
            starts = prev_role is None or scenes[i - 1]["action"] != "talk"
            if starts:
                choices = ["medium", "two_shot", "ots"]
            elif emo in EMOTIONAL:
                choices = ["closeup", "dolly_in", "ots", "medium"]
            else:
                choices = ["ots", "medium", "closeup", "two_shot"]
            cam = next((c for c in choices if _ok(c, prev, recent)), choices[0] if choices[0] != prev else choices[1])
        else:
            choices = BY_ACTION.get(sc["action"], ["two_shot"])
            cam = next((c for c in choices if _ok(c, prev, recent)), choices[0] if choices[0] != prev else choices[-1])
        sc["camera"] = cam
        recent = (recent + [cam])[-3:]
        prev = cam
        prev_role = sc.get("role") if sc["action"] == "talk" else None
    return scenes
