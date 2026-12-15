"""Ein fehlender Ordner darf nicht so aussehen, als wären alle Mods weg.

Fehlt nur der Download-Ordner, lädt Anvil das Spiel ganz normal und fragt in
einem Fenster nach. Fehlt der Ordner der Mods oder Profile, bleibt die Liste
leer -- aber ein Fenster sagt deutlich, dass nichts gelöscht ist.
"""

from __future__ import annotations

from pathlib import Path

_INSTANZ = """
from pathlib import Path
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

fenster.plugin_loader.get_game = lambda kurz: None
basis = fenster.instance_manager.instances_path()

def instanz(name, pfade):
    ordner = basis / name
    for unter in (".mods/Mod A", ".downloads", ".profiles/Default", ".overwrite"):
        (ordner / unter).mkdir(parents=True, exist_ok=True)
    (ordner / ".profiles" / "modlist.txt").write_text("+Mod A\\n")
    (ordner / ".profiles" / "Default" / "modlist.txt").write_text("+Mod A\\n")
    ini = QSettings(str(ordner / ".anvil.ini"), QSettings.Format.IniFormat)
    ini.beginGroup("General")
    ini.setValue("game_name", name)
    ini.setValue("game_short_name", "probe")
    ini.setValue("selected_profile", "Default")
    ini.endGroup()
    ini.beginGroup("Paths")
    for schluessel, wert in pfade.items():
        ini.setValue(schluessel, wert)
    ini.endGroup()
    ini.sync()
    return ordner

def fenster_text(dlg):
    return dlg.findChild(type(dlg.message), "storageMissingText").text()

# Meldungen und Ordnerwahl ohne echte (blockierende) Fenster
import anvil._mainwindow.storage_missing as _sm
meldungen = []
_sm.QMessageBox.warning = lambda *a, **k: meldungen.append(a[2])
gewaehlt = {"ordner": ""}
_sm.QFileDialog.getExistingDirectory = lambda *a, **k: gewaehlt["ordner"]
"""


def test_fehlender_download_ordner_laedt_die_mods_trotzdem(hauptfenster_prozess, tmp_path):
    fehlt = tmp_path / "Downloads" / "Mods" / "CP" / "resources"
    ergebnis = hauptfenster_prozess(_INSTANZ + f"""
fehlt = Path({str(fehlt)!r})
(fehlt.parent / "Kleidung").mkdir(parents=True)
instanz("Spiel", {{"downloads_directory": str(fehlt)}})
dm = fenster._game_panel.download_manager()
ergebnis["geladen"] = fenster._apply_instance("Spiel")
QApplication.processEvents()
ergebnis["mods"] = [e.name for e in fenster._current_mod_entries]
ergebnis["ziel"] = dm.downloads_dir() is None
ergebnis["angelegt"] = fehlt.exists()
dlg = fenster._downloads_missing_dialog
ergebnis["fenster"] = dlg is not None and dlg.isVisible()
ergebnis["pfad_im_text"] = str(fehlt) in fenster_text(dlg)
# „Ordner neu anlegen“
dlg.create_button.click()
QApplication.processEvents()
ergebnis["danach_da"] = fehlt.is_dir()
ergebnis["danach_ziel"] = str(dm.downloads_dir())
ergebnis["danach_zu"] = fenster._downloads_missing_dialog is None
""")
    assert ergebnis["geladen"] is True
    assert ergebnis["mods"] == ["Mod A"]
    # Downloads gehen nicht ins Leere, und nichts wird ungefragt angelegt
    assert ergebnis["ziel"] is True
    assert ergebnis["angelegt"] is False
    assert ergebnis["fenster"] is True
    assert ergebnis["pfad_im_text"] is True
    assert ergebnis["danach_da"] is True
    assert ergebnis["danach_ziel"] == str(fehlt)
    assert ergebnis["danach_zu"] is True


