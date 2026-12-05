"""Main window of Morsalin Animation Studio."""
import json, os, platform, shutil, subprocess
from pathlib import Path
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QAction, QPixmap
from PySide6.QtWidgets import (QMainWindow, QWidget, QTabWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QLineEdit, QPlainTextEdit,
                               QComboBox, QPushButton, QTableWidget, QTableWidgetItem, QLabel, QProgressBar, QFileDialog,
                               QMessageBox, QSpinBox, QDoubleSpinBox, QCheckBox, QSlider, QSplitter, QScrollArea, QHeaderView, QGroupBox)
from .. import ROOT, ASSETS, PROJECTS, VERSION
from ..project import Project, QUALITY
from ..pipeline import Pipeline, character_preview
from ..assets import list_assets, get_asset, save_asset, delete_asset
from ..modules import story as story_mod
from ..modules.render import frames_done
from ..tools import find_blender
from .worker import Worker
from .dialogs import CharacterDialog, EnvironmentDialog, VOICES

DURATIONS = [15, 20, 30, 45, 60, 90]
MOODS = ["happy", "gentle", "adventure", "emotional", "none"]


def open_folder(path):
    path = str(path)
    if platform.system() == "Windows":
        os.startfile(path)
    elif platform.system() == "Darwin":
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"Morsalin Animation Studio {VERSION}")
        self.resize(1280, 860)
        self.project = Project()
        self.worker = None
        self.last_quality = None
        self.last_mp4 = None
        self._build_menu()
        tabs = QTabWidget()
        tabs.addTab(self._story_tab(), "1  Story && Scenes")
        tabs.addTab(self._cast_tab(), "2  Characters && World")
        tabs.addTab(self._render_tab(), "3  Preview, Render && Export")
        tabs.addTab(self._system_tab(), "System check")
        self.tabs = tabs
        self.setCentralWidget(tabs)
        self.populate()
        self.statusBar().showMessage("Ready. Write a story, press 'Generate scenes', then Preview or Render.")

    # ------------------------------------------------------------------ menus
    def _build_menu(self):
        m = self.menuBar().addMenu("&File")
        for text, fn, key in (("&New project", self.new_project, "Ctrl+N"), ("&Open project...", self.open_project, "Ctrl+O"),
                              ("&Save project", self.save_project, "Ctrl+S"), ("Save project &as...", self.save_as, "Ctrl+Shift+S"),
                              ("Open project folder", lambda: open_folder(self.project.folder), None), ("&Quit", self.close, "Ctrl+Q")):
            a = QAction(text, self)
            if key:
                a.setShortcut(key)
            a.triggered.connect(fn)
            m.addAction(a)
        h = self.menuBar().addMenu("&Help")
        a = QAction("Open README", self)
        a.triggered.connect(lambda: open_folder(ROOT / "README.md"))
        h.addAction(a)

    # ------------------------------------------------------------------ tab 1: story
    def _story_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        top = QHBoxLayout()
        form = QFormLayout()
        self.title = QLineEdit()
        self.mode = QComboBox()
        self.mode.addItem("Use my text as the script", "script")
        self.mode.addItem("Write a story from my idea", "idea")
        self.lang = QComboBox()
        self.lang.addItem("English", "en")
        self.lang.addItem("Bangla (বাংলা)", "bn")
        self.duration = QComboBox()
        for d in DURATIONS:
            self.duration.addItem(f"{d} seconds", d)
        self.engine_v = QComboBox()
        self.engine_v.addItem("Auto (Edge online, then Piper / Kokoro offline)", "auto")
        self.engine_v.addItem("Edge TTS (free, online, English + Bangla)", "edge")
        self.engine_v.addItem("Piper (free, offline, English + Bangla)", "piper")
        self.engine_v.addItem("Kokoro (offline, English)", "kokoro")
        self.narrator = QComboBox()
        self.lang.currentIndexChanged.connect(self.fill_voices)
        self.engine_v.currentIndexChanged.connect(self.fill_voices)
        self.music = QComboBox()
        self.music_btn = QPushButton("Add my music file...")
        self.music_btn.clicked.connect(self.add_music)
        mrow = QHBoxLayout()
        mrow.addWidget(self.music, 1)
        mrow.addWidget(self.music_btn)
        self.music_vol = QSlider(Qt.Horizontal)
        self.music_vol.setRange(0, 100)
        self.subs = QCheckBox("Animated subtitles (white + yellow, black outline)")
        self.credit = QLineEdit()
        self.channel = QLineEdit()
        self.channel.setPlaceholderText("Shown on the end card, e.g. Golpo Gram")
        for label, wd in (("Title", self.title), ("Story mode", self.mode), ("Language", self.lang), ("Video length", self.duration),
                          ("Voice engine", self.engine_v), ("Narrator voice", self.narrator), ("Background music", mrow),
                          ("Music volume", self.music_vol), ("", self.subs), ("Channel name", self.channel), ("Credit line (optional)", self.credit)):
            if isinstance(wd, QHBoxLayout):
                form.addRow(label, wd)
            else:
                form.addRow(label, wd)
        top.addLayout(form, 1)
        right = QVBoxLayout()
        right.addWidget(QLabel("Your story. One line = one scene. Dialogue:  Tara: \"Hello!\"   (Idea mode: just describe the idea.)"))
        self.story = QPlainTextEdit()
        self.story.setPlaceholderText("In a sunny village lived a cheerful girl named Tara.\nTara: \"I will help you!\"")
        right.addWidget(self.story, 1)
        b = QHBoxLayout()
        gen = QPushButton("Generate scenes")
        gen.setStyleSheet("font-weight:bold; padding:8px;")
        gen.clicked.connect(self.generate)
        demo = QPushButton("Load demo story")
        demo.clicked.connect(lambda: self.story.setPlainText((ROOT / "examples" / "demo_story.txt").read_text(encoding="utf-8")))
        b.addWidget(gen)
        b.addWidget(demo)
        right.addLayout(b)
        top.addLayout(right, 2)
        lay.addLayout(top, 2)
        # scenes table
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["Line (narration or dialogue)", "Speaker", "Action", "Camera", "Effects", "~ sec"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        lay.addWidget(self.table, 3)
        b2 = QHBoxLayout()
        for text, fn in (("Add scene", self.add_scene), ("Delete scene", self.del_scene), ("Move up", lambda: self.move_scene(-1)),
                         ("Move down", lambda: self.move_scene(1)), ("Storyboard (sketch)", self.storyboard),
                         ("Storyboard with Blender stills", self.storyboard_stills)):
            bt = QPushButton(text)
            bt.clicked.connect(fn)
            b2.addWidget(bt)
        lay.addLayout(b2)
        self.sb_label = QLabel()
        self.sb_label.setAlignment(Qt.AlignCenter)
        sa = QScrollArea()
        sa.setWidget(self.sb_label)
        sa.setWidgetResizable(True)
        sa.setMinimumHeight(160)
        lay.addWidget(sa, 2)
        return w

    def fill_voices(self):
        lang = self.lang.currentData() or "en"
        eng = self.engine_v.currentData() or "auto"
        cur = self.project.get("narrator_voice", "")
        self.narrator.blockSignals(True)
        self.narrator.clear()
        engines = {"edge": ["edge"], "piper": ["piper"], "kokoro": ["kokoro"], "auto": ["edge", "piper", "kokoro"]}[eng]
        if lang == "bn":
            engines = [e for e in engines if e != "kokoro"] or ["edge"]
        for e in engines:
            for vid, label in VOICES.get(e, {}).get(lang, []):
                self.narrator.addItem(f"{label}  [{e.capitalize()}]", vid)
        i = self.narrator.findData(cur)
        self.narrator.setCurrentIndex(max(0, i))
        self.narrator.blockSignals(False)

    def fill_music(self):
        self.music.clear()
        for m in MOODS:
            self.music.addItem(f"Original music: {m}" if m != "none" else "No music", ("mood", m))
        for f in sorted((ASSETS / "music").glob("*")):
            if f.suffix.lower() in (".mp3", ".wav", ".ogg", ".m4a", ".flac"):
                self.music.addItem(f"My music: {f.name}", ("file", f.name))

    def add_music(self):
        fn, _ = QFileDialog.getOpenFileName(self, "Choose music (make sure you have the rights to use it)", "", "Audio (*.mp3 *.wav *.ogg *.m4a *.flac)")
        if fn:
            shutil.copy(fn, ASSETS / "music" / Path(fn).name)
            self.fill_music()
            self.music.setCurrentIndex(self.music.findData(("file", Path(fn).name)))

    def scene_row(self, r, sc):
        self.table.setItem(r, 0, QTableWidgetItem(sc.get("text", "")))
        hero, friend = self.char_name("hero"), self.char_name("friend")
        sp = QComboBox()
        sp.addItem("Narrator", None)
        sp.addItem(hero, "hero")
        sp.addItem(friend, "friend")
        sp.setCurrentIndex(max(0, sp.findData(sc.get("role"))))
        self.table.setCellWidget(r, 1, sp)
        for col, opts, key in ((2, story_mod.ACTIONS, "action"), (3, story_mod.CAMERAS, "camera")):
            cb = QComboBox()
            cb.addItems(opts)
            cb.setCurrentText(sc.get(key, opts[0]))
            self.table.setCellWidget(r, col, cb)
        self.table.setItem(r, 4, QTableWidgetItem(", ".join(sc.get("fx", []))))
        it = QTableWidgetItem(f"{sc.get('est', 0):.1f}")
        it.setFlags(it.flags() & ~Qt.ItemIsEditable)
        self.table.setItem(r, 5, it)

    def show_scenes(self):
        sc = self.project["scenes"]
        self.table.setRowCount(len(sc))
        for r, s in enumerate(sc):
            self.scene_row(r, s)

    def read_scenes(self):
        out = []
        old = self.project["scenes"]
        hero, friend = self.project.asset("hero"), self.project.asset("friend")
        for r in range(self.table.rowCount()):
            base = dict(old[r]) if r < len(old) else {}
            text = self.table.item(r, 0).text().strip() if self.table.item(r, 0) else ""
            role = self.table.cellWidget(r, 1).currentData()
            fx = [x.strip() for x in (self.table.item(r, 4).text() if self.table.item(r, 4) else "").split(",") if x.strip() in story_mod.FX]
            base.update({"id": r + 1, "text": text, "role": role, "speaker": {None: None, "hero": hero["name"], "friend": friend["name"]}[role],
                         "action": self.table.cellWidget(r, 2).currentText(), "camera": self.table.cellWidget(r, 3).currentText(), "fx": fx})
            base.setdefault("expr_hero", "happy")
            base.setdefault("expr_friend", "neutral")
            base.setdefault("prop", (old[0].get("prop") if old else None) or "apple")
            base["est"] = round(max(2.2, story_mod.word_count(text) / story_mod.WPS.get(self.project["language"], 2.4) + 0.8), 2)
            out.append(base)
        return out

    def add_scene(self):
        r = self.table.rowCount()
        self.table.insertRow(r)
        self.scene_row(r, {"text": "", "action": "idle", "camera": "two_shot", "fx": ["leaves"], "est": 2.2})

    def del_scene(self):
        r = self.table.currentRow()
        if r >= 0:
            self.project["scenes"] = self.read_scenes()
            del self.project["scenes"][r]
            self.show_scenes()

    def move_scene(self, d):
        r = self.table.currentRow()
        sc = self.read_scenes()
        if 0 <= r < len(sc) and 0 <= r + d < len(sc):
            sc[r], sc[r + d] = sc[r + d], sc[r]
            self.project["scenes"] = sc
            self.show_scenes()
            self.table.selectRow(r + d)

    def generate(self):
        self.collect(scenes=False)
        try:
            Pipeline(self.project, log=self.log).generate_scenes()
        except Exception as ex:
            QMessageBox.warning(self, "Story", str(ex))
            return
        if self.project["story_mode"] == "idea":
            self.story.setPlainText(self.project["script"])
            self.mode.setCurrentIndex(0)
            self.project["story_mode"] = "script"
            self.project["story_text"] = self.project["script"]
        self.show_scenes()
        self.storyboard()
        self.log(f"{len(self.project['scenes'])} scenes generated (about {story_mod.estimate_seconds(self.project['scenes']):.0f}s of speech).")

    def storyboard(self):
        self.collect()
        if not self.project["scenes"]:
            return
        p = Pipeline(self.project, log=self.log).make_storyboard()
        self.show_image(self.sb_label, p, 1100)

    def storyboard_stills(self):
        self.collect()
        if not self.project["scenes"]:
            QMessageBox.information(self, "Storyboard", "Generate scenes first.")
            return
        self.run_job(lambda wk: self.pipeline(wk).storyboard_stills(), lambda p: self.show_image(self.sb_label, p, 1100), "Rendering storyboard stills")

    def show_image(self, label, path, width):
        pm = QPixmap(str(path))
        if not pm.isNull():
            label.setPixmap(pm.scaledToWidth(min(width, pm.width()), Qt.SmoothTransformation))

    # ------------------------------------------------------------------ tab 2: cast and world
    def _cast_tab(self):
        w = QWidget()
        lay = QHBoxLayout(w)
        left = QVBoxLayout()
        g1 = QGroupBox("Characters (reusable library)")
        f1 = QFormLayout(g1)
        self.hero, self.friend = QComboBox(), QComboBox()
        f1.addRow("Hero", self.hero)
        f1.addRow("Friend", self.friend)
        row = QHBoxLayout()
        for text, fn in (("New character", self.new_char), ("Edit hero", lambda: self.edit_char("hero")),
                         ("Edit friend", lambda: self.edit_char("friend")), ("Delete hero from library", self.delete_char)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            row.addWidget(b)
        f1.addRow(row)
        pv = QHBoxLayout()
        for text, role in (("Preview hero in Blender", "hero"), ("Preview friend in Blender", "friend")):
            b = QPushButton(text)
            b.clicked.connect(lambda _=False, r=role: self.preview_char(r))
            pv.addWidget(b)
        f1.addRow(pv)
        left.addWidget(g1)
        g2 = QGroupBox("Environment (reusable library)")
        f2 = QFormLayout(g2)
        self.env = QComboBox()
        f2.addRow("Environment", self.env)
        row2 = QHBoxLayout()
        for text, fn in (("New environment", self.new_env), ("Edit environment", self.edit_env), ("Delete environment", self.delete_env)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            row2.addWidget(b)
        f2.addRow(row2)
        left.addWidget(g2)
        left.addWidget(QLabel("Tip: 'Storyboard with Blender stills' (tab 1) shows the environment in every shot."))
        left.addStretch(1)
        lay.addLayout(left, 1)
        self.char_img = QLabel("Character preview appears here")
        self.char_img.setAlignment(Qt.AlignCenter)
        self.char_img.setMinimumWidth(420)
        lay.addWidget(self.char_img, 1)
        return w

    def fill_assets(self):
        for cb, kind, key in ((self.hero, "character", "hero"), (self.friend, "character", "friend"), (self.env, "environment", "environment")):
            cb.blockSignals(True)
            cb.clear()
            for a in list_assets(kind):
                cb.addItem(a["name"], a["id"])
            cb.setCurrentIndex(max(0, cb.findData(self.project[key])))
            cb.blockSignals(False)

    def char_name(self, role):
        try:
            return get_asset("character", self.project[role])["name"]
        except Exception:
            return role.title()

    def new_char(self):
        d = CharacterDialog(self)
        if d.exec():
            aid = save_asset("character", d.value())
            self.project["hero"] = aid
            self.fill_assets()

    def edit_char(self, role):
        cb = self.hero if role == "hero" else self.friend
        d = CharacterDialog(self, get_asset("character", cb.currentData()))
        if d.exec():
            save_asset("character", d.value())
            self.fill_assets()

    def delete_char(self):
        aid = self.hero.currentData()
        if QMessageBox.question(self, "Delete", f"Delete character '{self.hero.currentText()}' from the library?") == QMessageBox.Yes:
            delete_asset("character", aid)
            self.fill_assets()

    def new_env(self):
        d = EnvironmentDialog(self)
        if d.exec():
            self.project["environment"] = save_asset("environment", d.value())
            self.fill_assets()

    def edit_env(self):
        d = EnvironmentDialog(self, get_asset("environment", self.env.currentData()))
        if d.exec():
            save_asset("environment", d.value())
            self.fill_assets()

    def delete_env(self):
        if QMessageBox.question(self, "Delete", f"Delete environment '{self.env.currentText()}'?") == QMessageBox.Yes:
            delete_asset("environment", self.env.currentData())
            self.fill_assets()

    def preview_char(self, role):
        self.collect()
        cb = self.hero if role == "hero" else self.friend
        spec = get_asset("character", cb.currentData())
        out = self.project.cache / "char_preview" / f"{cb.currentData()}.png"
        bl = self.project.get("blender_path", "")
        self.run_job(lambda wk: character_preview(spec, out, get_asset("environment", self.env.currentData()), bl),
                     lambda p: self.show_image(self.char_img, p, 480), f"Rendering {spec['name']} in Blender")

    # ------------------------------------------------------------------ tab 3: render
    def _render_tab(self):
        w = QWidget()
        lay = QHBoxLayout(w)
        left = QVBoxLayout()
        g = QGroupBox("Render settings")
        f = QFormLayout(g)
        self.quality = QComboBox()
        for k, q in QUALITY.items():
            self.quality.addItem(f"{q['label']} ({q['out'][0]}x{q['out'][1]})", k)
        self.engine = QComboBox()
        self.engine.addItem("EEVEE (fast, recommended)", "EEVEE")
        self.engine.addItem("Cycles GPU (OptiX / CUDA, slower, realistic)", "CYCLES")
        self.cyc = QSpinBox()
        self.cyc.setRange(8, 1024)
        self.scale = QDoubleSpinBox()
        self.scale.setRange(0.5, 1.0)
        self.scale.setSingleStep(0.05)
        self.jobs = QSpinBox()
        self.jobs.setRange(1, 4)
        self.dof = QCheckBox("Depth of field")
        self.blender = QLineEdit()
        bb = QPushButton("Browse...")
        bb.clicked.connect(self.browse_blender)
        br = QHBoxLayout()
        br.addWidget(self.blender)
        br.addWidget(bb)
        for label, wd in (("Quality", self.quality), ("Engine", self.engine), ("Cycles samples", self.cyc), ("Render scale", self.scale),
                          ("Parallel Blender jobs", self.jobs), ("", self.dof), ("Blender", br)):
            f.addRow(label, wd)
        left.addWidget(g)
        row = QHBoxLayout()
        self.b_preview = QPushButton("Preview animation (720p)")
        self.b_render = QPushButton("Render video")
        self.b_cancel = QPushButton("Cancel")
        self.b_resume = QPushButton("Resume")
        self.b_render.setStyleSheet("font-weight:bold; padding:8px;")
        self.b_preview.clicked.connect(lambda: self.render("preview"))
        self.b_render.clicked.connect(lambda: self.render(self.quality.currentData()))
        self.b_cancel.clicked.connect(self.cancel)
        self.b_resume.clicked.connect(lambda: self.render(self.last_quality or self.quality.currentData()))
        for b in (self.b_preview, self.b_render, self.b_cancel, self.b_resume):
            row.addWidget(b)
        left.addLayout(row)
        row2 = QHBoxLayout()
        self.b_export = QPushButton("Export MP4 to...")
        self.b_export.clicked.connect(self.export_copy)
        self.b_out = QPushButton("Open output folder")
        self.b_out.clicked.connect(lambda: open_folder(self.project.output))
        row2.addWidget(self.b_export)
        row2.addWidget(self.b_out)
        left.addLayout(row2)
        self.stage = QLabel("Idle")
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        left.addWidget(self.stage)
        left.addWidget(self.bar)
        self.logbox = QPlainTextEdit()
        self.logbox.setReadOnly(True)
        left.addWidget(self.logbox, 1)
        lay.addLayout(left, 1)
        right = QVBoxLayout()
        self.player = None
        try:
            from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput
            from PySide6.QtMultimediaWidgets import QVideoWidget
            self.video = QVideoWidget()
            self.video.setMinimumSize(300, 533)
            self.player = QMediaPlayer(self)
            self.audio_out = QAudioOutput(self)
            self.player.setAudioOutput(self.audio_out)
            self.player.setVideoOutput(self.video)
            right.addWidget(self.video, 1)
            pr = QHBoxLayout()
            pb = QPushButton("Play / Pause")
            pb.clicked.connect(lambda: self.player.pause() if self.player.isPlaying() else self.player.play())
            ob = QPushButton("Open video...")
            ob.clicked.connect(self.open_video)
            pr.addWidget(pb)
            pr.addWidget(ob)
            right.addLayout(pr)
        except Exception as ex:
            right.addWidget(QLabel(f"Video player not available ({ex}). Use 'Open output folder'."))
        self.qa = QPlainTextEdit()
        self.qa.setReadOnly(True)
        self.qa.setMaximumHeight(220)
        right.addWidget(QLabel("Quality check (QA) report"))
        right.addWidget(self.qa)
        lay.addLayout(right, 1)
        self.set_busy(False)
        return w

    def browse_blender(self):
        fn, _ = QFileDialog.getOpenFileName(self, "Find blender.exe", "C:/Program Files/Blender Foundation", "Blender (blender*)")
        if fn:
            self.blender.setText(fn)

    def open_video(self):
        fn, _ = QFileDialog.getOpenFileName(self, "Open video", str(self.project.output), "Video (*.mp4)")
        if fn:
            self.play(fn)

    def play(self, path):
        if self.player:
            self.player.setSource(QUrl.fromLocalFile(str(path)))
            self.player.play()

    def pipeline(self, wk):
        pl = Pipeline(self.project, log=wk.log.emit, progress=wk.progress.emit, cancel=wk.cancel)
        wk.pipeline = pl
        return pl

    def render(self, quality):
        self.collect()
        if not self.project["scenes"]:
            QMessageBox.information(self, "Render", "Generate scenes first (tab 1).")
            return
        if not find_blender(self.project.get("blender_path", "")):
            QMessageBox.warning(self, "Blender", "Blender was not found. Install Blender 4.2 LTS or choose blender.exe in Render settings.")
            return
        self.project.save()
        self.last_quality = quality
        self.tabs.setCurrentIndex(2)
        self.run_job(lambda wk: self.pipeline(wk).run_all(quality), self.render_done, f"Rendering ({QUALITY[quality]['label']})")

    def render_done(self, res):
        mp4, rep = res
        self.last_mp4 = mp4
        from ..modules.qa_export import report_text
        self.qa.setPlainText(report_text(rep))
        self.play(mp4)
        self.statusBar().showMessage(f"Video ready: {mp4}")

    def cancel(self):
        if self.worker:
            self.worker.stop()
            self.log("Cancelling... finished frames are kept. Press Resume to continue.")

    def export_copy(self):
        src = self.last_mp4 or next(iter(sorted(self.project.output.glob("*.mp4"), key=os.path.getmtime, reverse=True)), None)
        if not src:
            QMessageBox.information(self, "Export", "Render a video first.")
            return
        fn, _ = QFileDialog.getSaveFileName(self, "Export MP4", str(Path.home() / Path(src).name), "MP4 video (*.mp4)")
        if fn:
            shutil.copy(src, fn)
            srt = Path(src).with_suffix(".srt")
            if srt.exists():
                shutil.copy(srt, Path(fn).with_suffix(".srt"))
            self.log(f"Exported {fn} (+ .srt captions for upload)")

    # ------------------------------------------------------------------ system tab
    def _system_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        self.sys_text = QPlainTextEdit()
        self.sys_text.setReadOnly(True)
        self.sys_text.setStyleSheet("font-family: Consolas, monospace;")
        b = QPushButton("Run system check")
        b.clicked.connect(self.system_check)
        lay.addWidget(b)
        lay.addWidget(self.sys_text)
        return w

    def system_check(self):
        from ..doctor import check, text
        self.run_job(lambda wk: text(check()), self.sys_text.setPlainText, "Checking installed software")

    # ------------------------------------------------------------------ jobs
    def set_busy(self, busy):
        for b in (self.b_preview, self.b_render, self.b_resume, self.b_export):
            b.setEnabled(not busy)
        self.b_cancel.setEnabled(busy)

    def run_job(self, fn, on_done, label):
        if self.worker and self.worker.isRunning():
            QMessageBox.information(self, "Busy", "Another job is running. Cancel it first.")
            return
        self.worker = Worker(fn)
        self.worker.log.connect(self.log)
        self.worker.progress.connect(self.on_progress)
        self.worker.done.connect(lambda r: (self.set_busy(False), self.stage.setText("Done"), on_done(r)))
        self.worker.failed.connect(self.on_failed)
        self.set_busy(True)
        self.stage.setText(label)
        self.bar.setValue(0)
        self.log(label + " ...")
        self.worker.start()

    def on_progress(self, stage, frac, msg):
        weights = {"voices": (0, 0.05), "stills": (0.05, 0.95), "render": (0.05, 0.85), "audio": (0.85, 0.88), "export": (0.88, 1.0)}
        a, b = weights.get(stage, (0, 1))
        self.bar.setValue(int(1000 * (a + (b - a) * frac)))
        self.stage.setText(f"{stage.title()}: {msg}")

    def on_failed(self, msg):
        self.set_busy(False)
        self.stage.setText("Stopped")
        self.log(msg)
        if "cancel" not in msg.lower():
            QMessageBox.warning(self, "Problem", msg[:1500])

    def log(self, msg):
        self.logbox.appendPlainText(str(msg))

    # ------------------------------------------------------------------ project <-> UI
    def populate(self):
        p = self.project
        self.fill_music()
        self.fill_assets()
        self.title.setText(p["title"])
        self.mode.setCurrentIndex(max(0, self.mode.findData(p["story_mode"])))
        self.lang.setCurrentIndex(max(0, self.lang.findData(p["language"])))
        self.duration.setCurrentIndex(max(0, self.duration.findData(p["duration"])))
        self.engine_v.setCurrentIndex(max(0, self.engine_v.findData(p["voice_engine"])))
        self.fill_voices()
        mi = self.music.findData(("file", p["music_file"])) if p.get("music_file") else self.music.findData(("mood", p["music_mood"]))
        self.music.setCurrentIndex(max(0, mi))
        self.music_vol.setValue(int(p["music_volume"] * 100))
        self.subs.setChecked(p["subtitles"])
        self.credit.setText(p["credit"])
        self.channel.setText(p.get("channel", ""))
        self.story.setPlainText(p["story_text"])
        self.quality.setCurrentIndex(max(0, self.quality.findData(p["quality"])))
        self.engine.setCurrentIndex(max(0, self.engine.findData(p["engine"])))
        self.cyc.setValue(p["cycles_samples"])
        self.scale.setValue(p["render_scale"])
        self.jobs.setValue(p["parallel_jobs"])
        self.dof.setChecked(p["dof"])
        self.blender.setText(p.get("blender_path", "") or find_blender())
        self.show_scenes()
        self.setWindowTitle(f"Morsalin Animation Studio {VERSION} - {p['title']}")

    def collect(self, scenes=True):
        p = self.project
        p["title"] = self.title.text().strip() or "My Story"
        p["story_mode"] = self.mode.currentData()
        p["language"] = self.lang.currentData()
        p["duration"] = self.duration.currentData()
        p["voice_engine"] = self.engine_v.currentData()
        p["narrator_voice"] = self.narrator.currentData() or p["narrator_voice"]
        kind, val = self.music.currentData() or ("mood", "happy")
        p["music_mood"], p["music_file"] = (val, "") if kind == "mood" else ("happy", val)
        p["music_volume"] = self.music_vol.value() / 100
        p["subtitles"] = self.subs.isChecked()
        p["credit"] = self.credit.text().strip()
        p["channel"] = self.channel.text().strip()
        p["story_text"] = self.story.toPlainText()
        p["hero"], p["friend"], p["environment"] = self.hero.currentData(), self.friend.currentData(), self.env.currentData()
        p["quality"] = self.quality.currentData()
        p["engine"] = self.engine.currentData()
        p["cycles_samples"] = self.cyc.value()
        p["render_scale"] = round(self.scale.value(), 2)
        p["parallel_jobs"] = self.jobs.value()
        p["dof"] = self.dof.isChecked()
        p["blender_path"] = self.blender.text().strip()
        p.refresh_assets()
        if scenes and self.table.rowCount():
            p["scenes"] = self.read_scenes()

    def new_project(self):
        self.project = Project()
        self.populate()
        self.sb_label.clear()

    def open_project(self):
        fn, _ = QFileDialog.getOpenFileName(self, "Open project", str(PROJECTS), "Project (project.json)")
        if fn:
            self.project = Project.load(fn)
            self.populate()
            sb = self.project.output / "storyboard.png"
            if sb.exists():
                self.show_image(self.sb_label, sb, 1100)
            self.log(f"Opened {fn}")

    def save_project(self):
        self.collect()
        path = self.project.save()
        self.statusBar().showMessage(f"Saved {path}")

    def save_as(self):
        d = QFileDialog.getExistingDirectory(self, "Save project into folder", str(PROJECTS))
        if d:
            self.collect()
            self.project.save(d)
            self.statusBar().showMessage(f"Saved {d}")

    def closeEvent(self, e):
        if self.worker and self.worker.isRunning():
            if QMessageBox.question(self, "Quit", "A render is running. Stop it and quit? (Finished frames are kept.)") != QMessageBox.Yes:
                e.ignore()
                return
            self.worker.stop()
            self.worker.wait(5000)
        e.accept()
