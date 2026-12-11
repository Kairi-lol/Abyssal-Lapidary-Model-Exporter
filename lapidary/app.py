import math
import shutil
import sys
import tempfile
import threading
import traceback
from pathlib import Path

import numpy as np
from PySide6.Qt3DCore import Qt3DCore
from PySide6.Qt3DExtras import Qt3DExtras
from PySide6.Qt3DRender import Qt3DRender
from PySide6.QtCore import QEvent, QObject, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QVector3D
from PySide6.QtWidgets import (QApplication, QComboBox, QFileDialog, QGridLayout, QGroupBox,
                               QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMessageBox, QPlainTextEdit,
                               QPushButton, QSplitter, QVBoxLayout, QWidget)

from . import __version__, build, gamedata, gcmdesign, updater

APP_NAME = "Abyssal Lapidary Model Exporter"
THIN_MM = 0.3


class OrbitControl(QObject):

    def __init__(self, window, camera):
        super().__init__()
        self.cam = camera
        self.center = np.zeros(3)
        self.dist = 50.0
        self.yaw, self.pitch = -45.0, 25.0
        self.last = None
        self.button = None
        window.installEventFilter(self)

    def frame(self, lo, hi, yaw=-45.0, pitch=25.0):
        self.center = (np.asarray(lo) + np.asarray(hi)) / 2
        self.dist = float(np.linalg.norm(np.asarray(hi) - np.asarray(lo))) * 1.3 + 1e-3
        self.yaw, self.pitch = yaw, pitch
        self.apply()

    def apply(self):
        y, p = math.radians(self.yaw), math.radians(self.pitch)
        eye = self.center + self.dist * np.array([math.cos(p) * math.cos(y), math.cos(p) * math.sin(y), math.sin(p)])
        self.cam.setViewCenter(QVector3D(*self.center))
        self.cam.setPosition(QVector3D(*eye))
        self.cam.setUpVector(QVector3D(0, 0, 1))
        self.cam.lens().setPerspectiveProjection(35, self.cam.lens().aspectRatio(), self.dist / 100, self.dist * 20)

    def eventFilter(self, obj, ev):
        t = ev.type()
        if t == QEvent.Type.MouseButtonPress:
            self.last, self.button = ev.position(), ev.button()
            return True
        if t == QEvent.Type.MouseButtonRelease:
            self.last = None
            return True
        if t == QEvent.Type.MouseMove and self.last is not None:
            d = ev.position() - self.last
            self.last = ev.position()
            if self.button == Qt.MouseButton.LeftButton:
                self.yaw -= d.x() * 0.4
                self.pitch = max(-89.0, min(89.0, self.pitch + d.y() * 0.4))
            else:
                y, p = math.radians(self.yaw), math.radians(self.pitch)
                right = np.array([-math.sin(y), math.cos(y), 0.0])
                up = np.array([-math.sin(p) * math.cos(y), -math.sin(p) * math.sin(y), math.cos(p)])
                k = self.dist * 0.0015
                self.center += (-d.x() * right + d.y() * up) * k
            self.apply()
            return True
        if t == QEvent.Type.Wheel:
            self.dist *= 0.88 ** (ev.angleDelta().y() / 120)
            self.apply()
            return True
        if t == QEvent.Type.MouseButtonDblClick:
            return True
        return False


