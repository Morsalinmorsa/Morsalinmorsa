"""Reusable asset library: characters and environments stored as JSON files under assets/."""
import json, re
from . import ASSETS

KINDS = {"character": ASSETS / "characters", "environment": ASSETS / "environments"}


_BN_CONS = {"ক": "k", "খ": "kh", "গ": "g", "ঘ": "gh", "ঙ": "ng", "চ": "ch", "ছ": "chh", "জ": "j", "ঝ": "jh", "ঞ": "n",
            "ট": "t", "ঠ": "th", "ড": "d", "ঢ": "dh", "ণ": "n", "ত": "t", "থ": "th", "দ": "d", "ধ": "dh", "ন": "n",
            "প": "p", "ফ": "ph", "ব": "b", "ভ": "bh", "ম": "m", "য": "j", "র": "r", "ল": "l", "শ": "sh", "ষ": "sh",
            "স": "s", "হ": "h", "\u09dc": "r", "\u09dd": "r", "\u09df": "y", "ৎ": "t", "ং": "ng"}
_BN_VOW = dict(zip("অআইঈউঊঋএঐওঔ", ["o", "a", "i", "i", "u", "u", "ri", "e", "oi", "o", "ou"]))
_BN_SIGN = dict(zip("ািীুূৃেৈোৌ", ["a", "i", "i", "u", "u", "ri", "e", "oi", "o", "ou"]))
_BN_DIGIT = dict(zip("০১২৩৪৫৬৭৮৯", "0123456789"))


def romanize_bn(text: str) -> str:
    """Rough Bangla -> Latin spelling for file and folder names (তারা আর নানু -> tara ar nanu)."""
    import unicodedata
    text = unicodedata.normalize("NFC", text)
    out = []
    for i, ch in enumerate(text):
        nxt = text[i + 1] if i + 1 < len(text) else ""
        if nxt == "়" and ch in "ডঢয":                 # ড় ঢ় য় written as two characters
            ch = {"ড": "\u09dc", "ঢ": "\u09dd", "য": "\u09df"}[ch]
            nxt = text[i + 2] if i + 2 < len(text) else ""
        if ch in _BN_CONS:
            out.append(_BN_CONS[ch])
            if nxt in _BN_CONS and ch not in "ংৎ":       # the short 'o' between two consonants (গল্প -> golp)
                out.append("o")
        elif ch in _BN_VOW:
            out.append(_BN_VOW[ch])
        elif ch in _BN_SIGN:
            out.append(_BN_SIGN[ch])
        elif ch in _BN_DIGIT:
            out.append(_BN_DIGIT[ch])
        elif ch in "্ঁঃ়":
            continue
        else:
            out.append(ch)
    return "".join(out)


def slug(name: str) -> str:
    """Safe ASCII file/folder name. Bangla is spelled in Latin letters, so Bangla titles do not all become 'asset'."""
    s = re.sub(r"[^a-z0-9]+", "_", romanize_bn(name).lower()).strip("_")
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