def test_spaeter_fragt_in_dieser_sitzung_nicht_noch_einmal(hauptfenster_prozess, tmp_path):
    fehlt = tmp_path / "weg"
    ergebnis = hauptfenster_prozess(_INSTANZ + f"""
fehlt = Path({str(fehlt)!r})
instanz("Spiel", {{"downloads_directory": str(fehlt)}})
fenster._apply_instance("Spiel")
QApplication.processEvents()
dlg = fenster._downloads_missing_dialog
dlg.later_button.click()
QApplication.processEvents()
ergebnis["zu"] = fenster._downloads_missing_dialog is None
fenster._apply_instance("Spiel")
QApplication.processEvents()
neu = fenster._downloads_missing_dialog
ergebnis["wieder"] = neu is not None and neu.isVisible()
ergebnis["angelegt"] = fehlt.exists()
""")
    assert ergebnis == {"zu": True, "wieder": False, "angelegt": False}


def test_fehlender_mod_ordner_zeigt_ein_deutliches_fenster(hauptfenster_prozess, tmp_path):
    fehlt = tmp_path / "nicht-eingehaengt" / "Mods"
    ergebnis = hauptfenster_prozess(_INSTANZ + f"""
fehlt = Path({str(fehlt)!r})
instanz("Spiel", {{"mods_directory": str(fehlt)}})
ergebnis["geladen"] = fenster._apply_instance("Spiel")
QApplication.processEvents()
ergebnis["mods"] = len(fenster._current_mod_entries)
dlg = fenster._storage_missing_dialog
ergebnis["fenster"] = dlg is not None and dlg.isVisible()
text = fenster_text(dlg)
ergebnis["pfad_im_text"] = str(fehlt) in text
ergebnis["nicht_geloescht"] = tr("storage.missing_not_deleted") in text
ergebnis["angelegt"] = fehlt.exists()
""")
    assert ergebnis["geladen"] is False
    assert ergebnis["mods"] == 0
    assert ergebnis["fenster"] is True
    assert ergebnis["pfad_im_text"] is True
    assert ergebnis["nicht_geloescht"] is True
    assert ergebnis["angelegt"] is False


def test_nochmal_versuchen_laedt_wenn_der_ordner_wieder_da_ist(hauptfenster_prozess, tmp_path):
    mods = tmp_path / "platte" / "Mods"
    ergebnis = hauptfenster_prozess(_INSTANZ + f"""
mods = Path({str(mods)!r})
instanz("Spiel", {{"mods_directory": str(mods)}})
fenster.instance_manager.set_current_instance("Spiel")
fenster.switch_instance("Spiel")
QApplication.processEvents()
dlg = fenster._storage_missing_dialog
# Platte wieder angeschlossen
(mods / "Mod A").mkdir(parents=True)
dlg.retry_button.click()
QApplication.processEvents()
ergebnis["mods"] = [e.name for e in fenster._current_mod_entries]
ergebnis["zu"] = fenster._storage_missing_dialog is None
""")
    assert ergebnis == {"mods": ["Mod A"], "zu": True}


def test_kein_anlegen_wenn_der_ordner_darueber_fehlt(hauptfenster_prozess, tmp_path):
    # Platte nicht eingehängt: /mnt/platte ist leer, darunter fehlt alles
    platte = tmp_path / "mnt" / "platte"
    fehlt = platte / "Anvil" / "Downloads"
    leer = platte / "Downloads"
    ergebnis = hauptfenster_prozess(_INSTANZ + f"""
platte = Path({str(platte)!r})
platte.mkdir(parents=True)
for name, pfad in (("Tief", Path({str(fehlt)!r})), ("Leer", Path({str(leer)!r}))):
    instanz(name, {{"downloads_directory": str(pfad)}})
    fenster._apply_instance(name)
    QApplication.processEvents()
    fenster._downloads_missing_dialog.create_button.click()
    QApplication.processEvents()
ergebnis["inhalt"] = sorted(p.name for p in platte.rglob("*"))
ergebnis["meldungen"] = len(meldungen)
ergebnis["text"] = tr("storage.missing_create_refused", path=str(Path({str(leer)!r}))) in meldungen
ergebnis["ziel"] = fenster._game_panel.download_manager().downloads_dir() is None
""")
    assert ergebnis == {"inhalt": [], "meldungen": 2, "text": True, "ziel": True}