class Viewer:
    def __init__(self):
        self.view = Qt3DExtras.Qt3DWindow()
        self.view.defaultFrameGraph().setClearColor(QColor(34, 34, 40))
        self.root = Qt3DCore.QEntity()
        self.view.setRootEntity(self.root)
        cam = self.view.camera()
        self.control = OrbitControl(self.view, cam)
        light = Qt3DCore.QEntity(cam)
        pl = Qt3DRender.QPointLight(light)
        pl.setIntensity(0.9)
        light.addComponent(pl)
        fill = Qt3DCore.QEntity(self.root)
        dl = Qt3DRender.QDirectionalLight(fill)
        dl.setWorldDirection(QVector3D(-0.3, 0.4, -1))
        dl.setIntensity(0.6)
        fill.addComponent(dl)
        self.entities, self.materials = [], []
        self.bounds = (np.zeros(3), np.ones(3))
        self.tmp = tempfile.TemporaryDirectory(prefix="alme_")

    def widget(self):
        return QWidget.createWindowContainer(self.view)

    def prepare(self, parts):
        self._n = getattr(self, "_n", 0) + 1
        folder = Path(self.tmp.name) / str(self._n)
        folder.mkdir()

        def write(item):
            i, p = item
            f = folder / f"{i}.obj"
            f.write_text(build.preview_obj(p.mesh))
            return str(f)
        return list(build.POOL.map(write, enumerate(parts)))

    def show(self, parts, files):
        for e in self.entities:
            e.setParent(None)
            e.deleteLater()
        self.entities, self.materials = [], []
        old = [d for d in Path(self.tmp.name).iterdir() if d.name != Path(files[0]).parent.name] if files else []
        for d in old:
            shutil.rmtree(d, ignore_errors=True)
        for p, f in zip(parts, files):
            ent = Qt3DCore.QEntity(self.root)
            mesh = Qt3DRender.QMesh(ent)
            mesh.setSource(QUrl.fromLocalFile(f))
            mat = Qt3DExtras.QPhongMaterial(ent)
            mat.setDiffuse(QColor(*p.rgb))
            mat.setAmbient(QColor(*p.rgb).darker(180))
            mat.setSpecular(QColor(90, 90, 90))
            mat.setShininess(40)
            ent.addComponent(mesh)
            ent.addComponent(mat)
            self.entities.append(ent)
            self.materials.append((mat, QColor(*p.rgb)))
        if parts:
            v = np.vstack([p.mesh.vertices for p in parts])
            self.bounds = (v.min(0), v.max(0))
            self.view_preset("reset")

    def view_preset(self, name):
        yaw, pitch = {"reset": (-45, 25), "top": (-90, 89), "front": (0, 0), "side": (-90, 0)}[name]
        self.control.frame(*self.bounds, yaw=yaw, pitch=pitch)

    def highlight(self, i):
        for n, (mat, color) in enumerate(self.materials):
            c = QColor(255, 60, 160) if n == i else color
            mat.setDiffuse(c)
            mat.setAmbient(c.darker(180))

    def set_visible(self, i, on):
        self.entities[i].setEnabled(on)


class Worker(QObject):
    update_found = Signal(str, str)
    update_checked = Signal()
    loaded = Signal(object)
    load_failed = Signal(str)
    message = Signal(str)
    done = Signal(bool)

    def run(self, fn):
        def go():
            try:
                fn(self.message.emit)
                self.done.emit(True)
            except Exception as e:
                self.message.emit(f"Error: {e}")
                traceback.print_exc()
                self.done.emit(False)
        threading.Thread(target=go, daemon=True).start()


