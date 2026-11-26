"""Boîtes de dialogue d'exportation PDF et PNG."""
from __future__ import annotations

from PySide6.QtWidgets import (QButtonGroup, QComboBox, QDialog, QDialogButtonBox,
                               QDoubleSpinBox, QFormLayout, QGroupBox, QHBoxLayout, QLabel,
                               QRadioButton, QSpinBox, QStackedWidget, QVBoxLayout, QWidget)

from ..export import (PAPER_FORMATS, PDF_MAX_MM, PdfOptions, PngOptions, pdf_plan, png_size,
                      tree_size_mm)
from ..render import TreeRenderer


def _fmt_cm(mm: float) -> str:
    return f"{mm / 10:.1f}".replace(".", ",") + " cm"


class PngDialog(QDialog):
    def __init__(self, renderer: TreeRenderer, parent=None, last: PngOptions | None = None):
        super().__init__(parent)
        self.setWindowTitle("Exporter en PNG")
        self.renderer = renderer
        tw, th = tree_size_mm(renderer)
        self.tree_mm = (tw, th)
        last = last or PngOptions()

        lay = QVBoxLayout(self)
        info = QLabel(f"Taille de l'arbre à 100 % : {_fmt_cm(tw)} × {_fmt_cm(th)}")
        lay.addWidget(info)

        form = QFormLayout()
        self.dpi = QSpinBox()
        self.dpi.setRange(36, 2400)
        self.dpi.setSingleStep(50)
        self.dpi.setSuffix(" dpi")
        self.dpi.setValue(int(last.dpi))
        self.dpi.setToolTip("300 dpi : impression de qualité. 150 dpi suffisent pour une "
                            "affiche vue à plus d'un mètre.")
        form.addRow("Résolution :", self.dpi)

        box = QGroupBox("Dimensions imprimées")
        bl = QFormLayout(box)
        self.by_scale = QRadioButton("Échelle")
        self.by_width = QRadioButton("Largeur finale")
        grp = QButtonGroup(self)
        grp.addButton(self.by_scale)
        grp.addButton(self.by_width)
        self.scale = QSpinBox()
        self.scale.setRange(5, 2000)
        self.scale.setSuffix(" %")
        self.scale.setValue(int(round(last.scale * 100)))
        self.width_cm = QDoubleSpinBox()
        self.width_cm.setRange(1, 5000)
        self.width_cm.setDecimals(1)
        self.width_cm.setSuffix(" cm")
        self.width_cm.setValue(last.width_mm / 10 if last.width_mm > 0 else round(tw / 10, 1))
        bl.addRow(self.by_scale, self.scale)
        bl.addRow(self.by_width, self.width_cm)
        (self.by_width if last.width_mm > 0 else self.by_scale).setChecked(True)
        form.addRow(box)
        lay.addLayout(form)

        self.summary = QLabel()
        self.summary.setWordWrap(True)
        lay.addWidget(self.summary)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Ok).setText("Exporter…")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        for w in (self.dpi, self.scale, self.width_cm):
            w.valueChanged.connect(self._update)
        for b in (self.by_scale, self.by_width):
            b.toggled.connect(self._update)
        self._update()

    def options(self) -> PngOptions:
        return PngOptions(dpi=float(self.dpi.value()),
                          scale=self.scale.value() / 100.0,
                          width_mm=self.width_cm.value() * 10 if self.by_width.isChecked() else 0.0)

    def _update(self):
        self.scale.setEnabled(self.by_scale.isChecked())
        self.width_cm.setEnabled(self.by_width.isChecked())
        o = self.options()
        w, h, s = png_size(self.renderer, o)
        mpx = w * h / 1e6
        fw, fh = self.tree_mm[0] * s, self.tree_mm[1] * s
        def n(v):
            return f"{v:,.0f}".replace(",", "\u202f")
        txt = (f"Image : <b>{n(w)} × {n(h)} pixels</b> ({n(mpx)} mégapixels)<br>"
               f"Impression : {_fmt_cm(fw)} × {_fmt_cm(fh)} à {o.dpi:.0f} dpi")
        if mpx > 2000:
            txt += "<br><span style='color:#b00'>Image très volumineuse : l'export peut être long.</span>"
        self.summary.setText(txt)