def test_download_ohne_ordner_fragt_auch_nach_spaeter(hauptfenster_prozess, tmp_path):
    fehlt = tmp_path / "weg"
    ergebnis = hauptfenster_prozess(_INSTANZ + f"""
fehlt = Path({str(fehlt)!r})
instanz("Spiel", {{"downloads_directory": str(fehlt)}})
fenster._apply_instance("Spiel")
QApplication.processEvents()
fenster._downloads_missing_dialog.later_button.click()
QApplication.processEvents()
ergebnis["bereit"] = fenster._downloads_ready()
dlg = fenster._downloads_missing_dialog
ergebnis["fenster"] = dlg is not None and dlg.isVisible()
dlg.later_button.click()
QApplication.processEvents()
# Platte wird nachträglich eingehängt
fehlt.mkdir()
ergebnis["danach"] = fenster._downloads_ready()
ergebnis["ziel"] = str(fenster._game_panel.download_manager().downloads_dir())
""")
    assert ergebnis == {"bereit": False, "fenster": True, "danach": True, "ziel": str(fehlt)}


def test_anderen_mod_ordner_waehlen(hauptfenster_prozess, tmp_path):
    alt = tmp_path / "alte-platte" / "Mods"
    falsch = tmp_path / "leer"
    richtig = tmp_path / "neue-platte" / "Mods"
    ergebnis = hauptfenster_prozess(_INSTANZ + f"""
instanz("Spiel", {{"mods_directory": {str(alt)!r}}})
fenster.instance_manager.set_current_instance("Spiel")
fenster.switch_instance("Spiel")
QApplication.processEvents()
Path({str(falsch)!r}).mkdir()
gewaehlt["ordner"] = {str(falsch)!r}
fenster._storage_missing_dialog.choose_button.click()
QApplication.processEvents()
ergebnis["falsch_meldung"] = len(meldungen)
ergebnis["falsch_geladen"] = len(fenster._current_mod_entries)
ergebnis["ini_alt"] = fenster.instance_manager.load_instance("Spiel")["path_mods_directory"]
(Path({str(richtig)!r}) / "Mod A").mkdir(parents=True)
(Path({str(richtig)!r}) / "Mod A" / "meta.ini").write_text("[General]")
gewaehlt["ordner"] = {str(richtig)!r}
fenster._storage_missing_dialog.choose_button.click()
QApplication.processEvents()
ergebnis["mods"] = [e.name for e in fenster._current_mod_entries]
ergebnis["ini_neu"] = fenster.instance_manager.load_instance("Spiel")["path_mods_directory"]
""")
    assert ergebnis["falsch_meldung"] == 1
    assert ergebnis["falsch_geladen"] == 0
    assert ergebnis["ini_alt"] == str(alt)
    assert ergebnis["mods"] == ["Mod A"]
    assert ergebnis["ini_neu"] == str(richtig)


def test_spielwechsel_schliesst_das_fenster(hauptfenster_prozess, tmp_path):
    fehlt = tmp_path / "platte" / "Mods"
    ergebnis = hauptfenster_prozess(_INSTANZ + f"""
instanz("Kaputt", {{"mods_directory": {str(fehlt)!r}}})
instanz("Gut", {{}})
fenster.instance_manager.set_current_instance("Kaputt")
fenster.switch_instance("Kaputt")
QApplication.processEvents()
dlg = fenster._storage_missing_dialog
ergebnis["offen"] = dlg is not None and dlg.isVisible()
fenster.switch_instance("Gut")
QApplication.processEvents()
ergebnis["danach"] = fenster._storage_missing_dialog is None
ergebnis["mods"] = [e.name for e in fenster._current_mod_entries]
""")
    assert ergebnis == {"offen": True, "danach": True, "mods": ["Mod A"]}


