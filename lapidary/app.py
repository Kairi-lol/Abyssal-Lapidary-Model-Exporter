"""Pick a .gcmdesign, preview it, export 3MF."""
import os
import sys
import tempfile
from pathlib import Path

import numpy as np
from PySide6.Qt3DCore import Qt3DCore
from PySide6.Qt3DExtras import Qt3DExtras
from PySide6.Qt3DRender import Qt3DRender
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QColor, QVector3D
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QHBoxLayout, QLabel,
                               QListWidget, QListWidgetItem, QMessageBox, QPushButton, QVBoxLayout, QWidget)

from . import build

DESIGN_DIRS = [
    Path(os.environ.get("LOCALAPPDATA", "")) / "GCMC/Saved/JewelryDesigns",
    Path(r"C:\Program Files (x86)\Steam\steamapps\workshop\content\3797790"),
]


class Viewer:
    def __init__(self):
        self.view = Qt3DExtras.Qt3DWindow()
        self.view.defaultFrameGraph().setClearColor(QColor(40, 40, 46))
        self.root = Qt3DCore.QEntity()
        self.view.setRootEntity(self.root)
        cam = self.view.camera()
        cam.lens().setPerspectiveProjection(35, 1.5, 0.1, 10000)
        cam.setUpVector(QVector3D(0, 0, 1))
        self.orbit = Qt3DExtras.QOrbitCameraController(self.root)
        self.orbit.setCamera(cam)
        self.orbit.setLinearSpeed(200)
        self.orbit.setLookSpeed(180)
        self.light = Qt3DCore.QEntity(cam)  # light rides with the camera
        pl = Qt3DRender.QPointLight(self.light)
        pl.setIntensity(1.2)
        self.light.addComponent(pl)
        self.entities = []
        self.tmp = tempfile.TemporaryDirectory(prefix="lapidary_")

    def widget(self):
        return QWidget.createWindowContainer(self.view)

    def show(self, parts, scale):
        for e in self.entities:
            e.setParent(None)
        self.entities = []
        for i, p in enumerate(parts):
            m = p.mesh.copy()
            m.vertices *= scale
            f = Path(self.tmp.name) / f"{i}.obj"
            f.write_text(m.export(file_type="obj", include_normals=True, include_texture=False))
            ent = Qt3DCore.QEntity(self.root)
            mesh = Qt3DRender.QMesh(ent)
            mesh.setSource(QUrl.fromLocalFile(str(f)))
            mat = Qt3DExtras.QPhongMaterial(ent)
            mat.setDiffuse(QColor(*p.rgb))
            mat.setAmbient(QColor(*p.rgb).darker(250))
            mat.setShininess(60)
            ent.addComponent(mesh)
            ent.addComponent(mat)
            self.entities.append(ent)
        if parts:
            v = np.vstack([p.mesh.vertices for p in parts]) * scale
            c = (v.min(0) + v.max(0)) / 2
            r = float(np.ptp(v, 0).max())
            cam = self.view.camera()
            cam.setViewCenter(QVector3D(*c))
            cam.setPosition(QVector3D(c[0] + r * 1.6, c[1] - r * 1.6, c[2] + r * 1.0))

    def set_visible(self, i, on):
        self.entities[i].setEnabled(on)


