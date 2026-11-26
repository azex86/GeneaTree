"""Zone de prévisualisation interactive : zoom, déplacement, ajustement."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QTransform
from PySide6.QtWidgets import QMenu, QWidget

from ..render import TreeRenderer

MIN_SCALE = 0.005
MAX_SCALE = 12.0


class TreeView(QWidget):
    zoomChanged = Signal(float)
    rootRequested = Signal(str, bool)      # pid, fratrie
    hovered = Signal(str)                  # pid ou ""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.renderer: TreeRenderer | None = None
        self.scale = 1.0
        self.tx = 0.0
        self.ty = 0.0
        self._drag: QPointF | None = None
        self._hover_pid = ""
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)
        self.setMinimumSize(300, 200)
        self.outside = QColor(118, 118, 118)
        self.placeholder = ("Importez un fichier GEDCOM puis choisissez une racine\n"
                            "pour générer l'arbre.")

    # -- données -------------------------------------------------------------
    def set_renderer(self, renderer: TreeRenderer | None, keep_view: bool = False):
        self.renderer = renderer
        if renderer is not None and not keep_view:
            self.fit()
        self.update()

    def refresh(self):
        self.update()

    # -- transformation ------------------------------------------------------
    def transform(self) -> QTransform:
        t = QTransform()
        t.translate(self.tx, self.ty)
        t.scale(self.scale, self.scale)
        return t

    def to_scene(self, pt: QPointF) -> QPointF:
        return QPointF((pt.x() - self.tx) / self.scale, (pt.y() - self.ty) / self.scale)

    def set_scale(self, s: float, anchor: QPointF | None = None):
        s = max(MIN_SCALE, min(MAX_SCALE, s))
        if anchor is None:
            anchor = QPointF(self.width() / 2, self.height() / 2)
        sp = self.to_scene(anchor)
        self.scale = s
        self.tx = anchor.x() - sp.x() * s
        self.ty = anchor.y() - sp.y() * s
        self.zoomChanged.emit(self.scale)
        self.update()

    def zoom_in(self):
        self.set_scale(self.scale * 1.25)

    def zoom_out(self):
        self.set_scale(self.scale / 1.25)

    def zoom_100(self):
        self.set_scale(self.logicalDpiX() / 72.0)

    def fit(self):
        """Affiche l'arbre dans son intégralité."""
        if not self.renderer:
            return
        page = self.renderer.page_rect
        w, h = max(1, self.width()), max(1, self.height())
        s = min(w / page.width(), h / page.height()) * 0.97
        s = max(MIN_SCALE, min(MAX_SCALE, s))
        self.scale = s
        self.tx = (w - page.width() * s) / 2 - page.left() * s
        self.ty = (h - page.height() * s) / 2 - page.top() * s
        self.zoomChanged.emit(self.scale)
        self.update()

    def center_on_root(self):
        """Recentre la vue sur la racine, à une échelle lisible."""
        if not self.renderer:
            return
        cards = [c for c in self.renderer.scene.cards if c.role == "root"]
        if not cards:
            self.fit()
            return
        x0 = min(c.x for c in cards)
        x1 = max(c.x + c.w for c in cards)
        y0 = min(c.y for c in cards)
        y1 = max(c.y + c.h for c in cards)
        target = self.logicalDpiX() / 72.0 * 1.1
        if self.scale < target * 0.5 or self.scale > target * 3:
            self.scale = target
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        self.tx = self.width() / 2 - cx * self.scale
        self.ty = self.height() / 2 - cy * self.scale
        self.zoomChanged.emit(self.scale)
        self.update()

    # -- rendu ---------------------------------------------------------------
    def paintEvent(self, ev):
        p = QPainter(self)
        r = ev.rect()
        p.fillRect(r, self.outside)
        if not self.renderer:
            p.setPen(QColor(235, 235, 235))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.placeholder)
            p.end()
            return
        p.setTransform(self.transform())
        inv = self.transform().inverted()[0]
        visible = inv.mapRect(QRectF(r)).adjusted(-4, -4, 4, 4)
        p.setClipRect(visible)
        dpr = self.devicePixelRatioF()
        self.renderer.paint(p, visible, self.scale * dpr)
        p.end()

    # -- interactions ----------------------------------------------------------
    def wheelEvent(self, ev):
        delta = ev.angleDelta().y() or ev.angleDelta().x()
        if delta == 0:
            return
        if ev.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            self._pan(delta / 2, 0)
            return
        factor = 1.0015 ** delta
        self.set_scale(self.scale * factor, ev.position())

    def mousePressEvent(self, ev):
        if ev.button() in (Qt.MouseButton.LeftButton, Qt.MouseButton.MiddleButton):
            self._drag = ev.position()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, ev):
        if self._drag is not None:
            d = ev.position() - self._drag
            self._drag = ev.position()
            self._pan(d.x(), d.y())
            return
        if self.renderer:
            sp = self.to_scene(ev.position())
            c = self.renderer.card_at(sp.x(), sp.y())
            pid = c.pid if c else ""
            if pid != self._hover_pid:
                self._hover_pid = pid
                self.hovered.emit(pid)
                self.setCursor(Qt.CursorShape.PointingHandCursor if pid else Qt.CursorShape.ArrowCursor)

    def mouseReleaseEvent(self, ev):
        if self._drag is not None:
            self._drag = None
            self.setCursor(Qt.CursorShape.ArrowCursor)

    def mouseDoubleClickEvent(self, ev):
        if not self.renderer:
            return
        sp = self.to_scene(ev.position())
        c = self.renderer.card_at(sp.x(), sp.y())
        if c:
            self.rootRequested.emit(c.pid, False)

    def contextMenuEvent(self, ev):
        if not self.renderer:
            return
        sp = self.to_scene(QPointF(ev.pos()))
        c = self.renderer.card_at(sp.x(), sp.y())
        menu = QMenu(self)
        if c:
            name = self.renderer.db.persons[c.pid].full_name()
            menu.addAction(f"Prendre « {name} » comme racine",
                           lambda: self.rootRequested.emit(c.pid, False))
            menu.addAction("Prendre sa fratrie comme racine",
                           lambda: self.rootRequested.emit(c.pid, True))
            menu.addSeparator()
        menu.addAction("Afficher tout l'arbre", self.fit)
        menu.addAction("Recentrer sur la racine", self.center_on_root)
        menu.exec(ev.globalPos())

    def keyPressEvent(self, ev):
        k = ev.key()
        step = 60
        if k in (Qt.Key.Key_Plus, Qt.Key.Key_Equal):
            self.zoom_in()
        elif k == Qt.Key.Key_Minus:
            self.zoom_out()
        elif k == Qt.Key.Key_0:
            self.fit()
        elif k == Qt.Key.Key_C:
            self.center_on_root()
        elif k == Qt.Key.Key_Left:
            self._pan(step, 0)
        elif k == Qt.Key.Key_Right:
            self._pan(-step, 0)
        elif k == Qt.Key.Key_Up:
            self._pan(0, step)
        elif k == Qt.Key.Key_Down:
            self._pan(0, -step)
        else:
            super().keyPressEvent(ev)

    def _pan(self, dx: float, dy: float):
        self.tx += dx
        self.ty += dy
        idx, idy = int(round(dx)), int(round(dy))
        # décalage du contenu déjà dessiné : seules les zones découvertes sont redessinées
        if idx == dx and idy == dy and abs(idx) < self.width() and abs(idy) < self.height():
            self.scroll(idx, idy)
        else:
            self.update()

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        if self.renderer and ev.oldSize().width() <= 0:
            self.fit()
