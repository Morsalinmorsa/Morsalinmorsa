"""Morsalin Animation Studio: automated 2D-cartoon-in-3D-world animation generator."""
from pathlib import Path

VERSION = "1.0.0"
ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
PROJECTS = ROOT / "projects"
BLENDER_SCRIPT = Path(__file__).resolve().parent / "blender" / "build_scene.py"
