"""Neue Mods landen bei der Auswahl, und neue Nexus-Dateinamen werden erkannt.

Anlass: ACU 4.1.8 kam als
``ACU - Character Customization 3850 4.1.8 2026-11-15T18-43Z Co8doeH8P.zip``.
Anvil las daraus den Namen „… 3850 4.1.8 2026“ und die Mod-ID 11 -- die alte
Mod wurde nicht ersetzt, und die neue landete ganz unten statt im gewählten
Trenner.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtCore import QItemSelectionModel, QSettings
from PySide6.QtWidgets import QApplication

from anvil.core.mod_installer import ModInstaller
from anvil.core.nexus_filename_parser import (
    extract_nexus_mod_id, extract_nexus_version, parse_spaced_nexus_name,
)
from anvil.models._mod_list_model.rows import ModRow
from anvil.models.mod_list_model import COL_NAME

ACU = "ACU - Character Customization 3850 4.1.8 2026-11-15T18-43Z Co8doeH8P.zip"


# ── Dateinamen ─────────────────────────────────────────────────────────

def test_neuer_name_liefert_name_id_version():
    assert parse_spaced_nexus_name(ACU) == ("ACU - Character Customization", 3850, "4.1.8")
    assert extract_nexus_mod_id(ACU) == 3850
    assert extract_nexus_version(ACU) == "4.1.8"
    assert ModInstaller.suggest_name(Path(ACU)) == "ACU - Character Customization"


def test_zahl_im_namen_bleibt_im_namen():
    f = "Mod 2077 Fix 1234 v1.0 2026-01-02T03-04Z abc (1).7z"
    assert parse_spaced_nexus_name(f) == ("Mod 2077 Fix", 1234, "v1.0")


def test_alter_name_wie_bisher():
    f = "RED4ext-2380-1-31-1-1773012345.zip"
    assert parse_spaced_nexus_name(f) is None
    assert extract_nexus_mod_id(f) == 2380
    assert extract_nexus_version(f) == "1.31.1"
    assert ModInstaller.suggest_name(Path(f)) == "RED4ext"


def test_ohne_zeitangabe_kein_treffer():
    assert parse_spaced_nexus_name("Meine Mod 1234 1.0.zip") is None


@pytest.mark.parametrize("datei, erwartet", [
    # Doppelt geladen, Browser haengt "(1)" ohne Leerzeichen an
    ("AudioXL 33442 0.11.1 2026-11-28T14-33Z YfTif7aFy(1).zip",
     ("AudioXL", 33442, "0.11.1")),
    ("AudioXL 33442 1.0 beta 2026-11-28T14-33Z X.zip", ("AudioXL", 33442, "1.0 beta")),
    ("AudioXL 33442 2026-11-28T14-33Z X.zip", ("AudioXL", 33442, "")),
    # Version ohne Leerzeichen hat Vorrang: Mod 1978, nicht 203
    ("AK 203 204 1978 2 2026-06-28T00-42Z 5eVl33RcD.zip", ("AK 203 204", 1978, "2")),
    # Version aus einem Wort
    ("Some Mod 12345 beta 2026-11-28T14-33Z X.zip", ("Some Mod", 12345, "beta")),
    ("Some Mod 12345 r3 2026-11-28T14-33Z X.zip", ("Some Mod", 12345, "r3")),
    # Zahlen im Titel vor einer Wort-Version
    ("Cyberpunk 2077 v2 Overhaul 12345 beta 2026-11-28T14-33Z X.zip",
     ("Cyberpunk 2077 v2 Overhaul", 12345, "beta")),
    ("Fallout 76 1 Patch 12345 Final 2026-11-28T14-33Z X.zip",
     ("Fallout 76 1 Patch", 12345, "Final")),
])
def test_spielarten_des_neuen_namens(datei, erwartet):
    assert parse_spaced_nexus_name(datei) == erwartet
    assert extract_nexus_mod_id(datei) == erwartet[1]
    assert ModInstaller.suggest_name(Path(datei)) == erwartet[0]


@pytest.mark.parametrize("datei", [
    # Name mit Zahlen und Version mit Leerzeichen: lieber keine ID als 203
    "AK 203 204 1978 2.0 beta 2026-11-28T14-33Z abc.zip",
    "AudioXL 33442 12 beta 2026-11-28T14-33Z X.zip",
    "Some Mod 12345 10 Final 2026-11-28T14-33Z X.zip",
    "AK 203 204 1978 beta 2026-11-28T14-33Z abc.zip",
    "Mod for 2077 2.12 12345 1.0 beta 2026-11-28T14-33Z X.zip",
])
def test_mehrdeutige_version_liefert_keine_id(datei):
    assert parse_spaced_nexus_name(datei) is None
    assert extract_nexus_mod_id(datei) is None


def test_unbekannte_spielart_liest_keine_id_aus_dem_datum():
    datei = "Komisch 2026-11-28T14-33Z.zip"
    assert extract_nexus_mod_id(datei) is None
    assert ModInstaller.suggest_name(Path(datei)) == "Komisch"


# ── Einfügestelle aus der Auswahl ─────────────────────────────────────

@pytest.fixture(scope="module")
def app(tmp_path_factory):
    QSettings.setPath(QSettings.Format.NativeFormat, QSettings.Scope.UserScope,
                      str(tmp_path_factory.mktemp("qsettings")))
    return QApplication.instance() or QApplication([])


def _sep(name):
    return ModRow(True, name, is_separator=True, folder_name=f"{name}_separator")


def _mod(name):
    return ModRow(True, name, folder_name=name)


@pytest.fixture
def ansicht(app):
    from anvil.widgets.mod_list import ModListView
    v = ModListView()
    # 0 Basis | 1 A | 2 Optimierung | 3 B | 4 C | 5 Leer | 6 Ende | 7 D
    v.source_model().set_mods([
        _sep("Basis"), _mod("A"), _sep("Optimierung"), _mod("B"), _mod("C"),
        _sep("Leer"), _sep("Ende"), _mod("D"),
    ])
    yield v
    v.deleteLater()


def _waehle(v, row):
    proxy = v._proxy_model
    idx = proxy.mapFromSource(v.source_model().index(row, COL_NAME))
    v._tree.selectionModel().select(
        idx, QItemSelectionModel.SelectionFlag.ClearAndSelect
        | QItemSelectionModel.SelectionFlag.Rows)


def test_ohne_auswahl_keine_stelle(ansicht):
    assert ansicht.install_row_for_selection() is None


def test_trenner_offen_erste_mod_darin(ansicht):
    _waehle(ansicht, 2)
    assert ansicht.install_row_for_selection() == 3


def test_trenner_zu_ans_ende(ansicht):
    ansicht._tree._collapsed_separators.add("Optimierung_separator")
    _waehle(ansicht, 2)
    assert ansicht.install_row_for_selection() == 5


def test_leerer_trenner_zu(ansicht):
    ansicht._tree._collapsed_separators.add("Leer_separator")
    _waehle(ansicht, 5)
    assert ansicht.install_row_for_selection() == 6


def test_mod_direkt_darunter(ansicht):
    _waehle(ansicht, 3)
    assert ansicht.install_row_for_selection() == 4


def test_letzte_zeile(ansicht):
    _waehle(ansicht, 7)
    assert ansicht.install_row_for_selection() == 8


def test_sortiert_keine_stelle(ansicht):
    _waehle(ansicht, 3)
    ansicht._proxy_model.sort(COL_NAME)
    assert ansicht.install_row_for_selection() is None


# ── Die Install-Wege geben die Stelle weiter ──────────────────────────

class _Panel:
    def refresh_downloads(self):
        pass


class _Fenster:
    """Nur die Install-Wege; die Liste wird beim Framework-Vorfilter neu
    geladen, wie im echten Fenster."""
    from anvil._mainwindow.install import _InstallMixin as _M
    _on_install_mod = _M._on_install_mod
    _on_downloads_install = _M._on_downloads_install
    _on_archives_dropped_at = _M._on_archives_dropped_at
    _install_row_for_selection = _M._install_row_for_selection
    _install_anchor = _M._install_anchor
    _row_for_anchor = _M._row_for_anchor

    def __init__(self, view, framework=()):
        self._current_instance_path = Path("/x")
        self._bg3_installer = None
        self._game_panel = _Panel()
        self._mod_list_view = view
        self._framework = set(framework)
        self.aufrufe = []

    def _try_install_as_framework(self, p):
        if Path(p).name in self._framework:
            # Wie _reload_mod_list: neue Zeilen, Auswahl weg, oben eine Zeile mehr
            alt = self._mod_list_view.source_model()._rows
            self._mod_list_view.source_model().set_mods([_mod("Neu")] + list(alt))
            return True
        return False

    def _install_archives(self, archives, insert_at=None, reinstall_mod_path=None, body_place=None):
        rows = self._mod_list_view.source_model()._rows
        ziel = None if insert_at is None else (
            rows[insert_at].folder_name if insert_at < len(rows) else "")
        self.aufrufe.append(([a.name for a in archives], ziel))


def test_download_reiter_nimmt_die_auswahl(ansicht):
    _waehle(ansicht, 3)
    f = _Fenster(ansicht)
    f._on_downloads_install(["/a.zip"])
    assert f.aufrufe == [(["a.zip"], "C")]


def _menue(monkeypatch, dateien):
    import anvil._mainwindow.install as mod
    monkeypatch.setattr(mod.QFileDialog, "getOpenFileNames",
                        staticmethod(lambda *a, **k: (dateien, "")))


def test_menue_nimmt_die_auswahl(monkeypatch, ansicht):
    _menue(monkeypatch, ["/b.zip"])
    _waehle(ansicht, 2)
    f = _Fenster(ansicht)
    f._on_install_mod()
    assert f.aufrufe == [(["b.zip"], "B")]


def test_menue_ohne_auswahl_wie_bisher(monkeypatch, ansicht):
    _menue(monkeypatch, ["/b.zip"])
    f = _Fenster(ansicht)
    f._on_install_mod()
    assert f.aufrufe == [(["b.zip"], None)]


def test_framework_dabei_auswahl_bleibt(monkeypatch, ansicht):
    _menue(monkeypatch, ["/RED4ext.zip", "/b.zip"])
    _waehle(ansicht, 2)
    f = _Fenster(ansicht, framework={"RED4ext.zip"})
    f._on_install_mod()
    assert ansicht.get_selected_source_rows() == []  # Neuladen hat sie geleert
    assert f.aufrufe == [(["b.zip"], "B")]


def test_ganz_unten_bleibt_ganz_unten(monkeypatch, ansicht):
    _menue(monkeypatch, ["/RED4ext.zip", "/b.zip"])
    _waehle(ansicht, 7)
    f = _Fenster(ansicht, framework={"RED4ext.zip"})
    f._on_install_mod()
    assert f.aufrufe == [(["b.zip"], "")]


def test_ablegen_mit_framework_trifft_dieselbe_stelle(ansicht):
    f = _Fenster(ansicht, framework={"RED4ext.zip"})
    f._on_archives_dropped_at(["/RED4ext.zip", "/b.zip"], 4)
    assert f.aufrufe == [(["b.zip"], "C")]


# ── Echtes Fenster: die Liste ändert sich mitten in der Installation ──
# Beim ACU-Archiv legt Anvil vorher die Presets ab und lädt die Liste neu
# (ein neuer Preset-Trenner kommt ans Ende). Nachgestellt im Install-Dialog.

_ECHT = """
import zipfile
from pathlib import Path
import anvil._mainwindow.install as inst_mod
from anvil._mainwindow.helpers import _read_order, _write_order
from anvil.core.mod_list_io import write_global_modlist, write_active_mods

