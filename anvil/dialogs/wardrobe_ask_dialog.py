"""Fenster „Neue Kleidung – wohin?“: frisch installierte Mods, bei denen
Anvil nicht sicher ist, ob und wohin sie in den Kleiderschrank gehören."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from anvil.core.translator import tr
from anvil.dialogs.body_choice_dialog import switch_tree
from anvil.dialogs.wardrobe_addon_dialog import mod_name_label

# Zeile: (Mod, Grund, vorgewähltes Fach oder "", Körper fragen?, vorgewählte Körper)
Row = tuple[str, str, str, bool, set[str]]

# In Spalte 1: Spalte 0 liest der Schalter
_ROLE_TAG = Qt.ItemDataRole.UserRole + 101


class BodiesDialog(QDialog):
    """Körper einer Kleidung wählen: alle Körper mit Schiebeschaltern,
    beliebig viele an (auch keiner = unbekannt)."""

    def __init__(self, parent, mod: str, bodies: list[tuple[str, str]], chosen: set[str],
                 every_body: bool = True):
        super().__init__(parent)
        self.setWindowTitle(tr("wardrobe.ask_bodies_title"))
        self.setMinimumWidth(420)

        layout = QVBoxLayout(self)
        kopf = QLabel(tr("wardrobe.ask_bodies_header", name=mod))
        kopf.setWordWrap(True)
        layout.addWidget(kopf)

        # Kleidung ohne Körper-Fassungen (Arme, Waffen, Zubehör): passt auf jeden.
        # Nur, wenn *bodies* wirklich alle Körper sind (nicht die Körper-IDs)
        self.all_button = None
        if every_body:
            self.all_button = QPushButton(tr("wardrobe.all_bodies"))
            self.all_button.setAutoDefault(False)
            self.all_button.setToolTip(tr("wardrobe.all_bodies_tip"))
            self.all_button.clicked.connect(lambda _checked=False: self._toggle_all())
            layout.addWidget(self.all_button, 0, Qt.AlignmentFlag.AlignLeft)

        self.tree = switch_tree(self)
        # Auch ein Klick auf den Namen schaltet
        self.tree.itemClicked.connect(self._on_clicked)
        for tag, anzeige in bodies:
            item = QTreeWidgetItem(["", anzeige])
            item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
            item.setData(1, _ROLE_TAG, tag)
            item.setCheckState(0, Qt.CheckState.Checked if tag in chosen
                               else Qt.CheckState.Unchecked)
            self.tree.addTopLevelItem(item)
        layout.addWidget(self.tree, 1)

        knoepfe = QHBoxLayout()
        knoepfe.addStretch()
        ok = QPushButton(tr("button.ok"))
        ok.setDefault(True)
        ok.clicked.connect(lambda _checked=False: self.accept())
        abbrechen = QPushButton(tr("button.cancel"))
        abbrechen.clicked.connect(lambda _checked=False: self.reject())
        knoepfe.addWidget(ok)
        knoepfe.addWidget(abbrechen)
        layout.addLayout(knoepfe)

    def _toggle_all(self) -> None:
        """Alle an -- oder alle aus, wenn schon alle an sind."""
        an = Qt.CheckState.Unchecked if len(self.chosen()) == self.tree.topLevelItemCount() \
            else Qt.CheckState.Checked
        for i in range(self.tree.topLevelItemCount()):
            self.tree.topLevelItem(i).setCheckState(0, an)

    @staticmethod
    def _on_clicked(item, column: int) -> None:
        if column == 1:
            item.setCheckState(0, Qt.CheckState.Unchecked if item.checkState(0) == Qt.CheckState.Checked
                               else Qt.CheckState.Checked)

    def chosen(self) -> set[str]:
        return {self.tree.topLevelItem(i).data(1, _ROLE_TAG)
                for i in range(self.tree.topLevelItemCount())
                if self.tree.topLevelItem(i).checkState(0) == Qt.CheckState.Checked}


class WardrobeAskDialog(QDialog):
    """*groups*: Fächer zur Wahl (Anzeige, Fach). *bodies*: (Kürzel, Anzeige).
    „Abbrechen“ (nach Rückfrage) heißt: die Mods nicht installieren. Esc oder
    Schließen lassen sie in der Mod-Liste. *any_body*: Fächer, in denen der
    Körper egal ist (Schuhe) -- dort keine Körperwahl. *pages*: {Mod:
    Nexus-Adresse} -- der Name wird ein Link. *note*: Hinweis unten (sonst der
    fürs Haupt-Profil). *kept*: Mods, die es schon vorher gab -- „Abbrechen“
    entfernt sie nicht."""

    def __init__(self, parent, rows: list[Row], groups: list[tuple[str, str]],
                 bodies: list[tuple[str, str]], any_body=frozenset(),
                 pages: dict[str, str] | None = None, note: str = "", kept=frozenset()):
        super().__init__(parent)
        self.setWindowTitle(tr("wardrobe.ask_title"))
        self.setMinimumWidth(720)
        self._bodies = bodies
        self._faecher: dict[str, QComboBox] = {}
        self._koerper: dict[str, set[str]] = {}
        self._vorher: dict[str, set[str]] = {}
        self._knoepfe: dict[str, QPushButton] = {}
        self._any_body = set(any_body)
        self._entfernen = False
        self._bleiben = {mod for mod, *_rest in rows if mod in kept}
        self._namen: dict[str, QLabel] = {}

        layout = QVBoxLayout(self)
        kopf = QLabel(tr("wardrobe.ask_header_one") if len(rows) == 1
                      else tr("wardrobe.ask_header", count=len(rows)))
        kopf.setWordWrap(True)
        layout.addWidget(kopf)

        flaeche = QWidget()
        raster = QGridLayout(flaeche)
        for spalte, schluessel in enumerate(("wardrobe.ask_col_mod", "wardrobe.ask_col_why",
                                             "wardrobe.ask_col_group", "wardrobe.ask_col_body")):
            titel = QLabel(tr(schluessel))
            schrift = titel.font()
            schrift.setBold(True)
            titel.setFont(schrift)
            raster.addWidget(titel, 0, spalte)
        for zeile, (mod, grund, fach, koerper_fragen, vorschlag) in enumerate(rows, start=1):
            name = mod_name_label(self, mod, (pages or {}).get(mod, ""))
            self._namen[mod] = name
            raster.addWidget(name, zeile, 0)
            warum = QLabel(tr(f"wardrobe.new_reason_{grund}"))
            warum.setWordWrap(True)
            raster.addWidget(warum, zeile, 1)
            box = QComboBox()
            box.addItem(tr("wardrobe.ask_not_clothing"), "")
            for anzeige, gruppe in groups:
                box.addItem(anzeige, gruppe)
            box.setCurrentIndex(max(0, box.findData(fach)) if fach else 0)
            raster.addWidget(box, zeile, 2)
            self._faecher[mod] = box
            if koerper_fragen:
                self._koerper[mod] = set(vorschlag)
                self._vorher[mod] = set(vorschlag)
                knopf = QPushButton()
                # Enter löst OK aus, nicht wieder dieses Fenster
                knopf.setAutoDefault(False)
                knopf.clicked.connect(lambda _checked=False, m=mod: self._choose_bodies(m))
                raster.addWidget(knopf, zeile, 3)
                self._knoepfe[mod] = knopf
                self._show_bodies(mod)
                box.currentIndexChanged.connect(lambda _i, m=mod: self._body_visible(m))
                self._body_visible(mod)
        raster.setColumnStretch(0, 3)
        raster.setColumnStretch(1, 3)
        # Zeilen oben halten, wenn das Fenster höher ist
        raster.setRowStretch(len(rows) + 1, 1)
        rollen = QScrollArea()
        rollen.setWidgetResizable(True)
        rollen.setWidget(flaeche)
        layout.addWidget(rollen, 1)

        hinweis = QLabel(" ".join([note or tr("wardrobe.ask_note")]
                                  + ([tr("wardrobe.ask_replaced")] if self._bleiben else [])))
        hinweis.setWordWrap(True)
        layout.addWidget(hinweis)

        knoepfe = QHBoxLayout()
        knoepfe.addStretch()
        ok = QPushButton(tr("button.ok"))
        ok.setDefault(True)
        ok.clicked.connect(lambda _checked=False: self.accept())
        abbrechen = QPushButton(tr("button.cancel"))
        abbrechen.setAutoDefault(False)
        abbrechen.clicked.connect(lambda _checked=False: self._cancel())
        knoepfe.addWidget(ok)
        knoepfe.addWidget(abbrechen)
        layout.addLayout(knoepfe)

    def _cancel(self) -> None:
        weg = len(self._faecher) - len(self._bleiben)
        titel = tr("wardrobe.ask_remove_title")
        if not weg:
            titel, text = tr("wardrobe.ask_title"), tr("wardrobe.ask_skip_confirm")
        else:
            text = (tr("wardrobe.ask_remove_confirm_one") if weg == 1
                    else tr("wardrobe.ask_remove_confirm", count=weg))
        if self._bleiben:
            text += "\n\n" + tr("wardrobe.ask_replaced")
        antwort = QMessageBox.question(
            self, titel, text,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        if antwort == QMessageBox.StandardButton.Yes:
            self._entfernen = True
            self.reject()

    def wants_removal(self) -> bool:
        """Mit „Abbrechen“ bestätigt: die Mods wieder entfernen."""
        return self._entfernen

    def _body_visible(self, mod: str) -> None:
        self._knoepfe[mod].setVisible(self._faecher[mod].currentData() not in self._any_body)

    def _show_bodies(self, mod: str) -> None:
        gewaehlt = [anzeige for t, anzeige in self._bodies if t in self._koerper[mod]]
        if gewaehlt and len(gewaehlt) == len(self._bodies):
            text = tr("wardrobe.all_bodies")
        else:
            text = ", ".join(gewaehlt) if gewaehlt else tr("wardrobe.ask_body_unknown")
        self._knoepfe[mod].setText(text)
        self._knoepfe[mod].setToolTip(tr("wardrobe.ask_body_tip"))

    def _choose_bodies(self, mod: str) -> None:
        dlg = BodiesDialog(self, mod, self._bodies, self._koerper[mod])
        try:
            if dlg.exec() == QDialog.DialogCode.Accepted:
                self._koerper[mod] = dlg.chosen()
                self._show_bodies(mod)
        finally:
            dlg.deleteLater()

    def choices(self) -> dict[str, tuple[str, set[str] | None]]:
        """{Mod: (Fach, Körper)} -- Fach "" heißt: keine Kleidung. Körper None:
        nicht gefragt oder unverändert (der Vorschlag bleibt, wie erkannt);
        ein leeres Set: alle abgewählt (unbekannt)."""
        aus: dict[str, tuple[str, set[str] | None]] = {}
        for mod, box in self._faecher.items():
            koerper = self._koerper.get(mod)
            if koerper is not None and (koerper == self._vorher.get(mod)
                                        or box.currentData() in self._any_body):
                koerper = None
            aus[mod] = (box.currentData() or "", koerper)
        return aus