class Main(QWidget):
    def __init__(self):
        super().__init__()
        self._seen = None
        self.setWindowTitle(f"{APP_NAME} {__version__}")
        self.resize(1400, 860)
        self.game = gamedata.find_game()
        self.lib = None
        self.parts, self.info, self.path = [], {}, None
        self.worker = Worker()
        self.worker.message.connect(self.log)
        self.worker.done.connect(self.job_done)

        self.viewer = Viewer()
        side = QVBoxLayout()

        gbox = QGroupBox("1. Game parts")
        g = QGridLayout(gbox)
        self.game_status = QLabel()
        self.game_status.setWordWrap(True)
        self.get_btn = QPushButton("Get parts from game")
        self.get_btn.setToolTip("Adds the helper mod, starts the game, waits for the main menu, closes it, "
                                "removes the mod and reads the parts. Takes a few minutes.")
        self.get_btn.clicked.connect(self.get_parts)
        self.add_btn = QPushButton("Add mod")
        self.add_btn.clicked.connect(lambda: self.run_job(lambda log: gamedata.install_mod(self.game, log)))
        self.remove_btn = QPushButton("Remove mod")
        self.remove_btn.clicked.connect(lambda: self.run_job(lambda log: gamedata.remove_mod(self.game, log)))
        g.addWidget(self.game_status, 0, 0, 1, 2)
        g.addWidget(self.get_btn, 1, 0, 1, 2)
        g.addWidget(self.add_btn, 2, 0)
        g.addWidget(self.remove_btn, 2, 1)
        side.addWidget(gbox)

        dbox = QGroupBox("2. Design")
        d = QVBoxLayout(dbox)
        self.designs = QListWidget()
        self.designs.setMinimumHeight(90)
        self.designs.itemClicked.connect(lambda it: self.load(it.data(Qt.ItemDataRole.UserRole)))
        row = QHBoxLayout()
        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self.fill_designs)
        browse = QPushButton("Open file...")
        browse.clicked.connect(self.pick)
        row.addWidget(refresh)
        row.addWidget(browse)
        d.addWidget(self.designs)
        d.addLayout(row)
        side.addWidget(dbox, 1)

        sbox = QGroupBox("3. Size")
        s = QGridLayout(sbox)
        self.system = QComboBox()
        self.system.addItems(["US", "Metric (EU)"])
        self.system.currentIndexChanged.connect(self.fill_sizes)
        self.size_box = QComboBox()
        self.size_box.currentTextChanged.connect(self.rescale)
        self.size_note = QLabel()
        self.scale_box = QComboBox()
        self.scale_box.setEditable(True)
        self.scale_box.addItems([f"{p}%" for p in range(50, 201, 5)])
        self.scale_box.setCurrentText("100%")
        self.scale_box.setToolTip("Grow or shrink the whole piece. Scroll or type a value.")
        self.scale_box.currentTextChanged.connect(self.rescale)
        self.size_label = QLabel("Ring size")
        self.dims = QLabel()
        self.dims.setFont(QFont(self.font().family(), self.font().pointSize() + 1, QFont.Weight.Bold))
        s.addWidget(self.size_label, 0, 0)
        s.addWidget(self.system, 0, 1)
        s.addWidget(self.size_box, 0, 2)
        s.addWidget(self.size_note, 1, 0, 1, 3)
        s.addWidget(QLabel("Scale"), 2, 0)
        s.addWidget(self.scale_box, 2, 1, 1, 2)
        s.addWidget(self.dims, 3, 0, 1, 3)
        side.addWidget(sbox)

        pbox = QGroupBox("4. Parts to export")
        pl = QVBoxLayout(pbox)
        self.list = QListWidget()
        self.list.itemChanged.connect(self.toggle)
        self.list.currentRowChanged.connect(self.viewer.highlight)
        self.list.setToolTip("Click a part to light it up pink in the view.")
        prow = QHBoxLayout()
        for label, fn in (("All", lambda: self.check_all(True)), ("None", lambda: self.check_all(False)),
                          (f"Untick thinner than {THIN_MM} mm", self.untick_thin)):
            b = QPushButton(label)
            b.clicked.connect(fn)
            prow.addWidget(b)
        pl.addWidget(self.list)
        pl.addLayout(prow)
        side.addWidget(pbox, 1)

        self.export_btn = QPushButton("Export 3MF...")
        self.export_btn.setMinimumHeight(44)
        self.export_btn.setStyleSheet("QPushButton { background: #2d6cdf; color: white; font-weight: bold; border-radius: 6px; }"
                                      "QPushButton:disabled { background: #9aa9c4; }")
        self.export_btn.clicked.connect(self.export)
        side.addWidget(self.export_btn)

        panel = QWidget()
        panel.setLayout(side)
        panel.setMinimumWidth(380)

        right = QVBoxLayout()
        vrow = QHBoxLayout()
        for label, key in (("Reset view", "reset"), ("Top", "top"), ("Front", "front"), ("Side", "side")):
            b = QPushButton(label)
            b.clicked.connect(lambda _=False, k=key: self.viewer.view_preset(k))
            vrow.addWidget(b)
        self.update_btn = QPushButton()
        self.update_btn.setStyleSheet("QPushButton { background: #2f9e44; color: white; font-weight: bold; border-radius: 6px; padding: 4px 10px; }")
        self.update_btn.hide()
        self.update_btn.clicked.connect(self.do_update)
        vrow.addWidget(self.update_btn)
        self.check_btn = QPushButton("Check for updates")
        self.check_btn.clicked.connect(lambda: self.start_update_check(manual=True))
        vrow.addWidget(self.check_btn)
        vrow.addStretch(1)
        vrow.addWidget(QLabel("Left drag: turn   Right drag: move   Wheel: zoom"))
        right.addLayout(vrow)
        right.addWidget(self.viewer.widget(), 1)
        self.logbox = QPlainTextEdit()
        self.logbox.setReadOnly(True)
        self.logbox.setMaximumHeight(70)
        right.addWidget(self.logbox)
        rw = QWidget()
        rw.setLayout(right)

        split = QSplitter()
        split.addWidget(panel)
        split.addWidget(rw)
        split.setStretchFactor(1, 1)
        QVBoxLayout(self).addWidget(split)

        self._size_mode, self._scale = True, 1.0
        self.fill_sizes()
        self.update_game_status()
        self.fill_designs()
        self.worker.update_found.connect(self.show_update)
        self.worker.loaded.connect(self.loaded)
        self.worker.load_failed.connect(self.load_failed)
        self.worker.update_checked.connect(lambda: self.check_btn.setEnabled(True))
        self.start_update_check(manual=False)

    def update_game_status(self):
        busy = getattr(self, "_busy", False)
        if not self.game:
            self.game_status.setText("Abyssal Lapidary not found in your Steam libraries.")
        else:
            ready = gamedata.have_parts()
            mod = gamedata.mod_installed(self.game)
            self.game_status.setText(("Parts ready." if ready else "Parts not read yet. Click the button below once.")
                                     + ("\nThe helper mod is in the game right now." if mod else ""))
        for b in (self.get_btn, self.add_btn, self.remove_btn):
            b.setEnabled(bool(self.game) and not busy)
        self.export_btn.setEnabled(bool(self.parts) and not busy)

    def run_job(self, fn):
        self._busy = True
        self.update_game_status()
        self.worker.run(fn)

    def start_update_check(self, manual):
        self.check_btn.setEnabled(False)
        threading.Thread(target=self.check_update, args=(manual,), daemon=True).start()

    def check_update(self, manual):
        try:
            found = updater.check()
            if found:
                self.worker.update_found.emit(*found)
            elif manual:
                self.worker.message.emit(f"You're on the latest version ({__version__}).")
        except Exception as e:
            if manual:
                why = "no release on GitHub yet" if "404" in str(e) else str(e)
                self.worker.message.emit(f"Couldn't check for updates: {why}.")
        self.worker.update_checked.emit()

    def show_update(self, version, url):
        self._update_url = url
        self.update_btn.setText(f"Update to {version}")
        self.update_btn.show()

    def do_update(self):
        self.update_btn.setEnabled(False)
        self.log("Downloading the update...")

        def job(log):
            if updater.apply(self._update_url, log):
                log("Restarting with the new version...")
                self._restart = True
        self.run_job(job)

    def job_done(self, ok):
        if getattr(self, "_restart", False):
            QApplication.instance().quit()
            return
        self._busy = False
        self.lib = None
        self.update_game_status()
        if ok and self.path and gamedata.have_parts():
            self.load(self.path)

    def get_parts(self):
        game = self.game

        def job(log):
            gamedata.install_mod(game, log)
            try:
                gamedata.make_map(game, log)
            finally:
                try:
                    gamedata.remove_mod(game, log)
                except OSError as e:
                    log(f"Couldn't remove the mod yet ({e}). Click Remove mod in a moment.")
            gamedata.extract(game, log)
            log("Done. Pick a design.")
        self.run_job(job)

    def log(self, text):
        self.logbox.appendPlainText(text)

    def design_files(self):
        out = []
        for label, folder in (("Yours", gamedata.designs_dir()), ("Workshop", gamedata.workshop_dir())):
            if folder and folder.exists():
                files = sorted(folder.rglob("*.gcmdesign"), key=lambda p: p.stat().st_mtime, reverse=True)
                out += [(label, f, f.stat().st_mtime) for f in files]
        return out

    def changeEvent(self, ev):
        super().changeEvent(ev)
        if ev.type() == QEvent.Type.ActivationChange and self.isActiveWindow() and self.design_files() != self._seen:
            self.fill_designs()

    def fill_designs(self):
        self.designs.clear()
        self._seen = self.design_files()
        for label, f, _ in self._seen:
            name = gcmdesign.name_of(f) or f.stem
            it = QListWidgetItem(f"{name}    ({label})")
            it.setData(Qt.ItemDataRole.UserRole, str(f))
            it.setToolTip(str(f))
            self.designs.addItem(it)
        if not self.designs.count():
            self.designs.addItem("No designs found. Save one in the game or subscribe on the Workshop.")

    def pick(self):
        start = str(gamedata.designs_dir())
        f, _ = QFileDialog.getOpenFileName(self, "Open design", start, "Jewelry design (*.gcmdesign)")
        if f:
            self.load(f)

    def load(self, path):
        if not path or getattr(self, "_loading", False):
            return
        if not gamedata.have_parts():
            QMessageBox.information(self, APP_NAME, "Read the parts from the game first (step 1).")
            return
        self._loading = True
        self.designs.setEnabled(False)
        self.log("Loading...")

        def go():
            try:
                self.lib = self.lib or build.Library()
                parts, info = build.build(path, self.lib)
                files = self.viewer.prepare(parts)
                self.worker.loaded.emit((path, parts, info, files))
            except Exception as e:
                self.worker.load_failed.emit(str(e))
        threading.Thread(target=go, daemon=True).start()

    def load_failed(self, msg):
        self._loading = False
        self.designs.setEnabled(True)
        QMessageBox.critical(self, APP_NAME, f"Couldn't read this design.\n\n{msg}")

    def loaded(self, result):
        path, self.parts, self.info, files = result
        self._loading = False
        self.designs.setEnabled(True)
        self.path = Path(path)
        miss = sorted(set(self.info["missing"]))
        self.log(f"Loaded {self.info['name']}: {self.info['type'].lower()}, {len(self.parts)} parts"
                 + (f". Missing: {', '.join(miss)} (try Get parts from game again)" if miss else ""))
        self.list.blockSignals(True)
        self.list.clear()
        for p in self.parts:
            it = QListWidgetItem(f"{p.name}    {p.material}")
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Checked)
            self.list.addItem(it)
        self.list.blockSignals(False)
        self.viewer.show(self.parts, files)
        self.fill_sizes()
        self.update_game_status()

    def is_ring(self):
        return bool(self.parts) and build.ring_inner_diameter(self.parts) is not None

    def longest_units(self):
        return float(np.ptp(np.vstack([p.mesh.vertices for p in self.parts]), 0).max())

    def fill_sizes(self, *_):
        ring = self.is_ring() or not self.parts
        self.size_label.setText("Ring size" if ring else "Longest side")
        self.system.setVisible(ring)
        keep = self.size_box.currentText()
        if ring:
            items = [k.split(" ", 1)[1] for k in (build.US_SIZES if self.system.currentIndex() == 0 else build.METRIC_SIZES)]
            default = "7" if self.system.currentIndex() == 0 else "54"
        else:
            items = [f"{n} mm" for n in range(5, 151)]
            n = round(self.longest_units() * build.RING_SIZES_MM["US 7"] / build.DEFAULT_RING_UNITS)
            default = f"{min(max(n, 5), 150)} mm"
        self.size_box.blockSignals(True)
        self.size_box.clear()
        self.size_box.addItems(items)
        self.size_box.setCurrentText(keep if keep in items and self._size_mode == ring else default)
        self.size_box.blockSignals(False)
        self._size_mode = ring
        self.rescale()

    def size_mm(self):
        if not self._size_mode:
            return float(self.size_box.currentText().split()[0])
        prefix = "US " if self.system.currentIndex() == 0 else "EU "
        return build.RING_SIZES_MM.get(prefix + self.size_box.currentText(), 17.32)

    def percent(self):
        try:
            return min(max(float(self.scale_box.currentText().strip().rstrip("%")), 1), 1000) / 100
        except ValueError:
            return 1.0

    def scale(self):
        return self._scale

    def rescale(self, *_):
        d, k = self.size_mm(), self.percent()
        if self._size_mode:
            ring = build.ring_inner_diameter(self.parts) if self.parts else None
            base = d / (ring or build.DEFAULT_RING_UNITS)
            self.size_note.setText(f"{d * k:.2f} mm across inside, {d * k * math.pi:.1f} mm around")
        else:
            base = d / self.longest_units()
            self.size_note.setText(f"Longest side {d * k:.1f} mm")
        self._scale = base * k
        self.refresh_dims()

    def refresh_dims(self, *_):
        chosen = self.chosen()
        if not chosen:
            self.dims.setText("")
            return
        v = np.vstack([p.mesh.vertices for p in chosen]) * self.scale()
        x, y, z = np.ptp(v, 0)
        self.dims.setText(f"Piece size: {x:.1f} x {y:.1f} x {z:.1f} mm")

    def chosen(self):
        return [p for i, p in enumerate(self.parts) if self.list.item(i).checkState() == Qt.CheckState.Checked]

    def toggle(self, item):
        self.viewer.set_visible(self.list.row(item), item.checkState() == Qt.CheckState.Checked)
        self.refresh_dims()

    def check_all(self, on):
        for i in range(self.list.count()):
            self.list.item(i).setCheckState(Qt.CheckState.Checked if on else Qt.CheckState.Unchecked)

    def untick_thin(self):
        s = self.scale()
        n = 0
        for i, p in enumerate(self.parts):
            if float(np.ptp(p.mesh.vertices, 0).min()) * s < THIN_MM:
                self.list.item(i).setCheckState(Qt.CheckState.Unchecked)
                n += 1
        self.log(f"Unticked {n} parts thinner than {THIN_MM} mm.")

    def export(self):
        parts = self.chosen()
        if not parts:
            return
        size = f"{'US' if self.system.currentIndex() == 0 else 'EU'}{self.size_box.currentText()}"
        name = self.info.get("name") or (self.path.stem if self.path else "design")
        default = str(Path.home() / "Documents" / f"{name}_{size}.3mf")
        f, _ = QFileDialog.getSaveFileName(self, "Export 3MF", default, "3MF (*.3mf)")
        if f:
            build.write_3mf(parts, f, self.scale())
            self.log(f"Saved {len(parts)} parts to {f}")


def install_crash_log(window):
    def write(text):
        try:
            with open(gamedata.data_dir() / "error.log", "a", encoding="utf-8") as f:
                f.write(text + "\n")
        except OSError:
            pass
        window.worker.message.emit("Something went wrong. Details are in error.log in the data folder.")

    sys.excepthook = lambda t, v, tb: write("".join(traceback.format_exception(t, v, tb)))
    threading.excepthook = lambda a: write("".join(traceback.format_exception(a.exc_type, a.exc_value, a.exc_traceback)))


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    icon = gamedata.resource("icon.ico")
    if icon.exists():
        app.setWindowIcon(QIcon(str(icon)))
    w = Main()
    install_crash_log(w)
    w.show()
    args = [a for a in sys.argv[1:] if a.endswith(".gcmdesign")]
    if args:
        w.load(args[0])
    sys.exit(app.exec())