def test_leerer_einhaengepunkt_wird_nirgends_angenommen(tmp_path, monkeypatch):
    import anvil._mainwindow.storage_missing as sm
    mnt = tmp_path / "mnt"
    platte = mnt / "platte"
    platte.mkdir(parents=True)
    monkeypatch.setattr(sm, "_MOUNT_ROOTS", (mnt,))
    assert sm._empty_mount_point(platte)
    assert not sm.may_create(platte / "Downloads")
    assert sm._nearest_existing(platte / "Anvil" / "Downloads") == Path.home()
    assert not sm.looks_like("overwrite", platte)
    (platte / "Daten").mkdir()
    assert not sm._empty_mount_point(platte)
    assert sm.may_create(platte / "Downloads")


def test_ordner_eines_anderen_bereichs_wird_abgelehnt(tmp_path):
    from types import SimpleNamespace
    import anvil._mainwindow.storage_missing as sm
    namen = ("mods", "downloads", "profiles", "overwrite", "backups", "cache", "frameworks")
    paths = SimpleNamespace(**{n: tmp_path / f".{n}" for n in namen})
    for n in namen:
        getattr(paths, n).mkdir()
    (paths.mods / "Mod A").mkdir()
    assert not sm.looks_like("overwrite", paths.mods, paths)
    assert not sm.looks_like("overwrite", paths.mods / "Mod A", paths)
    assert not sm.looks_like("overwrite", tmp_path, paths)
    neu = tmp_path / "neu"
    neu.mkdir()
    assert sm.looks_like("overwrite", neu, paths)
    fremd = tmp_path / "Skyrim" / ".mods"        # Mod-Ordner eines anderen Spiels
    (fremd / "Mod X").mkdir(parents=True)
    (fremd / "Mod X" / "meta.ini").write_text("[General]")
    assert not sm.looks_like("overwrite", fremd, paths)
    assert not sm.looks_like("frameworks", neu, paths)      # leer: keine Frameworks
    (neu / "CET").mkdir()
    assert sm.looks_like("frameworks", neu, paths)


def test_mod_ordner_eines_anderen_spiels_passt_nicht(tmp_path):
    from types import SimpleNamespace
    import anvil._mainwindow.storage_missing as sm
    profiles = tmp_path / ".profiles"
    (profiles / "Default").mkdir(parents=True)
    (profiles / "Default" / "modlist.txt").write_text(
        "+Kleidung_separator\n+Mod A\n+Mod B\n-Mod C\n", encoding="utf-8")
    paths = SimpleNamespace(profiles=profiles, mods=tmp_path / "weg", downloads=tmp_path / "d",
                            overwrite=tmp_path / "o", backups=tmp_path / "b",
                            cache=tmp_path / "c", frameworks=tmp_path / "f")
    fremd = tmp_path / "fremd"
    (fremd / "Skyrim Mod").mkdir(parents=True)
    (fremd / "Skyrim Mod" / "meta.ini").write_text("[General]")
    assert not sm.looks_like("mods", fremd, paths)
    richtig = tmp_path / "richtig"
    for n in ("Mod A", "Mod B"):
        (richtig / n).mkdir(parents=True)
    assert sm.looks_like("mods", richtig, paths)


def test_platte_waehrend_der_sitzung_abgezogen(hauptfenster_prozess, tmp_path):
    ordner = tmp_path / "platte" / "Downloads"
    ergebnis = hauptfenster_prozess(_INSTANZ + f"""
ordner = Path({str(ordner)!r})
ordner.mkdir(parents=True)
instanz("Spiel", {{"downloads_directory": str(ordner)}})
fenster._apply_instance("Spiel")
QApplication.processEvents()
dm = fenster._game_panel.download_manager()
ergebnis["vorher"] = str(dm.downloads_dir())
ordner.rmdir()
ergebnis["bereit"] = fenster._downloads_ready()
ergebnis["ziel"] = dm.downloads_dir()
ergebnis["fenster"] = fenster._downloads_missing_dialog is not None
ergebnis["angelegt"] = ordner.exists()
ordner.mkdir()
ergebnis["wieder"] = fenster._downloads_ready()
ergebnis["fenster_zu"] = fenster._downloads_missing_dialog is None
""")
    assert ergebnis == {"vorher": str(ordner), "bereit": False, "ziel": None, "fenster": True,
                        "angelegt": False, "wieder": True, "fenster_zu": True}


