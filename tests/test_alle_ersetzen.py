"""Mehrere Updates auf einmal: „Alle ersetzen“ (Marc 01.12.2026)."""

from __future__ import annotations

import pytest

from tests.test_aufbau_details import _INSTANZ


@pytest.fixture
def hauptfenster_prozess(hauptfenster_prozess):
    def ausfuehren(code: str) -> dict:
        return hauptfenster_prozess(code, design="Anvil Cyberpunk")
    return ausfuehren


def test_alle_ersetzen_fragt_nur_einmal(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_INSTANZ + """
import zipfile
import anvil._mainwindow.install as inst_mod
from anvil.dialogs.query_overwrite_dialog import OverwriteAction
from anvil.core.mod_metadata import write_meta_ini, read_meta_ini
from PySide6.QtWidgets import QDialog
mods = inst / ".mods"
write_meta_ini(mods / "Beta", {"category": "7", "notes": "meine Notiz"})
quelle = Path.home() / "dl"
quelle.mkdir()
def archiv(name, inhalt):
    pfad = quelle / f"{name}.zip"
    with zipfile.ZipFile(pfad, "w") as z:
        z.writestr(f"archive/pc/mod/{name.lower()}.archive", inhalt)
    return pfad
archive = [archiv("Alpha", "neu A"), archiv("Beta", "neu B"), archiv("Delta", "neu D")]

schnell, fragen = [], []
class _Schnell:
    def __init__(self, variants, mod_name, parent, **_k):
        self._name = mod_name
        schnell.append(mod_name)
    def exec(self):
        return QDialog.DialogCode.Accepted
    def mod_name(self):
        return self._name
    def category_id(self):
        return 0
class _Frage:
    def __init__(self, mod_name, parent=None, more_follow=False):
        fragen.append((mod_name, more_follow))
    def exec(self):
        return QDialog.DialogCode.Accepted
    def action(self):
        return OverwriteAction.REPLACE_ALL
inst_mod.QuickInstallDialog = _Schnell
inst_mod.QueryOverwriteDialog = _Frage
fenster._install_archives(archive)
ergebnis["schnell"] = schnell
ergebnis["fragen"] = fragen
ergebnis["alpha"] = sorted(p.name for p in (mods / "Alpha").rglob("*.archive"))
ergebnis["beta"] = [p.read_text() for p in (mods / "Beta").rglob("*.archive")]
ergebnis["beta_alt"] = (mods / "Beta" / "readme.txt").exists()
meta = read_meta_ini(mods / "Beta")
ergebnis["beta_meta"] = [meta.get("category"), meta.get("notes")]
ergebnis["delta"] = (mods / "Delta").is_dir()
""")
    # Alpha: Name-Frage und „Alle ersetzen“; Beta: gar keine Frage mehr; Delta ist neu
    assert ergebnis["fragen"] == [["Alpha", True]]
    assert ergebnis["schnell"] == ["Alpha", "Delta"]
    assert ergebnis["alpha"] == ["alpha.archive"]
    assert ergebnis["beta"] == ["neu B"]
    assert not ergebnis["beta_alt"], "Beta wurde nicht ersetzt"
    assert ergebnis["beta_meta"] == ["7", "meine Notiz"]
    assert ergebnis["delta"]


def test_letztes_archiv_ohne_alle_ersetzen(qtbot=None):
    from PySide6.QtWidgets import QApplication, QPushButton
    QApplication.instance() or QApplication([])
    from anvil.dialogs.query_overwrite_dialog import QueryOverwriteDialog
    einzeln = QueryOverwriteDialog("A")
    mehrere = QueryOverwriteDialog("A", more_follow=True)
    namen = lambda d: [b.objectName() for b in d.findChildren(QPushButton)]
    assert "replaceAllBtn" not in namen(einzeln)
    assert "replaceAllBtn" in namen(mehrere)
    einzeln.deleteLater()
    mehrere.deleteLater()
