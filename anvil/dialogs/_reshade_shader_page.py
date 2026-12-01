"""ReShade-Assistent: Seite „Shader“ -- Auswahl wie im offiziellen Installer."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QHBoxLayout, QHeaderView, QLabel, QPushButton, QTreeWidget, QTreeWidgetItem,
    QVBoxLayout, QWidget,
)

from anvil.core import reshade_shaders as rs
from anvil.core.translator import tr
from anvil.styles.dark_theme import theme_color

_SPALTE_NAME, _SPALTE_STATUS = 0, 1
# Laufende Arbeiten -- leben bis zu ihrem Ende, auch wenn der Assistent zu ist
_LAUFEND: set = set()


def busy(binary_dir: Path) -> bool:
    """Läuft für diesen Spielordner gerade eine Arbeit (auch aus einem
    früher geöffneten, schon geschlossenen Assistenten)?"""
    return any(a.binary_dir == binary_dir for a in _LAUFEND)


class _Arbeit(QThread):
    """Netzarbeit im Hintergrund: Liste laden, installieren, Updates prüfen."""

    fertig = Signal(object)
    fehler = Signal(str)
    fortschritt = Signal(str)

    def __init__(self, auftrag, binary_dir: Path, parent=None):
        super().__init__(parent)
        self._auftrag = auftrag
        self.binary_dir = binary_dir

    def run(self) -> None:
        try:
            self.fertig.emit(self._auftrag(self.fortschritt.emit))
        except Exception as exc:  # noqa: BLE001 -- Meldung statt Absturz
            self.fehler.emit(str(exc))


class ShaderPage(QWidget):
    """Pakete anhaken, installieren, aktualisieren."""

    def __init__(self, binary_dir: Path, cache_file: Path, parent=None):
        super().__init__(parent)
        self._binary_dir = binary_dir
        self._cache_file = cache_file
        self._pakete: list[rs.Package] = []
        self._updates: set[str] = set()
        self._arbeit: _Arbeit | None = None

        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(8)
        hinweis = QLabel(tr("reshade.shaders_hint"))
        hinweis.setWordWrap(True)
        lay.addWidget(hinweis)

        self._liste = QTreeWidget()
        self._liste.setObjectName("reshadeShaderList")
        self._liste.setHeaderLabels([tr("reshade.shaders_col_package"),
                                     tr("reshade.shaders_col_state")])
        self._liste.setRootIsDecorated(False)
        self._liste.header().setStretchLastSection(False)
        self._liste.header().setSectionResizeMode(_SPALTE_NAME, QHeaderView.ResizeMode.Stretch)
        self._liste.header().setSectionResizeMode(_SPALTE_STATUS, QHeaderView.ResizeMode.ResizeToContents)
        lay.addWidget(self._liste, 1)

        self._status = QLabel("")
        self._status.setWordWrap(True)
        lay.addWidget(self._status)

        knoepfe = QHBoxLayout()
        self._btn_install = QPushButton(tr("reshade.shaders_apply"))
        self._btn_install.clicked.connect(self.apply)
        knoepfe.addWidget(self._btn_install)
        self._btn_check = QPushButton(tr("reshade.shaders_check"))
        self._btn_check.clicked.connect(self.check_updates)
        knoepfe.addWidget(self._btn_check)
        knoepfe.addStretch()
        lay.addLayout(knoepfe)

    # ── Laden ─────────────────────────────────────────────────────────

    busy_changed = Signal(bool)

    def busy(self) -> bool:
        return busy(self._binary_dir)

    def refresh(self) -> None:
        """Nach Deinstallieren o. ä.: Stand neu zeigen."""
        self._updates.clear()
        self._stand_zeigen()

    def _starten(self, auftrag, fertig) -> None:
        if self.busy():
            return
        self._btn_install.setEnabled(False)
        self._btn_check.setEnabled(False)
        import shiboken6
        arbeit = _Arbeit(auftrag, self._binary_dir)

        def lebt() -> bool:
            return shiboken6.isValid(self) and shiboken6.isValid(self._status)

        arbeit.fortschritt.connect(lambda t: lebt() and self._status.setText(t))
        arbeit.fertig.connect(lambda e: lebt() and fertig(e))
        arbeit.fehler.connect(lambda t: lebt() and self._status.setText(
            tr("reshade.shaders_error", error=t)))
        _LAUFEND.add(arbeit)
        arbeit.finished.connect(lambda: _LAUFEND.discard(arbeit))
        arbeit.finished.connect(lambda: lebt() and self._ende())
        arbeit.finished.connect(arbeit.deleteLater)
        self._arbeit = arbeit
        self.busy_changed.emit(True)
        arbeit.start()

    def _ende(self) -> None:
        self._btn_install.setEnabled(True)
        self._btn_check.setEnabled(True)
        self.busy_changed.emit(False)

    def load(self) -> None:
        """Paketliste holen (Netz, sonst Zwischenspeicher) und anzeigen."""
        if self._pakete or self._arbeit is not None and self._arbeit in _LAUFEND:
            return
        self._status.setText(tr("reshade.shaders_loading"))
        self._starten(lambda melden: rs.load_packages(self._cache_file), self._zeigen)

    def _zeigen(self, pakete: list) -> None:
        self._pakete = list(pakete)
        state = rs.load_state(self._binary_dir)
        self._liste.clear()
        neu = not state
        for pkg in self._pakete:
            item = QTreeWidgetItem([pkg.name, ""])
            item.setToolTip(_SPALTE_NAME, pkg.description)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            an = pkg.name in state or (neu and pkg.default) or pkg.required
            item.setCheckState(_SPALTE_NAME, Qt.CheckState.Checked if an else Qt.CheckState.Unchecked)
            if pkg.required:
                # Pflicht wie im Original: immer dabei
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsUserCheckable)
            item.setData(_SPALTE_NAME, Qt.ItemDataRole.UserRole, pkg.name)
            self._liste.addTopLevelItem(item)
        self._stand_zeigen()
        self._status.setText(tr("reshade.shaders_count", count=len(self._pakete)))
        if self.busy():
            # Ein früher geöffneter Assistent arbeitet noch an diesem Spiel
            self._btn_install.setEnabled(False)
            self._btn_check.setEnabled(False)
            self._status.setText(tr("reshade.shaders_busy"))

    def _stand_zeigen(self) -> None:
        state = rs.load_state(self._binary_dir)
        for i in range(self._liste.topLevelItemCount()):
            item = self._liste.topLevelItem(i)
            name = item.data(_SPALTE_NAME, Qt.ItemDataRole.UserRole)
            if name in self._updates:
                item.setText(_SPALTE_STATUS, tr("reshade.shaders_update"))
                item.setForeground(_SPALTE_STATUS, QColor(theme_color("accent", "#5b8def")))
            elif name in state:
                item.setText(_SPALTE_STATUS, tr("reshade.shaders_installed"))
                item.setForeground(_SPALTE_STATUS, QColor(theme_color("txt3", "#8a919c")))
            else:
                item.setText(_SPALTE_STATUS, "")

    def selected(self) -> list[str]:
        return [self._liste.topLevelItem(i).data(_SPALTE_NAME, Qt.ItemDataRole.UserRole)
                for i in range(self._liste.topLevelItemCount())
                if self._liste.topLevelItem(i).checkState(_SPALTE_NAME) == Qt.CheckState.Checked]

    # ── Installieren / Aktualisieren ─────────────────────────────────

    def apply(self, _checked: bool = False) -> None:
        """Angehakte installieren bzw. aktualisieren, abgewählte entfernen."""
        if not self._pakete:
            return
        if self.busy():
            self._status.setText(tr("reshade.shaders_busy"))
            return
        gewaehlt = set(self.selected())
        state = rs.load_state(self._binary_dir)
        # Feste Reihenfolge wie in der Liste, Pflichtpakete zuletzt -- liefern
        # zwei Pakete dieselbe Datei, gewinnt „Standard effects“
        holen = [p for p in sorted(self._pakete, key=lambda p: p.required)
                 if p.name in gewaehlt and (p.name not in state or p.name in self._updates)]
        weg = [n for n in state if n not in gewaehlt]
        binary_dir = self._binary_dir

        def auftrag(melden):
            for name in weg:
                rs.remove_package(name, binary_dir)
            fehler = []
            for nr, pkg in enumerate(holen, 1):
                melden(tr("reshade.shaders_installing", name=pkg.name, nr=nr, total=len(holen)))
                try:
                    rs.install_package(pkg, binary_dir)
                except Exception as exc:  # noqa: BLE001 -- die übrigen weiter
                    fehler.append(str(exc))
            return (len(holen), len(weg), fehler, [p.name for p in holen])

        self._starten(auftrag, self._nach_apply)

    def _nach_apply(self, ergebnis) -> None:
        geholt, entfernt, fehler, namen = ergebnis
        self._updates -= set(namen)
        self._stand_zeigen()
        text = tr("reshade.shaders_done", installed=geholt, removed=entfernt)
        if fehler:
            text += "\n" + tr("reshade.shaders_error", error="; ".join(fehler))
        self._status.setText(text)

    def check_updates(self, _checked: bool = False) -> None:
        if not rs.load_state(self._binary_dir):
            self._status.setText(tr("reshade.shaders_none_installed"))
            return
        self._status.setText(tr("reshade.shaders_checking"))
        binary_dir = self._binary_dir
        self._starten(lambda melden: rs.check_updates(binary_dir), self._nach_check)

    def _nach_check(self, ergebnis) -> None:
        neuer, fehler = ergebnis
        self._updates = set(neuer)
        self._stand_zeigen()
        if neuer:
            text = tr("reshade.shaders_updates", count=len(neuer))
        elif fehler:
            text = ""
        else:
            text = tr("reshade.shaders_up_to_date")
        if fehler:
            # Ohne Antwort ist nichts „aktuell“
            text = (text + "\n" if text else "") + tr("reshade.shaders_check_failed", count=fehler)
        self._status.setText(text)