def test_gesperrtes_spiel_installiert_und_laedt_nichts(hauptfenster_prozess, tmp_path):
    fehlt = tmp_path / "platte" / "Mods"
    archiv = tmp_path / "Mod B.zip"
    ergebnis = hauptfenster_prozess(_INSTANZ + f"""
import zipfile
with zipfile.ZipFile({str(archiv)!r}, "w") as z:
    z.writestr("archive/pc/mod/b.archive", "x")
instanz("Spiel", {{"mods_directory": {str(fehlt)!r}}})
fenster.instance_manager.set_current_instance("Spiel")
fenster.switch_instance("Spiel")
QApplication.processEvents()
fenster._close_missing_windows()
ergebnis["bereit"] = fenster._downloads_ready()
ergebnis["fenster"] = fenster._storage_missing_dialog is not None
fenster._close_missing_windows()
fenster._install_archives([Path({str(archiv)!r})])
QApplication.processEvents()
ergebnis["angelegt"] = Path({str(fehlt)!r}).exists()
ergebnis["fenster2"] = fenster._storage_missing_dialog is not None
""")
    assert ergebnis == {"bereit": False, "fenster": True, "angelegt": False, "fenster2": True}


def test_download_ohne_zielordner_legt_nichts_an(tmp_path):
    from anvil.core.download_manager import _DownloadWorker
    ziel = tmp_path / "platte" / "Downloads" / "a.zip"
    w = _DownloadWorker("http://127.0.0.1:9/a.zip", ziel)
    fehler = []
    w.error.connect(fehler.append)
    w.run()
    assert fehler and "Downloads" in fehler[0]
    assert not ziel.parent.exists()


def test_collection_endet_ohne_download_ordner():
    from types import SimpleNamespace
    from unittest import mock
    from anvil._mainwindow.collections import _CollectionsMixin, _Lauf
    from anvil.core.translator import tr
    mods = [SimpleNamespace(mod_id=i, file_id=i, choices=None, name=f"M{i}") for i in (1, 2)]
    lauf = _Lauf(coll=SimpleNamespace(mods=mods), items={}, offen=[0, 1], separator="",
                 rang={}, gesamt=2, wache=mock.Mock())
    w = SimpleNamespace(_coll_lauf=lauf, _game_running=False, _game_panel=mock.Mock(),
                        _update_is_loading=lambda _s: False, _handle_nxm_link=mock.Mock(),
                        _downloads_ready=mock.Mock(return_value=False),
                        _collection_end=mock.Mock())
    w._game_panel.is_game_running.return_value = False
    for name in ("_collection_next", "_collection_done"):
        setattr(w, name, getattr(_CollectionsMixin, name).__get__(w))
    with mock.patch("anvil._mainwindow.collections.QTimer.singleShot",
                    side_effect=lambda _ms, f: f()):
        w._collection_next()
    w._handle_nxm_link.assert_not_called()
    w._downloads_ready.assert_called_once()
    w._collection_end.assert_called_once()
    assert lauf.grund == tr("status.no_downloads_folder") and lauf.ausgelassen == [0]


def test_leerer_ordner_auf_eingehaengter_platte_ist_normal(tmp_path, monkeypatch):
    import os as _os
    import anvil._mainwindow.storage_missing as sm
    mnt = tmp_path / "mnt"
    leer = mnt / "Gaming" / "Neu"
    leer.mkdir(parents=True)
    monkeypatch.setattr(sm, "_MOUNT_ROOTS", (mnt,))
    assert sm._empty_mount_point(leer)
    echt = Path.stat

    def andere_platte(self, *a, **k):
        st = echt(self, *a, **k)
        if self == mnt:
            werte = list(st)
            werte[2] = st.st_dev + 1     # st_dev
            return _os.stat_result(werte)
        return st
    monkeypatch.setattr(Path, "stat", andere_platte)
    assert not sm._empty_mount_point(leer)


def test_overwrite_mit_profilen_darin_passt_nicht(tmp_path):
    import anvil._mainwindow.storage_missing as sm
    ordner = tmp_path / "x"
    (ordner / "Default").mkdir(parents=True)
    (ordner / "Default" / "modlist.txt").write_text("+A\n")
    assert not sm.looks_like("overwrite", ordner)
    assert not sm.looks_like("cache", ordner)
    assert sm.looks_like("backups", ordner)       # Sicherungen enthalten Profile


