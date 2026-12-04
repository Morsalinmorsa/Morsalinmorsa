"""Reusable asset library: characters and environments stored as JSON files under assets/."""
import json, re
from . import ASSETS

KINDS = {"character": ASSETS / "characters", "environment": ASSETS / "environments"}


def slug(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
    return s or "asset"


def list_assets(kind: str) -> list:
    d = KINDS[kind]
    out = []
    for p in sorted(d.glob("*.json")):
        try:
            a = json.loads(p.read_text(encoding="utf-8"))
            a["id"] = p.stem
            out.append(a)
        except Exception:
            pass
    return out


def get_asset(kind: str, asset_id: str) -> dict:
    p = KINDS[kind] / f"{asset_id}.json"
    a = json.loads(p.read_text(encoding="utf-8"))
    a["id"] = asset_id
    return a


def save_asset(kind: str, data: dict) -> str:
    """Save (create or overwrite) an asset; returns its id."""
    data = dict(data)
    aid = data.pop("id", None) or slug(data.get("name", kind))
    KINDS[kind].mkdir(parents=True, exist_ok=True)
    (KINDS[kind] / f"{aid}.json").write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return aid


def delete_asset(kind: str, asset_id: str):
    p = KINDS[kind] / f"{asset_id}.json"
    if p.exists():
        p.unlink()
