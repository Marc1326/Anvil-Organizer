"""Weg B (Marc 22.12.): Fächer bleiben nach Art. Kleidung kann von Hand „jeder
Körper“ bekommen (wie Schuhe), und AMM-/entSpawner-Daten zählen nicht als Skripte."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from anvil.core import wardrobe as W
from anvil.core import wardrobe_new as N

_YAML = "Items.Kleid:\n  $base: Items.GenericOuterChestClothing\n"
_CET = Path("bin/x64/plugins/cyber_engine_tweaks/mods")


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


def _kleid(tmp_path: Path, *dateien: Path) -> Path:
    d = tmp_path / "Diva"
    (d / "archive" / "pc" / "mod").mkdir(parents=True)
    (d / "archive" / "pc" / "mod" / "x.archive").write_bytes(b"")
    (d / "r6" / "tweaks").mkdir(parents=True)
    (d / "r6" / "tweaks" / "x.yaml").write_text(_YAML, encoding="utf-8")
    for datei in dateien:
        (d / datei).parent.mkdir(parents=True, exist_ok=True)
        (d / datei).write_text("", encoding="utf-8")
    return d


@pytest.mark.parametrize("datei", [
    _CET / "AppearanceMenuMod/Collabs/Custom Props/diva/diva_prop.lua",
    _CET / "appearancemenumod/Collabs/Custom Appearances/diva.lua",
    _CET / "entSpawner/data/spawnables/mesh/all/diva/diva.txt",
    _CET / "entSpawner/data/objects/diva.lua",
])
def test_amm_und_entspawner_daten_sind_keine_skripte(tmp_path, datei):
    d = _kleid(tmp_path, datei)
    pfade = ["mod\\diva_dress_ebb.mesh"]
    assert N.judge(d, "Diva", pfade, frozenset(), {"ebb"}) == (N.SURE, "top", "")


@pytest.mark.parametrize("datei", [
    _CET / "DivaMenu/init.lua",                       # eigene CET-Mod
    _CET / "AppearanceMenuMod/init.lua",             # AMM selbst, nicht seine Daten
    Path("r6/scripts/diva.reds"),
    Path("red4ext/plugins/diva/diva.dll"),
])
def test_echte_skripte_werden_weiter_gefragt(tmp_path, datei):
    d = _kleid(tmp_path, datei)
    pfade = ["mod\\diva_dress_ebb.mesh"]
    assert N.judge(d, "Diva", pfade, frozenset(), {"ebb"}) == (N.ASK, "top", N.WHY_SCRIPTS)


def test_koerper_fenster_schalter_jeder_koerper(app):
    from anvil.dialogs.wardrobe_ask_dialog import BodiesDialog
    koerper = list(W.BODIES.items())
    dlg = BodiesDialog(None, "Mantis", koerper, set())
    dlg.all_button.click()
    assert dlg.chosen() == set(W.BODIES)
    # Noch einmal: alle wieder aus
    dlg.all_button.click()
    assert dlg.chosen() == set()
    dlg.deleteLater()


def test_frage_fenster_zeigt_jeder_koerper(app):
    from anvil.core.translator import Translator, tr
    from anvil.dialogs.wardrobe_ask_dialog import WardrobeAskDialog
    t = Translator.instance()
    vorher = t.current_language
    t.load("de")
    try:
        dlg = WardrobeAskDialog(None, [("Mantis", "body", "Oberteile", True, set())],
                                [("Oberteile", "Oberteile")], list(W.BODIES.items()))
        dlg._koerper["Mantis"] = set(W.BODIES)
        dlg._show_bodies("Mantis")
        assert dlg._knoepfe["Mantis"].text() == tr("wardrobe.all_bodies")
        assert dlg.choices()["Mantis"] == ("Oberteile", set(W.BODIES))
        dlg.deleteLater()
    finally:
        t.load(vorher)


def test_liste_zeigt_jeder_koerper_statt_aller_namen(app):
    from anvil.core.translator import Translator, tr
    from anvil._mainwindow.wardrobe_text import bodies_text
    t = Translator.instance()
    vorher = t.current_language
    t.load("de")
    try:
        assert bodies_text(set(W.BODIES)) == tr("wardrobe.all_bodies")
        assert bodies_text({"ebb", "vanilla"}) == "Vanilla · EBB"
        assert bodies_text(set()) == ""
    finally:
        t.load(vorher)


def test_jeder_koerper_passt_auf_jeden_koerper():
    for body in W.BODIES:
        assert W.fits(body, set(W.BODIES)) is True


def test_koerper_ids_fenster_ohne_jeder_koerper(app):
    """Bei den Körper-IDs stehen nicht alle Körper zur Wahl: dort kein Knopf."""
    from anvil.dialogs.wardrobe_ask_dialog import BodiesDialog
    dlg = BodiesDialog(None, "Mantis", [("vanilla", "Vanilla"), ("eve", "EVE")], set(),
                       every_body=False)
    assert dlg.all_button is None
    dlg.deleteLater()


def test_zusatz_fuer_jeden_koerper_folgt_seiner_haupt_mod():
    """Handschuhe „Jeder Körper“ als Zusatz eines EBB-Kleids ziehen das Kleid
    nicht in jeden Körper -- sie folgen ihm, wie ein Schuh-Zusatz."""
    from anvil._mainwindow.wardrobe import _WardrobeMixin
    from anvil.core import wardrobe_ids as I
    from anvil.core import wardrobe_kind as K

    class _F(_WardrobeMixin):
        kern_koerper = {"ebb"}

        def _wardrobe_tags_own(self, name, settings):
            if name == "Handschuhe":
                return set(W.BODIES), set(W.BODIES), W.SOURCE_MANUAL, K.JEWELRY
            return self.kern_koerper, self.kern_koerper, W.SOURCE_ARCHIVE, K.OUTFIT

    s = {"addons": {"Handschuhe": "Kleid"}}
    f = _F()
    assert f._wardrobe_addon_bodies("Handschuhe", s) == set()
    # Eigene Körper einer normalen Mod zählen weiter
    assert f._wardrobe_addon_bodies("Kleid", s) == {"ebb"}
    eigene = {"Handschuhe": f._wardrobe_addon_bodies("Handschuhe", s)}
    daten = {"body": None, "ids": {}, "ask": {}}
    drin = I.members(daten, "vanilla", {"Kleid": {"ebb"}, "Handschuhe": set(W.BODIES)},
                     {"Handschuhe": "Kleid"}, eigene)
    assert "Kleid" not in drin


def test_zusatz_fuer_jeden_koerper_an_haupt_mod_ohne_koerper():
    """Auch an einer Haupt-Mod ohne Körper folgt er ihr -- sonst käme die
    Haupt-Mod über ihn in jeden Körper (Clipping)."""
    from anvil._mainwindow.wardrobe import _WardrobeMixin
    from anvil.core import wardrobe_kind as K

    class _F(_WardrobeMixin):
        def _wardrobe_tags_own(self, name, settings):
            if name == "Handschuhe":
                return set(W.BODIES), set(W.BODIES), W.SOURCE_MANUAL, K.JEWELRY
            return set(), set(), W.SOURCE_NAME, K.OUTFIT

    assert _F()._wardrobe_addon_bodies("Handschuhe", {"addons": {"Handschuhe": "Kleid"}}) == set()


def test_jeder_koerper_gilt_auch_fuer_spaetere_koerper(tmp_path, monkeypatch):
    """Gemerkt wird „*“, nicht die heutigen Körper -- ein neuer Körper gehört dazu."""
    d = tmp_path / "Mantis"
    d.mkdir()
    W.write_cached(d, set(W.BODIES), W.SOURCE_MANUAL, "")
    assert "wardrobeBodies = *" in (d / "meta.ini").read_text(encoding="utf-8")
    monkeypatch.setitem(W.BODIES, "neu", "Neu")
    assert W.read_cached(d)[0] == set(W.BODIES)
    assert "neu" in W.read_cached_kind(d)[0]
    # Aus dem Archiv gelesen: nur die Körper, die drin sind (kein „*“)
    W.write_cached(d, set(W.BODIES), W.SOURCE_ARCHIVE, "")
    assert "wardrobeBodies = *" not in (d / "meta.ini").read_text(encoding="utf-8")
    # Ein Teil der Körper bleibt eine Liste
    W.write_cached(d, {"ebb", "eve"}, W.SOURCE_MANUAL, "")
    assert W.read_cached(d)[0] == {"ebb", "eve"}