def test_gesperrt_profile_trenner_frameworks_und_zustand(hauptfenster_prozess, tmp_path):
    fehlt = tmp_path / "platte" / "Mods"
    ergebnis = hauptfenster_prozess(_INSTANZ + f"""
instanz("Spiel", {{"mods_directory": {str(fehlt)!r}}})
fenster.instance_manager.set_current_instance("Spiel")
fenster.switch_instance("Spiel")
QApplication.processEvents()
s = fenster._settings()
s.setValue("ModList/collapsed_separators", ["Kleidung_separator"])
s.setValue("ModList/remember_filters", True)
s.setValue("ModList/saved_filter_cats", [3])
fenster._save_ui_state()
ergebnis["eingeklappt"] = list(s.value("ModList/collapsed_separators") or [])
ergebnis["filter"] = [int(x) for x in (s.value("ModList/saved_filter_cats") or [])]
ergebnis["leiste_an"] = fenster._profile_bar.isEnabled()
fenster._on_profile_created("Neu")
fenster._on_profile_changed("Default")
ergebnis["profil"] = fenster._current_profile_path
ergebnis["framework"] = fenster._try_install_as_framework(Path("x.zip"))
fenster._ctx_create_separator()
ergebnis["angelegt"] = Path({str(fehlt)!r}).exists()
# Ordner eines anderen Spiels als Mod-Ordner wählen
andere = fenster.instance_manager.instances_path() / "Andere" / ".mods" / "Mod A"
andere.mkdir(parents=True)
(andere / "meta.ini").write_text("[General]")
gewaehlt["ordner"] = str(andere.parent)
meldungen.clear()
fenster._storage_take("Spiel", fenster._storage_blocked[1])
ergebnis["fremd_meldung"] = len(meldungen)
ergebnis["fremd_ini"] = fenster.instance_manager.load_instance("Spiel")["path_mods_directory"]
""")
    assert ergebnis == {"eingeklappt": ["Kleidung_separator"], "filter": [3], "leiste_an": False,
                        "profil": None, "framework": False, "angelegt": False,
                        "fremd_meldung": 1, "fremd_ini": str(fehlt)}


def test_gesperrt_weitere_wege_und_wieder_frei(hauptfenster_prozess, tmp_path):
    fehlt = tmp_path / "platte" / "Mods"
    ergebnis = hauptfenster_prozess(_INSTANZ + f"""
from unittest import mock
fehlt = Path({str(fehlt)!r})
instanz("Spiel", {{"mods_directory": str(fehlt)}})
fenster.instance_manager.set_current_instance("Spiel")
fenster.switch_instance("Spiel")
QApplication.processEvents()
profile = fenster.instance_manager.instances_path() / "Spiel" / ".profiles"
vorher = sorted(p.name for p in profile.iterdir())
fenster._on_profile_created("Zwei")
fenster._on_profile_renamed("Default", "Neu")
fenster._on_profile_deleted("Default")
fenster._on_profiles_reordered(["Default"])
ergebnis["profile_gleich"] = sorted(p.name for p in profile.iterdir()) == vorher
with mock.patch("anvil._mainwindow.mod_context_menu.QMenu") as menue:
    fenster._on_mod_context_menu(fenster.pos())
ergebnis["menue"] = menue.called
fenster._ctx_create_subseparator()
fenster._on_fw_archives_dropped([str(fehlt.parent / "x.zip")])
fenster._on_fw_active_toggle({{"name": "CET", "installed": True}})
ergebnis["fw_liste"] = fenster._mod_list_view._fw_tree.topLevelItemCount()
ergebnis["angelegt"] = fehlt.exists()
# „Neu laden“ ist bei Sperre „Nochmal versuchen“
(fehlt / "Mod A").mkdir(parents=True)
(fehlt / "Mod A" / "meta.ini").write_text("[General]")
fenster._close_missing_windows()
fenster._on_menu_refresh()
QApplication.processEvents()
ergebnis["mods"] = [e.name for e in fenster._current_mod_entries]
ergebnis["leiste_an"] = fenster._profile_bar.isEnabled()
""")
    assert ergebnis == {"profile_gleich": True, "menue": False, "fw_liste": 0, "angelegt": False,
                        "mods": ["Mod A"], "leiste_an": True}