inst = Path.home() / "inst"
profiles = inst / ".profiles"
for p in ("Default", "Vanilla"):
    (profiles / p).mkdir(parents=True)
order = ["A_separator", "A1", "B_separator", "B1", "B2"]
for n in order:
    (inst / ".mods" / n).mkdir(parents=True)
write_global_modlist(profiles, order)
write_active_mods(profiles / "Vanilla", set(order))
(profiles / "profiles_order.json").write_text('["Default", "Vanilla"]')
fenster._current_instance_path = inst
fenster._current_profile_path = profiles / "Vanilla"
fenster._reload_mod_list()
model = fenster._mod_list_view.source_model()

def zwischendurch(dlg):
    neu = _read_order(fenster)
    (inst / ".mods" / "Spaet_separator").mkdir()
    (inst / ".mods" / "Oben").mkdir()
    _write_order(fenster, ["Oben"] + neu + ["Spaet_separator"])
    fenster._reload_mod_list()
    return 1
inst_mod.QuickInstallDialog.exec = zwischendurch

z = Path.home() / "Neu.zip"
with zipfile.ZipFile(z, "w") as zf:
    zf.writestr("Neu/archive/pc/mod/neu.archive", "x")
"""


def test_ganz_unten_bleibt_vor_spaet_angehaengtem(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_ECHT + """
fenster._install_archives([z], insert_at=len(model._rows))
ergebnis["liste"] = _read_order(fenster)
""")
    liste = ergebnis["liste"]
    assert liste.index("Neu") == liste.index("B2") + 1
    assert liste[-1] == "Spaet_separator"


def test_stelle_stimmt_trotz_neuer_zeile_oben(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_ECHT + """
zeilen = [r.folder_name for r in model._rows]
fenster._install_archives([z], insert_at=zeilen.index("B2"))
ergebnis["liste"] = _read_order(fenster)
""")
    liste = ergebnis["liste"]
    assert liste.index("Neu") == liste.index("B2") - 1
    assert liste[liste.index("Neu") - 1] == "B1"


_FREMD = """
from anvil.core.mod_entry import ModEntry
fenster._current_mod_entries.append(ModEntry(
    name="archive/pc/mod/hand.archive", display_name="hand.archive",
    enabled=True, priority=99, is_foreign=True, foreign_path=inst / "x",
    file_count=0, total_size=0))
fenster._mod_list_view.source_model().set_mods(
    fenster._mod_list_view.source_model()._rows + [
        __import__("anvil.models._mod_list_model.rows", fromlist=["ModRow"]).ModRow(
            True, "hand.archive", folder_name="archive/pc/mod/hand.archive",
            is_foreign=True)])
ergebnis["fremd_unten"] = model._rows[-1].is_foreign
"""


@pytest.mark.parametrize("stelle", ["ganz_unten", "fremde_zeile"])
def test_fremde_zeile_unten_aendert_nichts(hauptfenster_prozess, stelle):
    ziel = "len(model._rows)" if stelle == "ganz_unten" else "len(model._rows) - 1"
    ergebnis = hauptfenster_prozess(_ECHT + _FREMD + f"""
fenster._install_archives([z], insert_at={ziel})
ergebnis["liste"] = _read_order(fenster)
""")
    assert ergebnis["fremd_unten"]
    liste = ergebnis["liste"]
    assert liste.index("Neu") == liste.index("B2") + 1
    assert liste[-1] == "Spaet_separator"