class Main(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Lapidary export")
        self.resize(1300, 800)
        self.lib = build.Library()
        self.parts, self.info, self.path = [], {}, None

        self.viewer = Viewer()
        side = QVBoxLayout()
        open_btn = QPushButton("Open design...")
        open_btn.clicked.connect(self.pick)
        self.title = QLabel("No design loaded")
        self.title.setWordWrap(True)
        self.size_box = QComboBox()
        self.size_box.addItems(list(build.RING_SIZES_MM))
        self.size_box.setCurrentText("US 7.0")
        self.size_box.currentTextChanged.connect(self.rescale)
        self.scale_box = QDoubleSpinBox()
        self.scale_box.setDecimals(4)
        self.scale_box.setRange(0.01, 100)
        self.scale_box.setSuffix(" mm per game unit")
        self.scale_box.valueChanged.connect(self.refresh_dims)
        self.dims = QLabel("")
        self.list = QListWidget()
        self.list.itemChanged.connect(self.toggle)
        all_btn = QCheckBox("All parts")
        all_btn.setChecked(True)
        all_btn.toggled.connect(self.toggle_all)
        export_btn = QPushButton("Export 3MF...")
        export_btn.clicked.connect(self.export)
        for w in (open_btn, self.title, QLabel("Ring size (inner diameter)"), self.size_box, QLabel("Scale"),
                  self.scale_box, self.dims, all_btn, self.list, export_btn):
            side.addWidget(w)
        lay = QHBoxLayout(self)
        panel = QWidget()
        panel.setLayout(side)
        panel.setFixedWidth(330)
        lay.addWidget(panel)
        lay.addWidget(self.viewer.widget(), 1)

    def pick(self):
        start = next((str(d) for d in DESIGN_DIRS if d.exists() and any(d.rglob("*.gcmdesign"))), str(DESIGN_DIRS[0]))
        f, _ = QFileDialog.getOpenFileName(self, "Open design", start, "Jewelry design (*.gcmdesign)")
        if f:
            self.load(f)

    def load(self, path):
        try:
            self.parts, self.info = build.build(path, self.lib)
        except Exception as e:
            QMessageBox.critical(self, "Can't read design", f"{path}\n\n{e}")
            return
        self.path = Path(path)
        miss = self.info["missing"]
        self.title.setText(f"{self.path.parent.name}/{self.path.name}\n{self.info['type']}, {len(self.parts)} parts"
                           + (f"\nMissing meshes: {', '.join(sorted(set(miss)))}" if miss else ""))
        self.list.blockSignals(True)
        self.list.clear()
        for p in self.parts:
            it = QListWidgetItem(f"{p.name}  ({p.material})")
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Checked)
            self.list.addItem(it)
        self.list.blockSignals(False)
        self.size_box.setEnabled(build.ring_inner_diameter(self.parts) is not None)
        self.rescale()

    def rescale(self, *_):
        d = build.ring_inner_diameter(self.parts) if self.parts else None
        # shortcut: non-ring pieces reuse the ring scale for the chosen size; adjust the scale box by hand for those
        ref = d or 22.075
        self.scale_box.blockSignals(True)
        self.scale_box.setValue(build.RING_SIZES_MM[self.size_box.currentText()] / ref)
        self.scale_box.blockSignals(False)
        self.refresh_dims()

    def refresh_dims(self, *_):
        if not self.parts:
            return
        s = self.scale_box.value()
        v = np.vstack([p.mesh.vertices for p in self.chosen()] or [np.zeros((1, 3))]) * s
        x, y, z = np.ptp(v, 0)
        self.dims.setText(f"Size: {x:.1f} x {y:.1f} x {z:.1f} mm")
        self.viewer.show(self.parts, s)
        for i in range(self.list.count()):
            self.viewer.set_visible(i, self.list.item(i).checkState() == Qt.CheckState.Checked)

    def chosen(self):
        return [p for i, p in enumerate(self.parts) if self.list.item(i).checkState() == Qt.CheckState.Checked]

    def toggle(self, item):
        self.viewer.set_visible(self.list.row(item), item.checkState() == Qt.CheckState.Checked)

    def toggle_all(self, on):
        for i in range(self.list.count()):
            self.list.item(i).setCheckState(Qt.CheckState.Checked if on else Qt.CheckState.Unchecked)

    def export(self):
        parts = self.chosen()
        if not parts:
            return
        stem = self.path.stem if self.path else "design"
        default = str(Path.home() / "Documents" / f"{stem}.3mf")
        f, _ = QFileDialog.getSaveFileName(self, "Export 3MF", default, "3MF (*.3mf)")
        if f:
            build.write_3mf(parts, f, self.scale_box.value())
            QMessageBox.information(self, "Exported", f"{len(parts)} parts written to\n{f}")


def main():
    app = QApplication(sys.argv)
    w = Main()
    w.show()
    if len(sys.argv) > 1:
        w.load(sys.argv[1])
    sys.exit(app.exec())
