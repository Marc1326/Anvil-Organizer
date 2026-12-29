"""Fenster vor einem einzelnen Mod-Update: Änderungen kommen nach, Knöpfe entscheiden."""

import pytest

_VOR = """
import json, time
from types import SimpleNamespace
from PySide6.QtCore import QTimer
from anvil.core import nexus_updates
from anvil.dialogs.update_dialog import UpdateDialog
ANTWORT = %r
def get(self, pfad):
    ergebnis["pfad"] = pfad
    time.sleep(0.2)
    if ANTWORT is None:
        raise OSError("kein Netz")
    return ANTWORT
nexus_updates.NexusClient.get = get
links = []
fenster._handle_nxm_link = lambda link: links.append((link.mod_id, link.file_id))
fenster._updates_slug = lambda: "cyberpunk2077"
fenster._game_patch_update_ok = lambda e: True
mod = SimpleNamespace(name="A", display_name="Mod A", version="1.0", newest_version="1.2",
                      nexus_id=7, file_id=1, newest_file_id=2)
def klick():
    dlg = next((w for w in app.topLevelWidgets() if isinstance(w, UpdateDialog) and w.isVisible()), None)
    if dlg is None:
        return QTimer.singleShot(50, klick)
    ergebnis.setdefault("zuerst", dlg._aenderungen.text())
    if ergebnis["zuerst"] == dlg._aenderungen.text() and WARTEN:
        return QTimer.singleShot(50, klick)
    ergebnis["text"] = dlg._aenderungen.text()
    (dlg._holen.click if JA else dlg.reject)()
"""


@pytest.mark.parametrize("ja", [True, False])
def test_aenderungen_kommen_nach_und_der_knopf_entscheidet(hauptfenster_prozess, ja):
    antwort = {"1.2": ["Neu &amp; gut"], "1.1": ["Dazwischen"], "1.0": ["Alt"]}
    e = hauptfenster_prozess(_VOR % antwort + f"""
WARTEN, JA = True, {ja}
QTimer.singleShot(50, klick)
fenster._update_get_entry(mod)
ergebnis["links"] = links
""")
    assert e["pfad"].endswith("/games/cyberpunk2077/mods/7/changelogs.json")
    assert "Neu &amp; gut" in e["text"] and "Dazwischen" in e["text"] and "Alt" not in e["text"]
    assert e["links"] == ([[7, 2]] if ja else [])


def test_ohne_antwort_steht_ein_hinweis(hauptfenster_prozess):
    e = hauptfenster_prozess(_VOR % None + """
from anvil.core.translator import tr
WARTEN, JA = True, False
QTimer.singleShot(50, klick)
fenster._update_get_entry(mod)
ergebnis["soll"] = tr("updates.changes_loading"), tr("updates.changes_failed")
""")
    assert [e["zuerst"], e["text"]] == e["soll"]


def test_schnell_zugemacht_das_beenden_wartet(hauptfenster_prozess):
    e = hauptfenster_prozess(_VOR % None + """
WARTEN, JA = False, False
QTimer.singleShot(0, klick)
fenster._update_get_entry(mod)
ergebnis["laeuft"] = len(fenster._updates_stopped)
fenster._updates_stop()
ergebnis["danach"] = len(fenster._updates_stopped)
ergebnis["links"] = links
""")
    assert e["laeuft"] == 1 and e["danach"] == 0 and e["links"] == []


@pytest.mark.parametrize("neu", [0, 1])
@pytest.mark.parametrize("ja", [True, False])
def test_unbekannte_datei_zeigt_das_fenster_und_oeffnet_erst_dann_nexus(hauptfenster_prozess, neu, ja):
    e = hauptfenster_prozess(_VOR % {"1.2": ["Neu"]} + f"""
from anvil._mainwindow import updates
from anvil.core.translator import tr
seiten = []
updates.host_open_url = seiten.append
mod.newest_file_id = {neu}
WARTEN, JA = True, {ja}
def knopf():
    dlg = next((w for w in app.topLevelWidgets() if isinstance(w, UpdateDialog) and w.isVisible()), None)
    if dlg is None:
        return QTimer.singleShot(20, knopf)
    ergebnis["knopf"] = dlg._holen.text(), dlg._seite_knopf.isHidden()
    ergebnis["vorher"] = list(seiten)
    klick()
QTimer.singleShot(20, knopf)
QTimer.singleShot(8000, lambda: [w.reject() for w in app.topLevelWidgets() if isinstance(w, UpdateDialog)])
fenster._update_get_entry(mod)
ergebnis.update(links=links, seiten=seiten, gemerkt=list(fenster._update_mod_requests), soll=tr("context.fw_open_nexus"))
""")
    assert "knopf" in e, "kein Fenster gezeigt"
    assert e["knopf"][1] and e["vorher"] == [] and e["links"] == []
    assert "Neu" in e["text"]
    assert e["seiten"] == (["https://www.nexusmods.com/cyberpunk2077/mods/7?tab=files"] if ja else [])
    assert e["gemerkt"] == ([7] if ja else [])
    assert e["knopf"][0] == e["soll"]
