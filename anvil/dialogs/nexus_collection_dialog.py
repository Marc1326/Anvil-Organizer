"""Vor dem Installieren einer Nexus-Collection: was kommt, wohin, wie viel Platz."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QRadioButton,
    QTreeWidgetItem,
    QVBoxLayout,
)

from anvil.core.collection_plan import PlanItem, minimum_bytes, needed_bytes
from anvil.core.nexus_collections import Collection, plain_tooltip
from anvil.core.profile_name import is_valid_profile_name
from anvil.core.translator import tr
from anvil.dialogs.update_all_dialog import _Liste, _Schalter
from anvil.widgets.mod_list import _check_col_width

_ROLE_INDEX = Qt.ItemDataRole.UserRole
_ROLE_KOPF = Qt.ItemDataRole.UserRole + 1


def format_bytes(n: int) -> str:
    if n >= 1024 ** 3:
        return f"{n / 1024 ** 3:.1f} GB"
    if n >= 1024 ** 2:
        return f"{n / 1024 ** 2:.0f} MB"
    return f"{max(n, 0) / 1024:.0f} KB"


def profile_name_for(name: str, vorhanden: list[str]) -> str:
    """Vorschlag fuer das neue Profil: der Name der Collection, frei gemacht."""
    erlaubt = "".join(c for c in name if c.isalnum() or c in " -_.()+&").strip(" .")[:48]
    basis = erlaubt or "Collection"
    belegt = {p.casefold() for p in vorhanden}
    kandidat, n = basis, 2
    while kandidat.casefold() in belegt or not is_valid_profile_name(kandidat):
        kandidat = f"{basis} {n}"
        n += 1
        if n > 99:
            return "Collection"
    return kandidat


class NexusCollectionDialog(QDialog):
    """Pflicht-Mods stehen an, optionale aus. Vorhandene und Mods, die nur
    von Hand gehen, stehen grau und ohne Schalter da."""

    def __init__(self, parent, coll: Collection, plan: list[PlanItem], *,
                 profiles: list[str], current_profile: str, free_bytes: int,
                 separation: bool, local_keys: set | None = None,
                 own_current: set | None = None):
        super().__init__(parent)
        self._lokal = set(local_keys or ())
        # Plaetze, die beim Ziel „aktuelles Profil“ schon da sind (gehoeren ihm)
        self._eigene = set(own_current or ())
        self.setObjectName("nexusCollectionDialog")
        self.setWindowTitle(tr("collections.title"))
        self.setMinimumSize(600, 480)
        breite, hoehe = 900, 760
        bildschirm = (parent.screen() if parent is not None else None) or self.screen()
        if bildschirm is not None:
            frei = bildschirm.availableGeometry()
            breite = max(600, min(breite, frei.width() - 40))
            hoehe = max(480, min(hoehe, frei.height() - 40))
        self.resize(breite, hoehe)
        self._plan = plan
        self._profile = profiles
        self._frei = free_bytes
        self._sperre = False

        layout = QVBoxLayout(self)
        kopf = QLabel(tr("collections.header", name=coll.name,
                         author=coll.author or "?", revision=coll.revision or "?"))
        kopf.setWordWrap(True)
        kopf.setTextFormat(Qt.TextFormat.PlainText)      # Texte kommen von Nexus
        schrift = kopf.font()
        schrift.setBold(True)
        kopf.setFont(schrift)
        layout.addWidget(kopf)
        self._zahlen = QLabel()          # Text in _zaehlen (haengt am Ziel)
        self._zahlen.setWordWrap(True)
        layout.addWidget(self._zahlen)
        if coll.summary:
            kurz = coll.summary if len(coll.summary) <= 600 else coll.summary[:600].rstrip() + " …"
            text = QLabel(kurz)
            text.setTextFormat(Qt.TextFormat.PlainText)
            text.setWordWrap(True)
            layout.addWidget(text)
        hinweise = []
        if coll.has_plugin_order:
            hinweise.append(tr("collections.note_plugins"))
        if not separation:
            hinweise.append(tr("collections.note_no_separation"))
        for h in hinweise:
            lbl = QLabel("⚠  " + h)
            lbl.setWordWrap(True)
            layout.addWidget(lbl)
        # Nur beim Ziel „aktuelles Profil“: ein neues Profil beginnt ohne die alte Fassung
        andere = sum(1 for p in plan if p.status == "new" and p.other)
        self._andere = QLabel("⚠  " + tr("collections.note_other_version", count=andere))
        self._andere.setWordWrap(True)
        self._andere.setVisible(False)
        self._andere_zahl = andere
        layout.addWidget(self._andere)
        if coll.instructions.strip():
            layout.addWidget(QLabel(tr("collections.instructions")))
            anleitung = QPlainTextEdit(coll.instructions.strip())
            anleitung.setReadOnly(True)
            anleitung.setMaximumHeight(110)
            layout.addWidget(anleitung)

        self._liste = _Liste()
        self._liste.setAllColumnsShowFocus(True)
        self._liste.setHeaderHidden(True)
        self._liste.setColumnCount(4)
        self._liste.setRootIsDecorated(False)
        self._liste.setIndentation(0)
        self._liste.setUniformRowHeights(True)
        self._liste.setItemsExpandable(False)
        self._liste.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self._liste.setItemDelegateForColumn(0, _Schalter(self._liste, show_grip=False))
        kz = self._liste.header()
        kz.setStretchLastSection(False)
        kz.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        kz.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        kz.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        kz.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self._liste.setColumnWidth(0, _check_col_width(with_grip=False))
        abschnitte = (
            ("required", [p for p in plan if p.status == "new" and not p.mod.optional]),
            # Optionale, die schon da sind, auch hier: sonst gingen sie ungefragt an
            ("optional", [p for p in plan if p.status in ("new", "have") and p.mod.optional]),
            ("have", [p for p in plan if p.status == "have" and not p.mod.optional]),
            ("manual", [p for p in plan if p.status == "manual"]),
        )
        for art, teil in abschnitte:
            if not teil:
                continue
            titel = QTreeWidgetItem()
            titel.setText(1, tr(f"collections.section_{art}", count=len(teil)))
            titel.setData(1, _ROLE_KOPF, True)
            fett = titel.font(1)
            fett.setBold(True)
            titel.setFont(1, fett)
            if art in ("required", "optional"):
                titel.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
            else:
                titel.setFlags(Qt.ItemFlag.ItemIsEnabled)
            self._liste.addTopLevelItem(titel)
            for p in teil:
                zeile = QTreeWidgetItem(titel)
                name = p.mod.name
                if p.mod.choices:
                    name += f"  ({tr('collections.fomod')})"
                if p.status == "have" and art == "optional":
                    name += f"  ({tr('collections.already_there')})"
                zeile.setText(1, name)
                zeile.setText(2, p.mod.version)
                zeile.setText(3, format_bytes(p.mod.size) if p.mod.size else "")
                zeile.setData(1, _ROLE_INDEX, p.index)
                if p.status == "have":
                    zeile.setToolTip(1, tr("collections.have_tip", folder=p.folder))
                elif art == "manual":
                    zeile.setToolTip(1, plain_tooltip(p.mod.instructions.strip()
                                                      or tr("collections.manual_tip")))
                elif p.mod.instructions.strip():
                    zeile.setToolTip(1, plain_tooltip(p.mod.instructions.strip()))
                elif p.status == "new" and p.other:
                    zeile.setToolTip(1, plain_tooltip(tr("collections.other_tip", folder=p.other)))
                if art in ("required", "optional"):
                    zeile.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
                    zeile.setCheckState(0, Qt.CheckState.Checked if p.selected
                                        else Qt.CheckState.Unchecked)
                else:
                    zeile.setFlags(Qt.ItemFlag.NoItemFlags)
            if art in ("required", "optional"):
                self._kopf_nachziehen(titel)
        self._liste.expandAll()
        self._liste.itemChanged.connect(self._on_item_changed)
        self._liste.itemClicked.connect(self._on_item_clicked)
        self._liste.itemDoubleClicked.connect(self._on_item_clicked)
        layout.addWidget(self._liste, 1)

        ziel = QHBoxLayout()
        self._neu = QRadioButton(tr("collections.target_new"))
        self._name = QLineEdit(profile_name_for(coll.name, profiles))
        self._name.setMaxLength(64)
        self._aktuell = QRadioButton(tr("collections.target_current", profile=current_profile.replace("&", "&&")))
        gruppe = QButtonGroup(self)
        gruppe.addButton(self._neu)
        gruppe.addButton(self._aktuell)
        self._neu.setChecked(True)
        ziel.addWidget(self._neu)
        ziel.addWidget(self._name, 1)
        ziel.addWidget(self._aktuell)
        layout.addLayout(ziel)
        self._neu.toggled.connect(lambda _an: self._zaehlen())
        self._name.textChanged.connect(lambda _t: self._zaehlen())

        self._platz = QLabel()
        self._platz.setWordWrap(True)
        layout.addWidget(self._platz)

        unten = QHBoxLayout()
        unten.addStretch()
        self._los = QPushButton()
        self._los.setObjectName("setOkBtn")
        self._los.setDefault(True)
        self._los.clicked.connect(lambda _checked=False: self.accept())
        abbrechen = QPushButton(tr("button.cancel"))
        abbrechen.setObjectName("setCancelBtn")
        abbrechen.clicked.connect(lambda _checked=False: self.reject())
        unten.addWidget(self._los)
        unten.addWidget(abbrechen)
        layout.addLayout(unten)
        self._zaehlen()

    # ── Schalten ─────────────────────────────────────────────────────

    @staticmethod
    def _schaltbar(item) -> bool:
        return bool(item.flags() & Qt.ItemFlag.ItemIsUserCheckable)

    def _on_item_clicked(self, item, spalte: int) -> None:
        if spalte == 0 or not self._schaltbar(item):
            return
        an = item.checkState(0) == Qt.CheckState.Checked
        item.setCheckState(0, Qt.CheckState.Unchecked if an else Qt.CheckState.Checked)

    def _on_item_changed(self, item, spalte: int) -> None:
        if spalte != 0 or self._sperre:
            return
        self._sperre = True
        try:
            if not self._schaltbar(item):
                item.setData(0, Qt.ItemDataRole.CheckStateRole, None)
                return
            if item.data(1, _ROLE_KOPF):
                for k in range(item.childCount()):
                    if self._schaltbar(item.child(k)):
                        item.child(k).setCheckState(0, item.checkState(0))
            elif item.parent() is not None:
                self._kopf_nachziehen(item.parent())
        finally:
            self._sperre = False
        self._zaehlen()

    def _kopf_nachziehen(self, kopf) -> None:
        an = any(kopf.child(k).checkState(0) == Qt.CheckState.Checked
                 for k in range(kopf.childCount()) if self._schaltbar(kopf.child(k)))
        alt, self._sperre = self._sperre, True
        kopf.setCheckState(0, Qt.CheckState.Checked if an else Qt.CheckState.Unchecked)
        self._sperre = alt

    def _gewaehlt(self) -> set[int]:
        ergebnis = set()
        for i in range(self._liste.topLevelItemCount()):
            kopf = self._liste.topLevelItem(i)
            for k in range(kopf.childCount()):
                z = kopf.child(k)
                if self._schaltbar(z) and z.checkState(0) == Qt.CheckState.Checked:
                    ergebnis.add(int(z.data(1, _ROLE_INDEX)))
        return ergebnis

    def _zaehlen(self) -> None:
        gewaehlt = self._gewaehlt()
        for p in self._plan:
            if p.status == "new" or (p.status == "have" and p.mod.optional):
                p.selected = p.index in gewaehlt
        aktuell = self._aktuell.isChecked()
        zaehlt = [p for p in self._plan if not (aktuell and p.index in self._eigene)]
        eigen = len(self._eigene) if aktuell else 0
        neu = sum(1 for p in self._plan if p.status == "new") - eigen
        da = sum(1 for p in self._plan if p.status == "have") + eigen
        nur_hand = sum(1 for p in self._plan if p.status == "manual")
        self._zahlen.setText(tr("collections.counts", total=len(self._plan), new=neu,
                                have=da, manual=nur_hand))
        self._andere.setVisible(aktuell and self._andere_zahl > 0)
        brauche = needed_bytes(zaehlt, self._lokal)
        if self._frei >= 0:
            self._platz.setText(tr("collections.space", need=format_bytes(brauche),
                                   free=format_bytes(self._frei)))
        else:
            self._platz.setText(tr("collections.space_unknown", need=format_bytes(brauche)))
        anzahl = len(gewaehlt) + sum(1 for p in self._plan
                                     if p.status == "have" and not p.mod.optional)
        self._los.setText(tr("collections.install", count=anzahl))
        fehler = warnung = ""
        if 0 <= self._frei < minimum_bytes(zaehlt):
            fehler = tr("collections.space_short")
        elif 0 <= self._frei < brauche:
            # Knapp: geht vielleicht, wenn Archive zwischendurch geloescht werden
            warnung = tr("collections.space_tight")
        if not fehler and self._neu.isChecked():
            name = self._name.text().strip()
            if not is_valid_profile_name(name):
                fehler = tr("collections.name_invalid")
            elif name.casefold() in {p.casefold() for p in self._profile}:
                fehler = tr("collections.name_taken")
        if fehler or warnung:
            self._platz.setText(self._platz.text() + "\n⚠  " + (fehler or warnung))
        # Nur Hand-Mods: dann gibt es wenigstens die Liste mit den Links
        hand = any(p.status == "manual" for p in self._plan)
        self._los.setEnabled(not fehler and (anzahl > 0 or hand))

    # ── Ergebnis ─────────────────────────────────────────────────────

    def selected_indices(self) -> list[int]:
        """Was installiert bzw. eingeschaltet wird (Collection-Plaetze)."""
        gewaehlt = self._gewaehlt()
        return [p.index for p in self._plan
                if (p.status == "have" and not p.mod.optional)
                or (p.status in ("new", "have") and p.index in gewaehlt)]

    def target_profile(self) -> str | None:
        """Name des neuen Profils -- None: ins aktuelle Profil."""
        return self._name.text().strip() if self._neu.isChecked() else None
