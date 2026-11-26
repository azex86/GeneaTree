"""Fenêtre principale : paramétrage, prévisualisation et exportation."""
from __future__ import annotations

import os
import re
import sys
import time
import traceback

from PySide6.QtCore import QSettings, QSize, Qt, QTimer
from PySide6.QtGui import QAction, QColor, QIcon, QKeySequence, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QComboBox, QFileDialog,
                               QFormLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QMainWindow, QMessageBox,
                               QProgressDialog, QPushButton, QRadioButton, QScrollArea,
                               QSizePolicy, QSpinBox, QSplitter, QToolBar, QVBoxLayout, QWidget)

from .. import __version__
from ..cardtext import TextOptions
from ..export import ExportCancelled, PdfOptions, PngOptions, export_pdf, export_png
from ..gedcom import load_gedcom, resolve_photos
from ..model import Database, fold
from ..pipeline import build_scene
from ..render import PhotoCache, TreeRenderer
from ..selection import Params
from ..themes import THEMES
from .export_dialogs import PdfDialog, PngDialog
from .tree_view import TreeView

MAX_LIST = 3000


def make_icon() -> QIcon:
    pm = QPixmap(128, 128)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setBrush(QColor(214, 184, 136))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawRoundedRect(4, 4, 120, 120, 22, 22)
    p.setPen(QPen(QColor(70, 50, 28), 5))
    p.drawLine(34, 46, 34, 60)
    p.drawLine(94, 46, 94, 60)
    p.drawLine(34, 60, 94, 60)
    p.drawLine(64, 60, 64, 80)
    p.setPen(QPen(QColor(70, 50, 28), 3))
    p.setBrush(QColor(250, 243, 225))
    p.drawRoundedRect(12, 20, 44, 28, 6, 6)
    p.drawRoundedRect(72, 20, 44, 28, 6, 6)
    p.drawRoundedRect(40, 80, 48, 30, 6, 6)
    p.end()
    return QIcon(pm)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("GeneaTree — arbres généalogiques")
        self.setWindowIcon(make_icon())
        self.settings = QSettings("GeneaTree", "GeneaTree")
        self.db: Database | None = None
        self.renderer: TreeRenderer | None = None
        self.photos = PhotoCache()
        self.root_pid: str | None = None
        self.extra_media: list[str] = []
        self.last_pdf = PdfOptions()
        self.last_png = PngOptions()
        self._sorted_people: list[tuple[str, str, str]] = []
        self._auto_timer = QTimer(self)
        self._auto_timer.setSingleShot(True)
        self._auto_timer.setInterval(250)
        self._auto_timer.timeout.connect(self.generate)
        self._filter_timer = QTimer(self)
        self._filter_timer.setSingleShot(True)
        self._filter_timer.setInterval(150)
        self._filter_timer.timeout.connect(self._apply_filter)

        self.view = TreeView()
        self.view.zoomChanged.connect(self._on_zoom)
        self.view.rootRequested.connect(self._on_root_requested)
        self.view.hovered.connect(self._on_hover)

        panel = self._build_panel()
        scroll = QScrollArea()
        scroll.setWidget(panel)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setMinimumWidth(panel.minimumSizeHint().width()
                               + scroll.verticalScrollBar().sizeHint().width()
                               + 2 * scroll.frameWidth() + 4)

        split = QSplitter()
        split.addWidget(scroll)
        split.addWidget(self.view)
        split.setStretchFactor(0, 0)
        split.setStretchFactor(1, 1)
        split.setSizes([360, 1100])
        self.setCentralWidget(split)
        self._build_toolbar()
        self.zoom_label = QLabel()
        self.count_label = QLabel()
        self.statusBar().addPermanentWidget(self.count_label)
        self.statusBar().addPermanentWidget(self.zoom_label)
        self.statusBar().showMessage("Importez un fichier GEDCOM pour commencer.")
        self._restore_settings()
        self._update_enabled()
        self.resize(1450, 900)

    # ------------------------------------------------------------------ UI
    def _build_toolbar(self):
        tb = QToolBar("Navigation")
        tb.setIconSize(QSize(20, 20))
        tb.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.addToolBar(tb)

        def act(text, icon, slot, shortcut=None, tip=None):
            a = QAction(QIcon.fromTheme(icon), text, self)
            a.triggered.connect(slot)
            if shortcut:
                a.setShortcut(QKeySequence(shortcut))
            if tip:
                a.setToolTip(tip)
            tb.addAction(a)
            return a

        self.act_open = act("Importer…", "document-open", self.open_file, "Ctrl+O",
                            "Importer un fichier GEDCOM (Ctrl+O)")
        tb.addSeparator()
        self.act_zin = act("Zoom +", "zoom-in", self.view.zoom_in, "Ctrl++")
        self.act_zout = act("Zoom −", "zoom-out", self.view.zoom_out, "Ctrl+-")
        self.act_z100 = act("100 %", "zoom-original", self.view.zoom_100, "Ctrl+1",
                            "Taille réelle d'impression (100 %)")
        self.act_fit = act("Tout afficher", "zoom-fit-best", self.view.fit, "Ctrl+0",
                           "Ajuster l'arbre entier à la fenêtre (Ctrl+0)")
        self.act_center = act("Recentrer", "go-home", self.view.center_on_root, "Ctrl+R",
                              "Recentrer la vue sur la racine (Ctrl+R)")
        tb.addSeparator()
        self.act_pdf = act("PDF…", "application-pdf", self.export_pdf, "Ctrl+P",
                           "Exporter en PDF (Ctrl+P)")
        self.act_png = act("PNG…", "image-x-generic", self.export_png, "Ctrl+E",
                           "Exporter en PNG (Ctrl+E)")

    def _build_panel(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)

        # --- fichier
        g_file = QGroupBox("1. Fichier généalogique")
        fl = QVBoxLayout(g_file)
        b_open = QPushButton(QIcon.fromTheme("document-open"), "Importer un fichier GEDCOM…")
        b_open.setToolTip("Fichiers .ged / .gedcom exportés depuis Geneanet, Généatique, Heredis…\n"
                          "ou archive .zip contenant le fichier GEDCOM et les photos.")
        b_open.clicked.connect(lambda: self.open_file())
        self.file_label = QLabel("Aucun fichier chargé.")
        self.file_label.setWordWrap(True)
        b_media = QPushButton("Dossier des photos…")
        b_media.setToolTip("Dossier supplémentaire où rechercher les photos référencées\n"
                           "dans le fichier GEDCOM (recherche par nom de fichier).")
        b_media.clicked.connect(self.choose_media_dir)
        self.b_media = b_media
        fl.addWidget(b_open)
        fl.addWidget(self.file_label)
        fl.addWidget(b_media)
        lay.addWidget(g_file)

        # --- racine
        g_root = QGroupBox("2. Racine de l'arbre")
        rl = QVBoxLayout(g_root)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Rechercher (nom, prénom, année)…")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(lambda: self._filter_timer.start())
        self.people = QListWidget()
        self.people.setMinimumHeight(180)
        self.people.currentItemChanged.connect(self._on_person_selected)
        self.match_label = QLabel()
        self.match_label.setStyleSheet("color: gray;")
        mode = QHBoxLayout()
        self.rb_person = QRadioButton("Une personne")
        self.rb_sibs = QRadioButton("Sa fratrie")
        self.rb_sibs.setToolTip("Tous les enfants ayant exactement les deux mêmes parents connus\n"
                                "(génération 0).")
        self.rb_person.setChecked(True)
        grp = QButtonGroup(self)
        grp.addButton(self.rb_person)
        grp.addButton(self.rb_sibs)
        self.rb_person.toggled.connect(self._root_changed)
        mode.addWidget(self.rb_person)
        mode.addWidget(self.rb_sibs)
        self.root_label = QLabel("Racine : —")
        self.root_label.setWordWrap(True)
        self.root_label.setStyleSheet("font-weight: bold;")
        rl.addWidget(self.search)
        rl.addWidget(self.people, 1)
        rl.addWidget(self.match_label)
        rl.addLayout(mode)
        rl.addWidget(self.root_label)
        lay.addWidget(g_root, 1)

        # --- générations
        g_gen = QGroupBox("3. Générations")
        gl = QFormLayout(g_gen)
        self.sp_asc = QSpinBox()
        self.sp_asc.setRange(0, 40)
        self.sp_asc.setValue(3)
        self.sp_asc.setToolTip("0 : aucun ascendant ; 1 : parents ; 2 : grands-parents ; …")
        self.sp_desc = QSpinBox()
        self.sp_desc.setRange(0, 40)
        self.sp_desc.setValue(2)
        self.sp_desc.setToolTip("0 : aucun descendant ; 1 : enfants ; 2 : petits-enfants ; …")
        self.sp_par = QSpinBox()
        self.sp_par.setRange(0, 39)
        self.sp_par.setValue(0)
        self.sp_par.setToolTip(
            "Nombre de générations à remonter au-dessus des parents de la racine pour\n"
            "identifier les ancêtres communs dont tous les descendants sont affichés.\n"
            "0 : famille directe uniquement\n"
            "1 : descendants des grands-parents (oncles, tantes, cousins germains)\n"
            "2 : descendants des arrière-grands-parents (cousins issus de germains)…\n"
            "Limité par le nombre de générations ascendantes et descendantes.")
        gl.addRow("Ascendantes :", self.sp_asc)
        gl.addRow("Descendantes :", self.sp_desc)
        gl.addRow("Branches parallèles :", self.sp_par)
        self.par_hint = QLabel()
        self.par_hint.setWordWrap(True)
        self.par_hint.setStyleSheet("color: gray;")
        gl.addRow(self.par_hint)
        for sb in (self.sp_asc, self.sp_desc, self.sp_par):
            sb.valueChanged.connect(self._params_changed)
        lay.addWidget(g_gen)

        # --- affichage
        g_disp = QGroupBox("4. Affichage")
        dl = QFormLayout(g_disp)
        self.cb_secondary = QCheckBox("Unions secondaires des ascendants")
        self.cb_secondary.setChecked(True)
        self.cb_photos = QCheckBox("Photographies")
        self.cb_photos.setChecked(True)
        self.cb_short = QCheckBox("Mois abrégés dans les fiches")
        self.cmb_place = QComboBox()
        self.cmb_place.addItem("Commune", "city")
        self.cmb_place.addItem("Commune (département)", "city_dept")
        self.cmb_place.addItem("Lieu complet", "full")
        self.cmb_theme = QComboBox()
        for t in THEMES.values():
            self.cmb_theme.addItem(t.label, t.key)
        self.cmb_theme.currentIndexChanged.connect(self._theme_changed)
        for cb in (self.cb_secondary, self.cb_photos, self.cb_short):
            cb.toggled.connect(self._params_changed)
        self.cmb_place.currentIndexChanged.connect(self._params_changed)
        dl.addRow(self.cb_secondary)
        dl.addRow(self.cb_photos)
        dl.addRow(self.cb_short)
        dl.addRow("Lieux :", self.cmb_place)
        dl.addRow("Thème :", self.cmb_theme)
        lay.addWidget(g_disp)

        self.cb_auto = QCheckBox("Actualiser automatiquement")
        self.cb_auto.setChecked(True)
        self.b_generate = QPushButton(QIcon.fromTheme("view-refresh"), "Générer / actualiser l'arbre")
        self.b_generate.setDefault(True)
        self.b_generate.setMinimumHeight(34)
        self.b_generate.clicked.connect(self.generate)
        lay.addWidget(self.cb_auto)
        lay.addWidget(self.b_generate)

        # --- export
        g_exp = QGroupBox("5. Exportation")
        el = QHBoxLayout(g_exp)
        self.b_pdf = QPushButton(QIcon.fromTheme("application-pdf"), "Exporter en PDF…")
        self.b_png = QPushButton(QIcon.fromTheme("image-x-generic"), "Exporter en PNG…")
        self.b_pdf.clicked.connect(self.export_pdf)
        self.b_png.clicked.connect(self.export_png)
        el.addWidget(self.b_pdf)
        el.addWidget(self.b_png)
        lay.addWidget(g_exp)
        return w

    # ------------------------------------------------------------ réglages
    def _restore_settings(self):
        s = self.settings
        self.sp_asc.setValue(int(s.value("asc", 3)))
        self.sp_desc.setValue(int(s.value("desc", 2)))
        self.sp_par.setValue(int(s.value("parallel", 0)))
        self.cb_secondary.setChecked(s.value("secondary", "true") in ("true", True))
        self.cb_photos.setChecked(s.value("photos", "true") in ("true", True))
        self.cb_short.setChecked(s.value("short_dates", "false") in ("true", True))
        i = self.cmb_place.findData(s.value("place", "city"))
        self.cmb_place.setCurrentIndex(max(0, i))
        i = self.cmb_theme.findData(s.value("theme", "linen"))
        self.cmb_theme.setCurrentIndex(max(0, i))
        self._update_par_hint()

    def _save_settings(self):
        s = self.settings
        s.setValue("asc", self.sp_asc.value())
        s.setValue("desc", self.sp_desc.value())
        s.setValue("parallel", self.sp_par.value())
        s.setValue("secondary", self.cb_secondary.isChecked())
        s.setValue("photos", self.cb_photos.isChecked())
        s.setValue("short_dates", self.cb_short.isChecked())
        s.setValue("place", self.cmb_place.currentData())
        s.setValue("theme", self.cmb_theme.currentData())

    def closeEvent(self, ev):
        self._save_settings()
        super().closeEvent(ev)

    def _update_enabled(self):
        has_tree = self.renderer is not None
        for w in (self.b_pdf, self.b_png, self.act_pdf, self.act_png, self.act_fit,
                  self.act_center, self.act_zin, self.act_zout, self.act_z100):
            w.setEnabled(has_tree)
        self.b_generate.setEnabled(self.db is not None and self.root_pid is not None)
        self.b_media.setEnabled(self.db is not None)

    # ------------------------------------------------------------- fichier
    def open_file(self, path: str | None = None):
        if not path:
            start = self.settings.value("last_dir", os.path.expanduser("~"))
            path, _ = QFileDialog.getOpenFileName(
                self, "Importer un fichier généalogique", start,
                "Fichiers GEDCOM (*.ged *.gedcom *.GED *.zip *.gdz);;Tous les fichiers (*)")
            if not path:
                return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            db = load_gedcom(path, self.extra_media)
        except Exception as e:  # noqa: BLE001
            QApplication.restoreOverrideCursor()
            QMessageBox.critical(self, "Import impossible",
                                 f"Le fichier n'a pas pu être lu :\n{e}")
            return
        QApplication.restoreOverrideCursor()
        if not db.persons:
            QMessageBox.warning(self, "Fichier vide", "Aucun individu trouvé dans ce fichier.")
            return
        self.settings.setValue("last_dir", os.path.dirname(path))
        self.db = db
        self.photos.clear()
        self.renderer = None
        self.view.set_renderer(None)
        soft = f" — {db.software}" if db.software else ""
        self.file_label.setText(f"<b>{os.path.basename(path)}</b>{soft}<br>{db.stats()}<br>"
                                f"<span style='color:gray'>{'; '.join(db.warnings)}</span>")
        self.setWindowTitle(f"GeneaTree — {os.path.basename(path)}")
        self._index_people()
        self.root_pid = None
        self.search.clear()
        self._apply_filter()
        first = next(iter(db.persons))
        self._select_in_list(first)
        self._update_enabled()

    def choose_media_dir(self):
        if not self.db:
            return
        d = QFileDialog.getExistingDirectory(self, "Dossier des photos",
                                             os.path.dirname(self.db.source_path))
        if not d:
            return
        self.extra_media = [d]
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        resolve_photos(self.db, self.extra_media)
        QApplication.restoreOverrideCursor()
        self.photos.clear()
        self.file_label.setText(self.file_label.text().split("<br>")[0] + "<br>" + self.db.stats())
        self.generate()

    # ------------------------------------------------------- liste/racine
    def _index_people(self):
        db = self.db
        items = []
        for pid, p in db.persons.items():
            label = p.list_label()
            key = fold(f"{p.surname} {p.given} {p.birth_year() or ''} {p.death_year() or ''} {pid}")
            sort = (fold(p.surname or "~"), fold(p.given), p.birth_year() or 0)
            items.append((sort, pid, label, key))
        items.sort()
        self._sorted_people = [(pid, label, key) for _, pid, label, key in items]

    def _apply_filter(self):
        terms = fold(self.search.text()).split()
        self.people.blockSignals(True)
        self.people.clear()
        n = 0
        total = 0
        for pid, label, key in self._sorted_people:
            if all(t in key for t in terms):
                total += 1
                if n < MAX_LIST:
                    it = QListWidgetItem(label)
                    it.setData(Qt.ItemDataRole.UserRole, pid)
                    self.people.addItem(it)
                    if pid == self.root_pid:
                        self.people.setCurrentItem(it)
                    n += 1
        self.people.blockSignals(False)
        more = f" (affichage des {MAX_LIST} premiers)" if total > MAX_LIST else ""
        self.match_label.setText(f"{total} personne(s){more}" if self.db else "")

    def _select_in_list(self, pid: str):
        for i in range(self.people.count()):
            it = self.people.item(i)
            if it.data(Qt.ItemDataRole.UserRole) == pid:
                self.people.setCurrentItem(it)
                self.people.scrollToItem(it)
                return
        # pas dans la liste filtrée : on choisit directement
        self.root_pid = pid
        self._root_changed()

    def _on_person_selected(self, cur, _prev=None):
        if cur is None:
            return
        self.root_pid = cur.data(Qt.ItemDataRole.UserRole)
        self._root_changed()

    def _on_root_requested(self, pid: str, siblings: bool):
        self.search.clear()
        self._apply_filter()
        self.rb_sibs.blockSignals(True)
        self.rb_person.blockSignals(True)
        (self.rb_sibs if siblings else self.rb_person).setChecked(True)
        self.rb_sibs.blockSignals(False)
        self.rb_person.blockSignals(False)
        self._select_in_list(pid)
        if self.root_pid != pid:
            self.root_pid = pid
            self._root_changed()
        self.generate()

    def root_ids(self) -> list[str]:
        if not self.db or not self.root_pid:
            return []
        if self.rb_sibs.isChecked():
            return self.db.full_siblings(self.root_pid)
        return [self.root_pid]

    def _root_changed(self, *_):
        ids = self.root_ids()
        if not ids:
            self.root_label.setText("Racine : —")
        elif len(ids) == 1:
            p = self.db.persons[ids[0]]
            extra = ""
            if self.rb_sibs.isChecked():
                extra = " (aucun frère ou sœur ayant les deux mêmes parents connus)"
            self.root_label.setText(f"Racine : {p.list_label()}{extra}")
        else:
            names = ", ".join(self.db.persons[i].given or "?" for i in ids)
            self.root_label.setText(f"Fratrie ({len(ids)}) : {names}")
        self._update_enabled()
        self._params_changed()

    # ------------------------------------------------------------ génération
    def _update_par_hint(self):
        asc = self.sp_asc.value()
        par = self.sp_par.value()
        if par == 0:
            txt = "Famille directe uniquement."
        else:
            eff = min(par, asc - 1)
            if eff < 1:
                txt = "Aucun ancêtre commun affiché : augmentez les générations ascendantes."
            else:
                names = {1: "grands-parents", 2: "arrière-grands-parents"}
                who = names.get(eff, f"ancêtres de génération {eff + 1}")
                txt = f"Descendants des {who} affichés."
                if eff < par:
                    txt += f" (limité à {eff} par les générations ascendantes)"
        self.par_hint.setText(txt)

    def _params_changed(self, *_):
        self._update_par_hint()
        if self.cb_auto.isChecked() and self.db and self.root_pid:
            self._auto_timer.start()

    def text_options(self) -> TextOptions:
        return TextOptions(place_mode=self.cmb_place.currentData(),
                           show_photos=self.cb_photos.isChecked(),
                           date_short=self.cb_short.isChecked())

    def params(self) -> Params:
        return Params(root_ids=self.root_ids(), ascending=self.sp_asc.value(),
                      descending=self.sp_desc.value(), parallel=self.sp_par.value(),
                      secondary_unions=self.cb_secondary.isChecked())

    def current_theme(self):
        return THEMES[self.cmb_theme.currentData()]

    def generate(self):
        self._auto_timer.stop()
        if not self.db or not self.root_pid:
            return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        t0 = time.perf_counter()
        try:
            opts = self.text_options()
            prev_roots = self.renderer.scene.root_ids if self.renderer else None
            sel, scene = build_scene(self.db, self.params(), opts)
            renderer = TreeRenderer(scene, self.db, self.current_theme(), opts, self.photos)
        except Exception as e:  # noqa: BLE001
            QApplication.restoreOverrideCursor()
            traceback.print_exc()
            QMessageBox.critical(self, "Erreur", f"La génération de l'arbre a échoué :\n{e}")
            return
        same_root = prev_roots == scene.root_ids
        self.renderer = renderer
        self.view.set_renderer(renderer, keep_view=same_root)
        if not same_root:
            self.view.fit()
        dt = time.perf_counter() - t0
        QApplication.restoreOverrideCursor()
        n = len(scene.cards)
        self.count_label.setText(f"{n} fiches · {len(sel.persons)} personnes")
        w_mm = renderer.page_rect.width() * 25.4 / 72 / 10
        h_mm = renderer.page_rect.height() * 25.4 / 72 / 10
        self.statusBar().showMessage(
            f"Arbre généré en {dt:.2f} s — taille à 100 % : {w_mm:.0f} × {h_mm:.0f} cm", 8000)
        self._update_enabled()

    def _theme_changed(self, *_):
        if self.renderer:
            self.renderer.set_theme(self.current_theme())
            self.view.refresh()

    # ---------------------------------------------------------------- vue
    def _on_zoom(self, s: float):
        pct = s / (self.view.logicalDpiX() / 72.0) * 100
        self.zoom_label.setText(f"Zoom : {pct:.0f} %")

    def _on_hover(self, pid: str):
        if pid and self.db:
            p = self.db.persons[pid]
            self.statusBar().showMessage(
                f"{p.list_label()} — double-clic : prendre comme racine ; clic droit : menu")
        else:
            self.statusBar().clearMessage()

    # ------------------------------------------------------------- export
    def _default_name(self, ext: str) -> str:
        ids = self.renderer.scene.root_ids if self.renderer else []
        name = "arbre"
        if ids and self.db:
            p = self.db.persons[ids[0]]
            name = "arbre_" + "_".join(x for x in (p.surname, p.given.split(" ")[0]) if x)
        name = re.sub(r"[^\w\-]+", "_", name)
        d = self.settings.value("export_dir", os.path.expanduser("~"))
        return os.path.join(d, f"{name}.{ext}")

    def _progress(self, title: str):
        dlg = QProgressDialog(title, "Annuler", 0, 1000, self)
        dlg.setWindowTitle("Exportation")
        dlg.setWindowModality(Qt.WindowModality.WindowModal)
        dlg.setMinimumDuration(0)
        dlg.setValue(0)

        def cb(f: float) -> bool:
            dlg.setValue(int(f * 1000))
            QApplication.processEvents()
            return not dlg.wasCanceled()
        return dlg, cb

    def export_pdf(self):
        if not self.renderer:
            return
        dlg = PdfDialog(self.renderer, self, self.last_pdf)
        if dlg.exec() != PdfDialog.DialogCode.Accepted:
            return
        opts = dlg.options()
        self.last_pdf = opts
        path, _ = QFileDialog.getSaveFileName(self, "Exporter en PDF", self._default_name("pdf"),
                                              "Documents PDF (*.pdf)")
        if not path:
            return
        if not path.lower().endswith(".pdf"):
            path += ".pdf"
        self.settings.setValue("export_dir", os.path.dirname(path))
        prog, cb = self._progress("Création du PDF…")
        try:
            n = export_pdf(self.renderer, path, opts, cb)
        except ExportCancelled:
            prog.close()
            _remove(path)
            self.statusBar().showMessage("Export PDF annulé.", 5000)
            return
        except Exception as e:  # noqa: BLE001
            prog.close()
            traceback.print_exc()
            QMessageBox.critical(self, "Export impossible", str(e))
            return
        prog.close()
        self.statusBar().showMessage(f"PDF enregistré ({n} page(s)) : {path}", 10000)

    def export_png(self):
        if not self.renderer:
            return
        dlg = PngDialog(self.renderer, self, self.last_png)
        if dlg.exec() != PngDialog.DialogCode.Accepted:
            return
        opts = dlg.options()
        self.last_png = opts
        path, _ = QFileDialog.getSaveFileName(self, "Exporter en PNG", self._default_name("png"),
                                              "Images PNG (*.png)")
        if not path:
            return
        if not path.lower().endswith(".png"):
            path += ".png"
        self.settings.setValue("export_dir", os.path.dirname(path))
        prog, cb = self._progress("Création de l'image PNG…")
        try:
            w, h = export_png(self.renderer, path, opts, cb)
        except ExportCancelled:
            prog.close()
            _remove(path)
            self.statusBar().showMessage("Export PNG annulé.", 5000)
            return
        except Exception as e:  # noqa: BLE001
            prog.close()
            traceback.print_exc()
            QMessageBox.critical(self, "Export impossible", str(e))
            return
        prog.close()
        self.statusBar().showMessage(f"PNG enregistré ({w} × {h} px, {opts.dpi:.0f} dpi) : {path}", 10000)


def _remove(path: str):
    try:
        os.remove(path)
    except OSError:
        pass


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv if argv is None else argv
    app = QApplication(argv)
    app.setApplicationName("GeneaTree")
    app.setApplicationDisplayName("GeneaTree")
    app.setDesktopFileName("geneatree")
    app.setApplicationVersion(__version__)
    win = MainWindow()
    win.show()
    files = [a for a in argv[1:] if not a.startswith("-")]
    if files:
        QTimer.singleShot(0, lambda: win.open_file(files[0]))
    return app.exec()
