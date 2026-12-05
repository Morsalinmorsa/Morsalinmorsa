"""Base class shared by the 12 production agents.

Each agent has
  * system instructions   studio/agents/kb/<id>/instructions.md  (+ learned amendments in agent_data/<id>/amendments.md)
  * a knowledge base      studio/agents/kb/<id>/knowledge.md
  * a profile             studio/agents/kb/<id>/profile.json: skills, tools, workflows, test projects, learning rules
  * learned parameters    agent_data/<id>/learned.json      (changed automatically by evaluation results)
  * a technique log       agent_data/<id>/techniques.jsonl  (what worked, with its score)
  * an error log          agent_data/<id>/errors.jsonl      (what failed and which recovery fixed it)
  * project memory        projects/<p>/agents/<id>.json     (persistent per-project knowledge, e.g. character locks)
and must implement run(ctx) and evaluate(ctx) -> Score.
"""
import json, time, traceback
from dataclasses import dataclass, field, asdict
from pathlib import Path
from .. import ROOT
from . import safe_io

KB = Path(__file__).resolve().parent / "kb"
AGENT_DATA = ROOT / "agent_data"


@dataclass
class Score:
    agent: str
    score: float                      # 0-100
    metrics: dict = field(default_factory=dict)
    issues: list = field(default_factory=list)
    suggestions: list = field(default_factory=list)

    @property
    def passed(self):
        return self.score >= 70 and not any(i.startswith("FAIL") for i in self.issues)

    def to_dict(self):
        d = asdict(self)
        d["passed"] = self.passed
        return d


def weighted(parts):
    """parts: [(score0-100, weight)] -> weighted mean."""
    tw = sum(w for _, w in parts) or 1
    return round(sum(max(0.0, min(100.0, s)) * w for s, w in parts) / tw, 1)


def band(value, good_lo, good_hi, bad_lo, bad_hi):
    """100 inside [good_lo, good_hi], falling linearly to 0 at bad_lo / bad_hi."""
    if good_lo <= value <= good_hi:
        return 100.0
    if value < good_lo:
        return max(0.0, 100 * (value - bad_lo) / max(1e-9, good_lo - bad_lo))
    return max(0.0, 100 * (bad_hi - value) / max(1e-9, bad_hi - good_hi))


class RecoveryFailed(RuntimeError):
    pass