class PdfDialog(QDialog):
    MODES = [("custom", "Page unique à la taille de l'arbre (impression grand format)"),
             ("fit", "Ajuster l'arbre à un format de papier"),
             ("tile", "Mosaïque : découper sur plusieurs pages")]

    def __init__(self, renderer: TreeRenderer, parent=None, last: PdfOptions | None = None):
        super().__init__(parent)
        self.setWindowTitle("Exporter en PDF")
        self.renderer = renderer
        tw, th = tree_size_mm(renderer)
        self.tree_mm = (tw, th)
        last = last or PdfOptions()
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(f"Taille de l'arbre à 100 % : {_fmt_cm(tw)} × {_fmt_cm(th)}\n"
                             "Le PDF est vectoriel : textes, cadres et traits restent nets "
                             "quelle que soit la taille d'impression."))
        form = QFormLayout()
        self.mode = QComboBox()
        for key, label in self.MODES:
            self.mode.addItem(label, key)
        self.mode.setCurrentIndex([k for k, _ in self.MODES].index(last.mode))
        form.addRow("Mise en page :", self.mode)
        lay.addLayout(form)

        self.stack = QStackedWidget()
        # -- page unique
        w1 = QWidget()
        f1 = QFormLayout(w1)
        self.c_by_scale = QRadioButton("Échelle")
        self.c_by_width = QRadioButton("Largeur finale")
        g = QButtonGroup(self)
        g.addButton(self.c_by_scale)
        g.addButton(self.c_by_width)
        self.c_scale = QSpinBox()
        self.c_scale.setRange(5, 2000)
        self.c_scale.setSuffix(" %")
        self.c_scale.setValue(int(round(last.scale * 100)))
        self.c_width = QDoubleSpinBox()
        self.c_width.setRange(1, 5000)
        self.c_width.setDecimals(1)
        self.c_width.setSuffix(" cm")
        self.c_width.setValue(last.width_mm / 10 if last.width_mm > 0 else round(tw / 10, 1))
        (self.c_by_width if last.width_mm > 0 else self.c_by_scale).setChecked(True)
        f1.addRow(self.c_by_scale, self.c_scale)
        f1.addRow(self.c_by_width, self.c_width)
        self.stack.addWidget(w1)
        # -- ajusté / mosaïque (paramètres communs)
        w2 = QWidget()
        f2 = QFormLayout(w2)
        self.paper = QComboBox()
        for name, (pw, ph) in PAPER_FORMATS.items():
            self.paper.addItem(f"{name} ({pw:g} × {ph:g} mm)", name)
        self.paper.addItem("Personnalisé…", "custom")
        idx = self.paper.findData(last.paper)
        self.paper.setCurrentIndex(idx if idx >= 0 else self.paper.findData("A0"))
        self.cust_w = QDoubleSpinBox()
        self.cust_h = QDoubleSpinBox()
        for sb, v in ((self.cust_w, 914.0), (self.cust_h, 1500.0)):
            sb.setRange(50, 5000)
            sb.setSuffix(" mm")
            sb.setValue(v)
        if last.custom_paper:
            self.cust_w.setValue(last.custom_paper[0])
            self.cust_h.setValue(last.custom_paper[1])
        cust = QWidget()
        ch = QHBoxLayout(cust)
        ch.setContentsMargins(0, 0, 0, 0)
        ch.addWidget(self.cust_w)
        ch.addWidget(QLabel("×"))
        ch.addWidget(self.cust_h)
        self.orient = QComboBox()
        for k, lab in (("auto", "Automatique"), ("portrait", "Portrait"), ("landscape", "Paysage")):
            self.orient.addItem(lab, k)
        self.orient.setCurrentIndex(max(0, self.orient.findData(last.orientation)))
        self.margin = QDoubleSpinBox()
        self.margin.setRange(0, 100)
        self.margin.setSuffix(" mm")
        self.margin.setValue(last.margin_mm)
        self.t_scale = QSpinBox()
        self.t_scale.setRange(5, 2000)
        self.t_scale.setSuffix(" %")
        self.t_scale.setValue(int(round(last.scale * 100)))
        self.overlap = QDoubleSpinBox()
        self.overlap.setRange(0, 100)
        self.overlap.setSuffix(" mm")
        self.overlap.setValue(last.overlap_mm)
        f2.addRow("Format :", self.paper)
        f2.addRow("Dimensions :", cust)
        f2.addRow("Orientation :", self.orient)
        f2.addRow("Marges :", self.margin)
        self.lbl_tscale = QLabel("Échelle :")
        self.lbl_overlap = QLabel("Recouvrement :")
        f2.addRow(self.lbl_tscale, self.t_scale)
        f2.addRow(self.lbl_overlap, self.overlap)
        self.cust_row = cust
        self.stack.addWidget(w2)
        lay.addWidget(self.stack)

        self.summary = QLabel()
        self.summary.setWordWrap(True)
        lay.addWidget(self.summary)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Ok).setText("Exporter…")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        self.ok_button = bb.button(QDialogButtonBox.StandardButton.Ok)
        lay.addWidget(bb)

        self.mode.currentIndexChanged.connect(self._update)
        for w in (self.c_scale, self.c_width, self.cust_w, self.cust_h, self.margin,
                  self.t_scale, self.overlap):
            w.valueChanged.connect(self._update)
        for w in (self.paper, self.orient):
            w.currentIndexChanged.connect(self._update)
        for b in (self.c_by_scale, self.c_by_width):
            b.toggled.connect(self._update)
        self._update()

    def options(self) -> PdfOptions:
        mode = self.mode.currentData()
        o = PdfOptions(mode=mode, margin_mm=self.margin.value() if mode != "custom" else 10.0,
                       paper=self.paper.currentData(), orientation=self.orient.currentData(),
                       overlap_mm=self.overlap.value(),
                       custom_paper=(self.cust_w.value(), self.cust_h.value()))
        if mode == "custom":
            o.scale = self.c_scale.value() / 100
            o.width_mm = self.c_width.value() * 10 if self.c_by_width.isChecked() else 0.0
        elif mode == "tile":
            o.scale = self.t_scale.value() / 100
        return o

    def _update(self):
        mode = self.mode.currentData()
        self.stack.setCurrentIndex(0 if mode == "custom" else 1)
        self.c_scale.setEnabled(self.c_by_scale.isChecked())
        self.c_width.setEnabled(self.c_by_width.isChecked())
        self.cust_row.setEnabled(self.paper.currentData() == "custom")
        tile = mode == "tile"
        for w in (self.t_scale, self.overlap, self.lbl_tscale, self.lbl_overlap):
            w.setVisible(tile)
        o = self.options()
        plan = pdf_plan(self.renderer, o)
        fw, fh = plan["final_mm"]
        n = len(plan["pages"])
        txt = f"Arbre imprimé : <b>{_fmt_cm(fw)} × {_fmt_cm(fh)}</b> (échelle {plan['scale'] * 100:.0f} %)"
        pw, ph = plan["pages"][0][0]
        txt += f"<br>Page : {pw:.0f} × {ph:.0f} mm"
        if n > 1:
            rows, cols = plan["grid"]
            txt += f" — {n} pages ({rows} ligne(s) × {cols} colonne(s))"
        ok = True
        if pw > PDF_MAX_MM or ph > PDF_MAX_MM:
            txt += ("<br><span style='color:#b00'>Page supérieure à 5,08 m : certains lecteurs PDF "
                    "ne l'afficheront pas. Réduisez l'échelle ou utilisez la mosaïque.</span>")
        if n > 400:
            txt += "<br><span style='color:#b00'>Trop de pages : augmentez le format ou réduisez l'échelle.</span>"
            ok = False
        self.summary.setText(txt)
        self.ok_button.setEnabled(ok)
