"""Mod-Detail-Dialog: Reiter Preset-Voraussetzungen."""

import os

from PySide6.QtWidgets import (
    QVBoxLayout,
    QHBoxLayout,
    QWidget,
    QLabel,
    QPushButton,
    QSizePolicy,
    QTreeWidget,
    QTreeWidgetItem,
    QHeaderView,
)
from PySide6.QtCore import Qt, QThread, QTimer, Signal
from PySide6.QtGui import QColor


def mod_has_presets(mod_path: str, game_plugin) -> bool:
    """Ob unter *mod_path* eine Preset-Datei des Spiels liegt.

    Danach richtet sich, ob der Voraussetzungs-Tab ueberhaupt erscheint.
    """
    if not mod_path or not os.path.isdir(mod_path):
        return False
    arten = getattr(game_plugin, "get_preset_kinds", None)
    if not callable(arten):
        return False
    from pathlib import Path
    for kind in arten():
        if any(Path(mod_path).rglob(f"*{kind.suffix}")):
            return True
    return False


# Laufende Abrufe -- der Faden darf nicht mit seiner Seite verschwinden:
# im Kasten Mod-Details wird die Seite bei jedem Mod-Wechsel weggeraeumt.
_LAUFEND: set = set()
# (Spiel, Mod-ID) -> laufender Abruf: wer schnell durchklickt, startet keinen zweiten
_ABRUFE: dict = {}


class _RequirementsLoader(QThread):
    """Holt die Liste, ohne die Oberflaeche einzufrieren."""

    fertig = Signal(list)
    schiefgegangen = Signal(str)

    def __init__(self, domain: str, mod_id: int, parent=None):
        super().__init__(parent)
        self._domain = domain
        self._mod_id = mod_id

    def run(self) -> None:
        from anvil.core import nexus_requirements as nr
        try:
            self.fertig.emit(nr.fetch(self._domain, self._mod_id))
        except nr.RequirementsError as exc:
            self.schiefgegangen.emit(str(exc))
        except Exception as exc:  # noqa: BLE001 -- unerwartete Antwort von Nexus
            # Sonst stuende die Seite ewig auf „Wird geladen …“
            self.schiefgegangen.emit(str(exc) or type(exc).__name__)