class Agent:
    id = "agent"
    title = "Agent"

    def __init__(self, log=print):
        self.log_fn = log
        self.dir = KB / self.id
        self.data = AGENT_DATA / self.id
        self.data.mkdir(parents=True, exist_ok=True)
        self.profile = json.loads((self.dir / "profile.json").read_text(encoding="utf-8")) if (self.dir / "profile.json").exists() else {}
        self._learned = None

    # ------------------------------------------------------------------ messages
    def log(self, msg):
        self.log_fn(f"[{self.title}] {msg}")

    # ------------------------------------------------------------------ knowledge
    @property
    def instructions(self):
        base = (self.dir / "instructions.md").read_text(encoding="utf-8") if (self.dir / "instructions.md").exists() else ""
        am = self.data / "amendments.md"
        if am.exists() and am.read_text(encoding="utf-8").strip():
            base += "\n\n## Learned from test results\n" + am.read_text(encoding="utf-8")
        return base

    @property
    def knowledge(self):
        p = self.dir / "knowledge.md"
        return p.read_text(encoding="utf-8") if p.exists() else ""

    # ------------------------------------------------------------------ learned parameters
    @property
    def learned(self):
        if self._learned is None:
            p = self.data / "learned.json"
            self._learned = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
        return self._learned

    def param(self, name, default=None):
        """A tunable value: learned value if evaluation changed it, else the profile default, else `default`."""
        if name in self.learned:
            return self.learned[name]
        return self.profile.get("params", {}).get(name, default)

    def set_param(self, name, value, reason=""):
        self.learned[name] = value
        safe_io.write_json(self.data / "learned.json", self.learned, root=AGENT_DATA)
        self._append_jsonl("changes.jsonl", {"param": name, "value": value, "reason": reason})

    # ------------------------------------------------------------------ logs
    def _append_jsonl(self, name, rec):
        rec = {"time": time.strftime("%Y-%m-%d %H:%M:%S"), **rec}
        with open(self.data / name, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False, default=safe_io._plain) + "\n")

    def record_technique(self, name, params, score, project=""):
        self._append_jsonl("techniques.jsonl", {"technique": name, "params": params, "score": score, "project": project})

    def techniques(self, min_score=0):
        p = self.data / "techniques.jsonl"
        if not p.exists():
            return []
        out = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
        return [t for t in out if t.get("score", 0) >= min_score]

    def best_technique(self, name):
        ts = [t for t in self.techniques() if t["technique"] == name]
        return max(ts, key=lambda t: t["score"]) if ts else None

    # ------------------------------------------------------------------ project memory (persistent per project)
    def memory(self, project):
        p = project.folder / "agents" / f"{self.id}.json"
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}

    def remember(self, project, **kv):
        m = self.memory(project)
        m.update(kv)
        m["_updated"] = time.strftime("%Y-%m-%d %H:%M:%S")
        safe_io.write_json(project.folder / "agents" / f"{self.id}.json", m, root=project.folder)
        return m

    # ------------------------------------------------------------------ error detection + recovery
    def attempt(self, what, fn, recoveries=(), project=None):
        """Run fn(); on an error try each (name, recovery_fn) in order. recovery_fn(exc) must return the result.
        Every failure and the fix that worked is logged, so the next run can start with the working technique."""
        try:
            return fn()
        except Exception as ex:
            err = f"{type(ex).__name__}: {str(ex)[:300]}"
            self.log(f"{what} failed: {err}")
            self._append_jsonl("errors.jsonl", {"what": what, "error": err, "trace": traceback.format_exc()[-1500:]})
            last = ex
            for name, rec in recoveries:
                try:
                    self.log(f"Recovery: {name}")
                    res = rec(last)
                    self._append_jsonl("errors.jsonl", {"what": what, "recovered_by": name})
                    if project is not None:
                        fixes = self.memory(project).get("recoveries", [])
                        self.remember(project, recoveries=fixes + [{"what": what, "error": err, "fix": name}])
                    return res
                except Exception as ex2:
                    last = ex2
                    self.log(f"Recovery '{name}' failed: {type(ex2).__name__}: {str(ex2)[:200]}")
                    self._append_jsonl("errors.jsonl", {"what": what, "recovery": name, "error": f"{type(ex2).__name__}: {str(ex2)[:300]}"})
            raise RecoveryFailed(f"{self.title}: {what} failed and no recovery worked. Last error: {type(last).__name__}: {last}") from last

    # ------------------------------------------------------------------ evaluation + learning
    def run(self, ctx):
        raise NotImplementedError

    def evaluate(self, ctx) -> Score:
        raise NotImplementedError

    def learn(self, sc: Score, project_name=""):
        """Apply the profile's learning rules to an evaluation, then log a technique when the result was good.
        Rule: {"id", "metric", "op": "<"|">", "value", "param", "step", "min", "max", "note"}."""
        changed = []
        for r in self.profile.get("rules", []):
            v = sc.metrics.get(r["metric"])
            if v is None:
                continue
            hit = v < r["value"] if r["op"] == "<" else v > r["value"]
            if not hit:
                continue
            cur = self.param(r["param"], r.get("default"))
            if cur is None:
                continue
            new = round(min(r.get("max", 1e9), max(r.get("min", -1e9), cur + r["step"])), 4)
            if new != cur:
                self.set_param(r["param"], new, f"{r['metric']}={v} {r['op']} {r['value']}")
                changed.append((r["param"], cur, new))
                self._amend(r["id"], r["note"].format(value=v, new=new, old=cur))
        if sc.score >= 85:
            self.record_technique(self.profile.get("technique", self.id), self.current_params(), sc.score, project_name)
        return changed

    def current_params(self):
        return {k: self.param(k) for k in self.profile.get("params", {})}

    def _amend(self, rule_id, text):
        am = self.data / "amendments.md"
        cur = am.read_text(encoding="utf-8") if am.exists() else ""
        tag = f"<!-- rule:{rule_id} -->"
        lines = [l for l in cur.splitlines() if tag not in l]
        lines.append(f"- {text} {tag}")
        safe_io.write_text(am, "\n".join(lines).strip() + "\n", root=AGENT_DATA)

    # ------------------------------------------------------------------ tools
    def tool_status(self):
        from .integrations_status import status_of
        return {t: status_of(t) for t in self.profile.get("tools", [])}