def test_marker_entscheidet_beim_waehlen(hauptfenster_prozess, tmp_path):
    fehlt = tmp_path / "platte" / "Overwrite"
    fremd = tmp_path / "fremd"
    passend = tmp_path / "passend"
    ergebnis = hauptfenster_prozess(_INSTANZ + f"""
from anvil.core.storage_markers import write_location_marker
instanz("Spiel", {{"overwrite_directory": {str(fehlt)!r}}})
fenster.instance_manager.set_current_instance("Spiel")
fenster.switch_instance("Spiel")
QApplication.processEvents()
fremd, passend = Path({str(fremd)!r}), Path({str(passend)!r})
fremd.mkdir(); passend.mkdir()
write_location_marker(fremd, instance_id="andere-instanz", component="overwrite")
write_location_marker(passend, instance_id=fenster.instance_manager.ensure_instance_id("Spiel"),
                      component="overwrite")
status = fenster._storage_blocked[1]
gewaehlt["ordner"] = str(fremd)
meldungen.clear()
ergebnis["fremd"] = fenster._storage_take("Spiel", status)
ergebnis["meldung"] = len(meldungen)
gewaehlt["ordner"] = str(passend)
ergebnis["passend"] = fenster._storage_take("Spiel", status)
ergebnis["geladen"] = fenster._current_profile_path is not None
""")
    assert ergebnis == {"fremd": False, "meldung": 1, "passend": True, "geladen": True}


def test_profile_mit_mod_ordner_daneben(tmp_path):
    from types import SimpleNamespace
    import anvil._mainwindow.storage_missing as sm
    paths = SimpleNamespace(mods=tmp_path / "weg" / "Mods", profiles=tmp_path / "weg" / "Profiles",
                            downloads=tmp_path / "d", overwrite=tmp_path / "o",
                            backups=tmp_path / "b", cache=tmp_path / "c", frameworks=tmp_path / "f")
    for platte, mods in (("richtig", ("Mod A", "Mod B")), ("falsch", ("Mod X",))):
        prof = tmp_path / platte / "Profiles" / "Default"
        prof.mkdir(parents=True)
        (prof / "modlist.txt").write_text("+Mod A\n+Mod B\n", encoding="utf-8")
        for m in mods:
            (tmp_path / platte / "Mods" / m).mkdir(parents=True)
    assert sm.looks_like("profiles", tmp_path / "richtig" / "Profiles", paths)
    assert not sm.looks_like("profiles", tmp_path / "falsch" / "Profiles", paths)


def test_platte_abgezogen_beim_spielwechsel_schreibt_nichts(hauptfenster_prozess, tmp_path):
    platte = tmp_path / "platte"
    ergebnis = hauptfenster_prozess(_INSTANZ + f"""
import shutil
platte = Path({str(platte)!r})
(platte / "Mods" / "Mod A").mkdir(parents=True)
(platte / "Mods" / "Mod A" / "meta.ini").write_text("[General]")
(platte / "Profiles" / "Default").mkdir(parents=True)
(platte / "Profiles" / "Default" / "modlist.txt").write_text("+Mod A\\n")
instanz("Spiel", {{"mods_directory": str(platte / "Mods"),
                   "profiles_directory": str(platte / "Profiles")}})
instanz("Gut", {{}})
fenster.instance_manager.set_current_instance("Spiel")
fenster.switch_instance("Spiel")
QApplication.processEvents()
ergebnis["geladen"] = [e.name for e in fenster._current_mod_entries]
shutil.rmtree(platte)
fenster.switch_instance("Gut")
QApplication.processEvents()
ergebnis["angelegt"] = platte.exists()
""")
    assert ergebnis == {"geladen": ["Mod A"], "angelegt": False}