def _build_presets_tab(mod_path: str, game_plugin, installed_ids: dict,
                       cache_path=None):
    """Voraussetzungen: welche Mods der Autor fuer sein Preset benutzt hat.

    Ein Preset beschreibt nur Zahlenwerte. Fehlt die Haar- oder Hautmod,
    auf die sich diese Werte beziehen, sieht die Figur anders aus als auf
    den Bildern des Autors -- ohne dass irgendwo ein Fehler erschiene.
    Deshalb zaehlt hier nicht nur die Liste, sondern vor allem, was davon
    fehlt.
    """
    from pathlib import Path

    from anvil.core.mod_metadata import read_meta_ini
    from anvil.core.translator import tr as _tr
    from anvil.styles.dark_theme import theme_color as _tc

    page = QWidget()
    page.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
    layout = QVBoxLayout(page)
    layout.setContentsMargins(8, 8, 8, 8)
    layout.setSpacing(6)

    meta = read_meta_ini(Path(mod_path)) if mod_path and os.path.isdir(mod_path) else {}
    try:
        mod_id = int(meta.get("modid", "0") or 0)
    except ValueError:
        mod_id = 0
    domain = (
        getattr(game_plugin, "GameNexusName", "")
        or getattr(game_plugin, "GameShortName", "")
    )

    kopf = QHBoxLayout()
    kopf.setSpacing(8)
    status = QLabel("")
    status.setWordWrap(True)
    kopf.addWidget(status, 1)
    btn = QPushButton(_tr("preset_reqs.refresh"))
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    kopf.addWidget(btn)
    layout.addLayout(kopf)

    tree = QTreeWidget()
    tree.setRootIsDecorated(False)
    tree.setAlternatingRowColors(True)
    tree.setHeaderLabels([
        _tr("preset_reqs.col_state"),
        _tr("preset_reqs.col_mod"),
        _tr("preset_reqs.col_note"),
    ])
    tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
    tree.header().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
    tree.header().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
    layout.addWidget(tree, 1)

    hinweis = QLabel(_tr("preset_reqs.open_hint"))
    hinweis.setWordWrap(True)
    layout.addWidget(hinweis)

    farbe_ok = QColor(_tc("ok", "#4CAF50"))
    farbe_fehlt = QColor(_tc("warn", "#E0A030"))

    def _zeigen(eintraege: list) -> None:
        tree.clear()
        fehlend = 0
        for req in eintraege:
            da = req.mod_id in installed_ids
            if not da:
                fehlend += 1
            item = QTreeWidgetItem([
                _tr("preset_reqs.state_installed") if da
                else _tr("preset_reqs.state_missing"),
                req.name or str(req.mod_id),
                req.notes,
            ])
            item.setForeground(0, farbe_ok if da else farbe_fehlt)
            if da:
                item.setToolTip(1, installed_ids[req.mod_id])
            item.setData(0, Qt.ItemDataRole.UserRole, req.url)
            if req.required and not da:
                schrift = item.font(1)
                schrift.setBold(True)
                item.setFont(1, schrift)
            tree.addTopLevelItem(item)

        if not eintraege:
            status.setText(_tr("preset_reqs.none"))
        elif fehlend:
            status.setText(_tr("preset_reqs.summary_missing",
                               count=len(eintraege), missing=fehlend))
        else:
            status.setText(_tr("preset_reqs.summary_complete", count=len(eintraege)))

    def _oeffnen(item, _spalte):
        adresse = item.data(0, Qt.ItemDataRole.UserRole)
        if adresse:
            from anvil.core.subprocess_env import host_open_url
            host_open_url(adresse, page)

    tree.itemDoubleClicked.connect(_oeffnen)

    if not mod_id or not domain:
        status.setText(_tr("preset_reqs.no_nexus"))
        btn.setEnabled(False)
        return page

    from anvil.core import nexus_requirements as nr

    zwischen = (
        nr.load_cache(Path(cache_path), domain, mod_id)
        if cache_path is not None else None
    )

    import shiboken6

    def _laden():
        # Schon weggeraeumt oder abgehaengt (Kasten: Mod gewechselt)
        if not shiboken6.isValid(btn) or page.parent() is None:
            return
        btn.setEnabled(False)
        status.setText(_tr("preset_reqs.loading"))
        schluessel = (domain, mod_id)
        lader = _ABRUFE.get(schluessel)
        neu = lader is None
        if neu:
            lader = _RequirementsLoader(domain, mod_id)

        def _ok(eintraege):
            if cache_path is not None:
                nr.save_cache(Path(cache_path), domain, mod_id, eintraege)
            if shiboken6.isValid(tree):
                _zeigen(eintraege)
                btn.setEnabled(True)

        def _fehler(text):
            if shiboken6.isValid(status):
                status.setText(_tr("preset_reqs.error", error=text))
                btn.setEnabled(True)

        lader.fertig.connect(_ok)
        lader.schiefgegangen.connect(_fehler)
        if not neu:
            return
        # Ohne Elternteil und mit eigener Referenz bis zum Ende -- sonst
        # nimmt die weggeraeumte Seite den laufenden Faden mit.
        _LAUFEND.add(lader)
        _ABRUFE[schluessel] = lader

        def _ende():
            _LAUFEND.discard(lader)
            if _ABRUFE.get(schluessel) is lader:
                del _ABRUFE[schluessel]

        lader.finished.connect(_ende)
        lader.finished.connect(lader.deleteLater)
        lader.start()

    btn.clicked.connect(lambda _checked=False: _laden())

    # Beim ersten Mal von selbst holen. Wer ein Preset oeffnet, will die
    # Liste sehen und nicht erst einen Knopf suchen. Danach kommt sie aus
    # dem Zwischenspeicher, ohne das Netz zu bemuehen.
    if zwischen is not None:
        _zeigen(zwischen)
    else:
        QTimer.singleShot(0, _laden)

    return page
