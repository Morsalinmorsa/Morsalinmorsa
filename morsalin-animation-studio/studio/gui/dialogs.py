"""Character creator and environment builder dialogs (save reusable assets to the library)."""
import json
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QDialog, QFormLayout, QLineEdit, QComboBox, QPushButton, QColorDialog, QSlider, QSpinBox,
                               QDialogButtonBox, QVBoxLayout, QHBoxLayout, QDoubleSpinBox)
from PySide6.QtCore import Qt
from .. import ASSETS
from ..modules.characters import SPECIES, ACCESSORIES, normalize as norm_char
from ..modules.environments import TYPES, TIMES, WEATHER, normalize as norm_env

VOICES = json.loads((ASSETS / "voices.json").read_text(encoding="utf-8"))


class ColorButton(QPushButton):
    def __init__(self, color):
        super().__init__()
        self.set(color)
        self.clicked.connect(self.pick)

    def set(self, color):
        self.color = color
        self.setText(color.upper())
        self.setStyleSheet(f"background:{color}; color:{'#000' if QColor(color).lightness() > 128 else '#fff'}; padding:4px;")

    def pick(self):
        c = QColorDialog.getColor(QColor(self.color), self, "Choose colour")
        if c.isValid():
            self.set(c.name())


def slider(lo, hi, val):
    s = QSlider(Qt.Horizontal)
    s.setRange(lo, hi)
    s.setValue(int(val))
    return s


def voice_combo(engine, lang, current):
    cb = QComboBox()
    for vid, label in VOICES[engine][lang]:
        cb.addItem(label, vid)
    i = cb.findData(current)
    cb.setCurrentIndex(max(0, i))
    return cb


class CharacterDialog(QDialog):
    def __init__(self, parent=None, data=None):
        super().__init__(parent)
        self.setWindowTitle("Character creator")
        c = norm_char(data or {})
        self.aid = (data or {}).get("id")
        f = QFormLayout()
        self.name = QLineEdit(c["name"])
        self.species = QComboBox()
        self.species.addItems(SPECIES)
        self.species.setCurrentText(c["species"])
        self.body, self.belly, self.accent = ColorButton(c["body"]), ColorButton(c["belly"]), ColorButton(c["accent"])
        self.eye = slider(60, 160, c["eye_size"] * 100)
        self.height_ = slider(50, 200, c["height"] * 100)
        self.chubby = slider(70, 150, c["chubby"] * 100)
        self.outline = slider(0, 250, c["outline"] * 100)
        self.acc = QComboBox()
        self.acc.addItems(ACCESSORIES)
        self.acc.setCurrentText(c["accessory"])
        self.acc_col = ColorButton(c["accessory_color"])
        self.v_en = voice_combo("edge", "en", c["voices"]["edge_en"])
        self.v_bn = voice_combo("edge", "bn", c["voices"]["edge_bn"])
        self.v_ko = voice_combo("kokoro", "en", c["voices"]["kokoro"])
        self.pitch = QSpinBox()
        self.pitch.setRange(-40, 40)
        self.pitch.setSuffix(" Hz")
        self.pitch.setValue(int(c["pitch"].replace("Hz", "")))
        self.rate = QSpinBox()
        self.rate.setRange(-30, 30)
        self.rate.setSuffix(" %")
        self.rate.setValue(int(c["rate"].replace("%", "")))
        for label, w in (("Name", self.name), ("Species", self.species), ("Body colour", self.body), ("Belly / muzzle", self.belly),
                         ("Accent (ears, nose)", self.accent), ("Eye size", self.eye), ("Height", self.height_), ("Chubbiness", self.chubby),
                         ("Outline thickness", self.outline), ("Accessory", self.acc), ("Accessory colour", self.acc_col),
                         ("English voice (Edge)", self.v_en), ("Bangla voice (Edge)", self.v_bn), ("Offline voice (Kokoro)", self.v_ko),
                         ("Voice pitch (Edge)", self.pitch), ("Voice speed (Edge)", self.rate)):
            f.addRow(label, w)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addLayout(f)
        lay.addWidget(bb)

    def value(self):
        d = {"name": self.name.text().strip() or "Character", "species": self.species.currentText(), "body": self.body.color,
             "belly": self.belly.color, "accent": self.accent.color, "eye_size": self.eye.value() / 100, "height": self.height_.value() / 100,
             "chubby": self.chubby.value() / 100, "outline": self.outline.value() / 100, "accessory": self.acc.currentText(),
             "accessory_color": self.acc_col.color,
             "voices": {"edge_en": self.v_en.currentData(), "edge_bn": self.v_bn.currentData(), "kokoro": self.v_ko.currentData()},
             "pitch": f"{self.pitch.value():+d}Hz", "rate": f"{self.rate.value():+d}%"}
        if self.aid:
            d["id"] = self.aid
        return d


class EnvironmentDialog(QDialog):
    def __init__(self, parent=None, data=None):
        super().__init__(parent)
        self.setWindowTitle("Environment builder")
        e = norm_env(data or {})
        self.aid = (data or {}).get("id")
        f = QFormLayout()
        self.name = QLineEdit(e["name"])
        self.type = QComboBox()
        self.type.addItems(TYPES)
        self.type.setCurrentText(e["type"])
        self.time = QComboBox()
        self.time.addItems(list(TIMES))
        self.time.setCurrentText(e["time"])
        self.seed = QSpinBox()
        self.seed.setRange(0, 9999)
        self.seed.setValue(int(e["seed"]))
        self.houses, self.trees, self.flowers, self.leaves, self.dust = (QSpinBox() for _ in range(5))
        for w, v, hi in ((self.houses, e["houses"], 20), (self.trees, e["trees"], 40), (self.flowers, e["flowers"], 200),
                         (self.leaves, e["leaves"], 120), (self.dust, e["dust"], 150)):
            w.setRange(0, hi)
            w.setValue(int(v))
        self.path = QComboBox()
        self.path.addItems(["cobble", "dirt", "road", "gravel"])
        self.path.setCurrentText(e["path"])
        self.weather = QComboBox()
        self.weather.addItems(WEATHER)
        self.weather.setCurrentText(e["weather"])
        self.ground = ColorButton(e["ground"])
        self.haze = QDoubleSpinBox()
        self.haze.setRange(0, 1)
        self.haze.setSingleStep(0.05)
        self.haze.setValue(float(e["haze"]))
        for label, w in (("Name", self.name), ("Type", self.type), ("Time of day", self.time), ("Weather", self.weather), ("Layout seed (new arrangement)", self.seed),
                         ("Houses", self.houses), ("Trees", self.trees), ("Flowers", self.flowers), ("Path", self.path),
                         ("Grass colour", self.ground), ("Distance haze", self.haze), ("Falling leaves", self.leaves), ("Dust motes", self.dust)):
            f.addRow(label, w)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addLayout(f)
        lay.addWidget(bb)

    def value(self):
        d = {"name": self.name.text().strip() or "Environment", "type": self.type.currentText(), "time": self.time.currentText(),
             "seed": self.seed.value(), "houses": self.houses.value(), "trees": self.trees.value(), "flowers": self.flowers.value(),
             "path": self.path.currentText(), "ground": self.ground.color, "haze": round(self.haze.value(), 2),
             "leaves": self.leaves.value(), "dust": self.dust.value(), "weather": self.weather.currentText()}
        if self.aid:
            d["id"] = self.aid
        return d
