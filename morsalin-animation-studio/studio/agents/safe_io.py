"""Never overwrite a working file without a backup.

Every agent writes files through these helpers. If the target already exists and its content differs, the old file is
first copied to <project>/backups/<relative path>.<timestamp><ext> (or next to it in a .backups folder), then replaced
atomically (write to a temp file + rename), so a crash never leaves a half-written file.
"""
import hashlib, json, os, shutil, time
from pathlib import Path

KEEP = 10          # backups kept per file


def _digest(path):
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def backup_dir_for(path, root=None):
    path = Path(path).resolve()
    if root:
        root = Path(root).resolve()
        try:
            rel = path.relative_to(root)
            return root / "backups" / rel.parent
        except ValueError:
            pass
    return path.parent / ".backups"


def backup(path, root=None):
    """Copy an existing file to the backups folder. Returns the backup path (or None if nothing to back up)."""
    path = Path(path)
    if not path.exists() or path.is_dir():
        return None
    bdir = backup_dir_for(path, root)
    bdir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    dst = bdir / f"{path.stem}.{stamp}{path.suffix}"
    k = 1
    while dst.exists():
        dst = bdir / f"{path.stem}.{stamp}-{k}{path.suffix}"
        k += 1
    shutil.copy2(path, dst)
    old = sorted(bdir.glob(f"{path.stem}.*{path.suffix}"), key=lambda p: p.stat().st_mtime)
    for p in old[:-KEEP]:
        try:
            p.unlink()
        except OSError:
            pass
    return dst


def _atomic_write(path, data: bytes):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def write_bytes(path, data: bytes, root=None):
    """Write bytes; back up the old file first if it exists and differs. Returns the backup path or None."""
    path = Path(path)
    b = None
    if path.exists():
        if hashlib.sha1(data).hexdigest() == _digest(path):
            return None
        b = backup(path, root)
    _atomic_write(path, data)
    return b


def write_text(path, text, root=None):
    return write_bytes(path, text.encode("utf-8"), root)


def _plain(o):
    """numpy numbers and bools -> plain Python, anything else -> text."""
    return o.item() if hasattr(o, "item") else str(o)


def write_json(path, obj, root=None, indent=1):
    return write_text(path, json.dumps(obj, indent=indent, ensure_ascii=False, default=_plain), root)


def place_file(src, dst, root=None, move=False):
    """Copy (or move) a finished file into place, backing up whatever was there."""
    src, dst = Path(src), Path(dst)
    b = None
    if dst.exists() and dst.resolve() != src.resolve():
        if _digest(dst) == _digest(src):
            if move:
                src.unlink()
            return None
        b = backup(dst, root)
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.name + ".tmp")
    shutil.copy2(src, tmp)
    os.replace(tmp, dst)
    if move:
        src.unlink()
    return b
