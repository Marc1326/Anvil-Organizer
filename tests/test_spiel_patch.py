"""Spiel-Patches bei Cyberpunk: Version, Warnungen, Sanduhr (Marc 16.12.2026).

Anlass: Always First Equip 2.2.3 (fuer 2.51) brach auf Spiel 2.50 das
Uebersetzen aller Skripte ab; am 15.12. liefen auf 2.51 neun Mods nicht.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from anvil.core import framework_updates as fu
from anvil.core import game_patch as gp
from anvil.core import nexus_updates as nu
from anvil.core.mod_metadata import read_meta_ini, write_meta_ini

PATCH_251 = 1796728272          # 08.12.2026, „Patch 2.51 hits Cyberpunk 2077!“
AFE_223 = 1797255540            # 14.12.2026, Always First Equip 2.2.3
VOR_251 = 1796000000            # 29.11.2026


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


# ── Versionen ────────────────────────────────────────────────────────

def test_spielversionen_vergleichen():
    assert gp.same_game("2.5", "2.50")
    assert gp.is_newer_game("2.51", "2.50") and gp.is_newer_game("2.51", "2.5")
    assert gp.is_newer_game("2.6", "2.51")
    assert gp.is_newer_game("2.31", "2.3") and gp.is_newer_game("2.2", "2.12")
    assert not gp.is_newer_game("2.50", "2.51")
    assert not gp.is_newer_game("", "2.50") and not gp.is_newer_game("2.51", "")


def test_patch_aus_ueberschriften():
    assert gp.patch_from_title("Patch 2.51 hits Cyberpunk 2077!") == "2.51"
    assert gp.patch_from_title("Cyberpunk 2077's Edgerunners 2 Update (2.5) is out now!") == "2.5"
    assert gp.patch_from_title("Update 2.3 Patch Notes") == "2.3"
    assert gp.patch_from_title("Patch 2.31") == "2.31"
    # Ankuendigungen sind noch kein Patch
    assert gp.patch_from_title(
        "REDstreams — Cyberpunk 2077: Edgerunners 2 Update (2.5) is coming!") == ""
    assert gp.patch_from_title("Welcome to Cyberpunk: Night City Stories") == ""
    assert gp.patch_from_title("5th Anniversary Trailer — City of Legends") == ""


def test_neuester_patch_aus_den_neuigkeiten():
    items = [
        {"title": "Welcome to Cyberpunk: Night City Stories", "date": 1797000000},
        {"title": "Patch 2.51 hits Cyberpunk 2077!", "date": PATCH_251},
        {"title": "Cyberpunk 2077's Edgerunners 2 Update (2.5) is out now!", "date": 1792600000},
        {"title": "REDstreams — Edgerunners 2 Update (2.5) is coming!", "date": 1792500000},
        {"title": "Patch 2.31", "date": 1757600000},
    ]
    assert gp.patch_from_news(items) == gp.Patch("2.51", PATCH_251)
    # Zwei Beitraege zum selben Patch: der erste zaehlt
    items.append({"title": "Hotfix 2.51 notes", "date": PATCH_251 + 86400})
    assert gp.patch_from_news(items).date == PATCH_251
    assert gp.patch_from_news([]) == gp.Patch()


def test_steam_hat_ein_update_vorgemerkt():
    assert not gp.steam_update_pending({})
    assert not gp.steam_update_pending(
        {"StateFlags": "4", "buildid": "26161058", "TargetBuildID": "26161058"})
    assert gp.steam_update_pending({"StateFlags": "6", "buildid": "26161058"})
    assert gp.steam_update_pending(
        {"StateFlags": "4", "buildid": "26161058", "TargetBuildID": "27201887"})
    assert not gp.steam_update_pending({"StateFlags": "4", "buildid": "1", "TargetBuildID": "0"})


def test_appmanifest_lesen(tmp_path):
    spiel = tmp_path / "steamapps" / "common" / "Cyberpunk 2077"
    spiel.mkdir(parents=True)
    (tmp_path / "steamapps" / "appmanifest_1091500.acf").write_text(
        '"AppState"\n{\n\t"appid"\t\t"1091500"\n\t"StateFlags"\t\t"4"\n'
        '\t"buildid"\t\t"26161058"\n\t"TargetBuildID"\t\t"26161058"\n}\n')
    staat = gp.read_appmanifest(spiel, 1091500)
    assert staat["buildid"] == "26161058"
    assert gp.read_appmanifest(tmp_path / "gibtsnicht", 1091500) == {}
    assert gp.read_appmanifest(None, 1091500) == {}


def test_installierte_version_nach_steam_update():
    patch = gp.Patch("2.51", PATCH_251)
    vorher = {"buildid": "26161058", "LastUpdated": str(PATCH_251 - 10)}
    assert gp.installed_version("2.50", "26161058", vorher, patch) == "2.50"
    # Steam hat aktualisiert, das Spiel lief seither nicht
    nachher = {"buildid": "27201887", "LastUpdated": str(PATCH_251 + 3600)}
    assert gp.installed_version("2.50", "26161058", nachher, patch) == "2.51"
    # Ohne Steam (GOG/Epic): nur das Log
    assert gp.installed_version("2.50", "", {}, patch) == "2.50"


# ── Mods ─────────────────────────────────────────────────────────────

def _datei(pfad: Path) -> None:
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_text("x")


def test_empfindliche_mods(tmp_path):
    dll = tmp_path / "VNS"
    _datei(dll / "red4ext" / "plugins" / "VNS" / "VNS_Core.dll")
    _datei(dll / "r6" / "scripts" / "vns.reds")
    skript = tmp_path / "Always First Equip"
    _datei(skript / "R6" / "Scripts" / "alwaysFirstEquip.reds")   # Gross/klein egal
    kleid = tmp_path / "Kleid"
    _datei(kleid / "archive" / "pc" / "mod" / "kleid.archive")
    assert gp.sensitivity(dll) == "dll"
    assert gp.sensitivity(skript) == "script"
    assert gp.sensitivity(kleid) == ""
    assert gp.sensitivity(None) == ""


def test_genannte_spielversionen():
    assert gp.mentioned_versions("Always First Equip 2557 2.2.3 2026-12-14T13-39Z") == ""
    assert gp.mentioned_versions("Main", "Updated for patch 2.51. Needs Codeware 1.22") == "2.51,1.22"
    assert gp.mentioned_versions("for 2.5 and 2.31") == "2.5,2.31"


def test_update_risiko_always_first_equip():
    patch = gp.Patch("2.51", PATCH_251)
    # Der Fall vom 16.12.: nach dem Patch hochgeladen, Skript-Mod, Spiel 2.50
    assert gp.update_risk("2.50", patch, True, AFE_223, "")
    # Vor dem Patch hochgeladen: fuer 2.50 gemacht
    assert not gp.update_risk("2.50", patch, True, VOR_251, "")
    # nennt 2.51 -- auch mit altem Datum
    assert gp.update_risk("2.50", patch, True, VOR_251, "2.51")
    assert not gp.update_risk("2.50", patch, True, VOR_251, "1.22,2.5")
    # Kleidung bricht nicht
    assert not gp.update_risk("2.50", patch, False, AFE_223, "2.51")
    # Spiel schon aktuell / Version unbekannt
    assert not gp.update_risk("2.51", patch, True, AFE_223, "")
    assert not gp.update_risk("", patch, True, AFE_223, "")
    assert not gp.update_risk("2.50", gp.Patch(), True, AFE_223, "")


# ── Logs (echte Zeilen vom 15./16.12.) ───────────────────────────────

R4_251 = """\
[2026-12-15 21:44:39.387] [info    ] [   372] [RED4ext] RED4ext (v1.32.0) is initializing...
[2026-12-15 21:44:39.387] [info    ] [   372] [RED4ext] Product version: 2.51
[2026-12-15 21:44:39.387] [info    ] [   372] [RED4ext] File version: 3.0.88.65183
[2026-12-15 21:44:42.500] [info    ] [   372] [RED4ext] Loading plugin from 'S:\\steamapps\\common\\Cyberpunk 2077\\red4ext\\plugins\\00_NCAWardrobeGuard\\NCAWardrobeGuard.dll'...
[2026-12-15 21:44:42.522] [warning ] [   372] [RED4ext] NCA Wardrobe Guard (version: 1.1.0) is incompatible with the current patch. The requested runtime of the plugin is 3.0.88.46235
[2026-12-15 21:44:42.600] [info    ] [   372] [RED4ext] Loading plugin from 'S:\\steamapps\\common\\Cyberpunk 2077\\red4ext\\plugins\\ArchiveXL\\ArchiveXL.dll'...
[2026-12-15 21:44:42.610] [info    ] [   372] [RED4ext] ArchiveXL (version: 1.29.0, author(s): psiberx) has been loaded
[2026-12-15 21:44:42.700] [info    ] [   372] [RED4ext] Loading plugin from 'S:\\steamapps\\common\\Cyberpunk 2077\\red4ext\\plugins\\MBAI\\MBAI_MeleeMovement.dll'...
[2026-12-15 21:44:42.804] [warning ] [   372] [RED4ext] MBAI Melee Movement (version: 1.0.0) is incompatible with the current patch. The requested runtime of the plugin is 3.0.88.46235
"""

RS_FEHLER = """\
[INFO - Wed, 16 Dec 2026 08:53:40 +0100] Compiling 2929 files
[ERROR - Wed, 16 Dec 2026 08:53:45 +0100] [UNRESOLVED_METHOD] At S:\\steamapps\\common\\Cyberpunk 2077\\r6\\scripts\\alwaysFirstEquip.reds:1023:12:
        && this.TryConsumeNeedFirstEquipDualWield(scriptInterface);
method 'TryConsumeNeedFirstEquipDualWield' not found on 'EquipmentBaseTransition'
"""

RS_OK = """\
[WARN - Wed, 16 Dec 2026 12:24:05 +0100] At S:\\steamapps\\common\\Cyberpunk 2077\\r6\\scripts\\x.reds:28:1:
[INFO - Wed, 16 Dec 2026 12:24:05 +0100] Compilation complete
"""


def test_red4ext_log_lesen():
    lauf = gp.parse_red4ext(R4_251)
    assert lauf.game_version == "2.51"
    assert lauf.rejected == ["red4ext/plugins/00_NCAWardrobeGuard/NCAWardrobeGuard.dll",
                             "red4ext/plugins/MBAI/MBAI_MeleeMovement.dll"]
    assert lauf.loaded == ["red4ext/plugins/ArchiveXL/ArchiveXL.dll"]
    assert lauf.loaded_names == ["archivexl"]


def test_redscript_log_lesen():
    fehler = gp.parse_redscript(RS_FEHLER)
    assert fehler.errors == ["r6/scripts/alwaysFirstEquip.reds"] and not fehler.finished
    gut = gp.parse_redscript(RS_OK)
    assert gut.finished and gut.errors == []


def test_mod_zur_datei_finden(tmp_path):
    nca = tmp_path / "NCA Wardrobe Plus Addon 1.4.4"
    _datei(nca / "red4ext" / "plugins" / "00_NCAWardrobeGuard" / "ncawardrobeguard.dll")
    afe = tmp_path / "Always First Equip"
    _datei(afe / "r6" / "scripts" / "alwaysFirstEquip.reds")
    funde = gp.owners([(nca.name, nca), (afe.name, afe)],
                      ["red4ext/plugins/00_NCAWardrobeGuard/NCAWardrobeGuard.dll",
                       "r6/scripts/alwaysFirstEquip.reds", "r6/scripts/fehlt.reds"])
    assert funde == {"red4ext/plugins/00_NCAWardrobeGuard/NCAWardrobeGuard.dll": nca.name,
                     "r6/scripts/alwaysFirstEquip.reds": afe.name}


# ── Nexus: Datum und Spielversion der neuen Datei ────────────────────

def test_update_pruefung_merkt_datum_und_spielversion():
    ref = nu.ModRef(folder="Always First Equip", mod_id=2557, file_id=180107)
    files = {"files": [
        {"file_id": 180107, "version": "2.2.2", "category_name": "OLD_VERSION",
         "name": "Always First Equip", "uploaded_timestamp": VOR_251},
        {"file_id": 191367, "version": "2.2.3", "category_name": "MAIN",
         "name": "Always First Equip", "file_name": "Always First Equip 2557 2.2.3.zip",
         "description": "Dual wield support for patch 2.51", "uploaded_timestamp": AFE_223},
    ], "file_updates": [{"old_file_id": 180107, "new_file_id": 191367}]}
    res = nu.evaluate(ref, files, 0, 1797300000)
    assert res.newest_file_id == 191367
    assert res.newest_uploaded == AFE_223 and res.newest_game_versions == "2.51"
    meta = res.meta()
    assert meta["newestUploaded"] == str(AFE_223) and meta["newestGameVersions"] == "2.51"


def test_framework_pruefung_merkt_datum(tmp_path):
    ref = fu.FwRef("Codeware", 7780, "1.21.6")
    res = fu.evaluate(ref, {"files": [{"file_id": 5, "version": "1.22.0", "category_name": "MAIN",
                                       "uploaded_timestamp": PATCH_251 + 50}]}, 1)
    assert res.uploaded == PATCH_251 + 50
    fu.save(tmp_path, [res])
    assert fu.load(tmp_path)["Codeware"].uploaded == PATCH_251 + 50


# ── Hauptfenster ─────────────────────────────────────────────────────

def _fw(name, nexus_id=1, dateien=None):
    if dateien is None:
        dateien = [f"red4ext/plugins/{name}/{name}.dll"]
    return SimpleNamespace(name=name, nexus_id=nexus_id, pattern=list(dateien),
                           detect_installed=list(dateien))


def _fenster(tmp_path, mods=(), frameworks=(), log_version="2.50", patch=None, steam=None):
    from anvil._mainwindow.game_patch import _GamePatchMixin
    from anvil._mainwindow.game_patch_logs import _GamePatchLogsMixin
    inst = tmp_path / "inst"
    (inst / ".mods").mkdir(parents=True, exist_ok=True)
    (inst / ".overwrite").mkdir(exist_ok=True)
    spiel = tmp_path / "steamapps" / "common" / "Cyberpunk 2077"
    spiel.mkdir(parents=True, exist_ok=True)
    if steam is not None:
        (tmp_path / "steamapps" / "appmanifest_1091500.acf").write_text(
            '"AppState"\n{\n' + "".join(f'\t"{k}"\t\t"{v}"\n' for k, v in steam.items()) + "}\n")
    plugin = SimpleNamespace(
        GamePatchWatch=True, GameSteamId=1091500, GameBinary="bin/x64/Cyberpunk2077.exe",
        detectedStore=lambda: "steam",
        all_framework_mods=lambda: list(frameworks),
        get_installed_frameworks=lambda: [(f, True) for f in frameworks],
    )
    einstellungen = {}
    s = mock.Mock()
    s.value.side_effect = lambda k, d=None, type=None: einstellungen.get(k, d)
    s.setValue.side_effect = lambda k, v: einstellungen.__setitem__(k, v)
    w = SimpleNamespace(
        _current_plugin=plugin, _current_instance_path=inst, _current_game_path=spiel,
        _current_mod_entries=list(mods), _log_panel=mock.Mock(),
        _notification_center=mock.Mock(), _settings=lambda: s,
        _mod_list_view=mock.Mock(), _game_panel=mock.Mock(),
        _fw_log_roots=lambda: [inst / ".overwrite"],
        _fw_game_version=lambda: log_version,
        _fw_update_results=lambda: {},
        _fw_updates_check=mock.Mock(return_value=False), _updates_allowed=lambda: True,
        _einstellungen=einstellungen,
    )
    w._mod_list_view.source_model.return_value = SimpleNamespace(
        _rows=[], index=mock.Mock(), dataChanged=mock.Mock())
    w._game_panel.selected_binary.return_value = "bin/x64/Cyberpunk2077.exe"
    for klasse in (_GamePatchMixin, _GamePatchLogsMixin):
        for name in dir(klasse):
            if name.startswith("_game_patch") or name.startswith("_on_game_patch"):
                setattr(w, name, getattr(klasse, name).__get__(w))
    if patch is not None:
        gp.save(inst, {"patch": {"version": patch.version, "date": patch.date}})
    return w, inst


def _mod(inst, name, art="", **meta):
    from anvil.core.mod_entry import ModEntry
    pfad = inst / ".mods" / name
    pfad.mkdir(parents=True, exist_ok=True)
    if art == "dll":
        _datei(pfad / "red4ext" / "plugins" / name / f"{name}.dll")
    elif art == "script":
        _datei(pfad / "r6" / "scripts" / f"{name}.reds")
    write_meta_ini(pfad, {"modid": "1", **meta})
    return ModEntry(name=name, install_path=pfad, nexus_id=1, enabled=True,
                    newest_uploaded=int(meta.get("newestUploaded", 0) or 0),
                    newest_game_versions=meta.get("newestGameVersions", ""),
                    waits_for_game=meta.get("waitsForGame", ""),
                    waits_reason=meta.get("waitsReason", ""))


def test_frage_vor_mod_update_nur_wenn_es_passt_nicht(tmp_path):
    w, inst = _fenster(tmp_path, patch=gp.Patch("2.51", PATCH_251))
    afe = _mod(inst, "Always First Equip", "script", newestUploaded=str(AFE_223))
    kleid = _mod(inst, "Kleid", newestUploaded=str(AFE_223))
    w._game_patch_confirm = mock.Mock(return_value=False)
    assert w._game_patch_update_ok(afe) is False
    titel, text = w._game_patch_confirm.call_args[0][:2]
    assert "2.51" in text and "2.50" in text and "Always First Equip" in text
    w._game_patch_confirm.reset_mock()
    assert w._game_patch_update_ok(kleid) is True
    w._game_patch_confirm.assert_not_called()


def test_keine_frage_wenn_spiel_aktuell(tmp_path):
    w, inst = _fenster(tmp_path, log_version="2.51", patch=gp.Patch("2.51", PATCH_251))
    afe = _mod(inst, "Always First Equip", "script", newestUploaded=str(AFE_223))
    w._game_patch_confirm = mock.Mock()
    assert w._game_patch_update_ok(afe) is True
    w._game_patch_confirm.assert_not_called()


def test_keine_frage_bei_anderen_spielen(tmp_path):
    w, inst = _fenster(tmp_path, patch=gp.Patch("2.51", PATCH_251))
    w._current_plugin.GamePatchWatch = False
    afe = _mod(inst, "Always First Equip", "script", newestUploaded=str(AFE_223))
    w._game_patch_confirm = mock.Mock()
    assert w._game_patch_update_ok(afe) is True
    w._game_patch_confirm.assert_not_called()


def test_frage_vor_framework_update(tmp_path):
    w, inst = _fenster(tmp_path, patch=gp.Patch("2.51", PATCH_251))
    w._game_patch_confirm = mock.Mock(return_value=True)
    neu = fu.FwResult("Codeware", 7780, "1.22.0", 5, uploaded=PATCH_251 + 60)
    alt = fu.FwResult("Codeware", 7780, "1.21.7", 5, uploaded=VOR_251)
    assert w._game_patch_fw_update_ok("Codeware", alt) is True
    w._game_patch_confirm.assert_not_called()
    assert w._game_patch_fw_update_ok("Codeware", neu) is True
    w._game_patch_confirm.assert_called_once()


def _logs(inst, red4ext: dict[str, str] | None = None, redscript: str | None = None, zeit=0):
    import os
    ordner = inst / ".overwrite" / "red4ext" / "logs"
    ordner.mkdir(parents=True, exist_ok=True)
    for i, (name, text) in enumerate((red4ext or {}).items()):
        p = ordner / name
        p.write_text(text)
        os.utime(p, (1_800_000_000 + zeit + i, 1_800_000_000 + zeit + i))
    if redscript is not None:
        p = inst / ".overwrite" / "r6" / "logs" / "redscript_rCURRENT.log"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(redscript)
        os.utime(p, (1_800_000_000 + zeit + 30, 1_800_000_000 + zeit + 30))


def test_sanduhr_nach_dem_spiel_und_wieder_weg(tmp_path):
    w, inst = _fenster(tmp_path, log_version="2.51")
    nca = _mod(inst, "00_NCAWardrobeGuard", "dll")
    afe = _mod(inst, "alwaysFirstEquip", "script")
    archiv = _mod(inst, "ArchiveXL", "dll")
    w._current_mod_entries = [nca, afe, archiv]
    r4 = R4_251.replace("00_NCAWardrobeGuard\\NCAWardrobeGuard.dll",
                        "00_NCAWardrobeGuard\\00_NCAWardrobeGuard.dll")
    _logs(inst, {"red4ext-1.log": r4}, RS_FEHLER)
    w._game_patch_scan_logs()
    assert read_meta_ini(nca.install_path)["waitsForGame"] == "2.51"
    assert read_meta_ini(nca.install_path)["waitsReason"] == "dll"
    assert (afe.waits_for_game, afe.waits_reason) == ("2.51", "script")
    assert archiv.waits_for_game == ""
    text = w._notification_center.add.call_args[0][2]
    assert "00_NCAWardrobeGuard" in text and "alwaysFirstEquip" in text
    # Dieselben Logs noch einmal: nichts Neues
    w._notification_center.reset_mock()
    w._game_patch_scan_logs()
    w._notification_center.add.assert_not_called()
    # Naechster Start: Plugin geladen, Skripte uebersetzt -> Sanduhr weg
    geladen = r4.replace(
        "NCA Wardrobe Guard (version: 1.1.0) is incompatible with the current patch. "
        "The requested runtime of the plugin is 3.0.88.46235",
        "NCA Wardrobe Guard (version: 1.2.0, author(s): x) has been loaded")
    _logs(inst, {"red4ext-2.log": geladen}, RS_OK, zeit=100)
    w._game_patch_scan_logs()
    assert nca.waits_for_game == "" and read_meta_ini(nca.install_path)["waitsForGame"] == ""
    assert afe.waits_for_game == ""


def test_alte_logs_aendern_nichts(tmp_path):
    w, inst = _fenster(tmp_path, log_version="2.51")
    nca = _mod(inst, "00_NCAWardrobeGuard", "dll")
    w._current_mod_entries = [nca]
    alt = R4_251.replace("Product version: 2.51", "Product version: 2.31").replace(
        "00_NCAWardrobeGuard\\NCAWardrobeGuard.dll", "00_NCAWardrobeGuard\\00_NCAWardrobeGuard.dll")
    _logs(inst, {"red4ext-2025.log": alt})
    w._game_patch_scan_logs()
    assert nca.waits_for_game == ""


def test_zurueck_auf_altes_spiel_laesst_sanduhr_stehen(tmp_path):
    """Marc spielte 2.51, ging zurueck auf 2.50: die Mod wartet weiter auf 2.51."""
    w, inst = _fenster(tmp_path, log_version="2.50")
    nca = _mod(inst, "00_NCAWardrobeGuard", "dll", waitsForGame="2.51", waitsReason="dll")
    w._current_mod_entries = [nca]
    geladen_250 = R4_251.replace("Product version: 2.51", "Product version: 2.50").replace(
        "00_NCAWardrobeGuard\\NCAWardrobeGuard.dll", "00_NCAWardrobeGuard\\00_NCAWardrobeGuard.dll"
    ).replace("NCA Wardrobe Guard (version: 1.1.0) is incompatible with the current patch. "
              "The requested runtime of the plugin is 3.0.88.46235",
              "NCA Wardrobe Guard (version: 1.1.0, author(s): x) has been loaded")
    _logs(inst, {"red4ext-1.log": geladen_250})
    w._game_patch_scan_logs()
    assert nca.waits_for_game == "2.51"


def test_frameworks_bereit_oder_nicht(tmp_path):
    fws = [_fw("RED4ext", 2380), _fw("Codeware", 7780), _fw("ArchiveXL", 4198)]
    w, inst = _fenster(tmp_path, frameworks=fws)
    patch = gp.Patch("2.51", PATCH_251)
    w._fw_update_results = lambda: {
        "RED4ext": fu.FwResult("RED4ext", 2380, "1.32.0", 1, uploaded=PATCH_251 + 100),
        "Codeware": fu.FwResult("Codeware", 7780, "1.21.6", 2, uploaded=VOR_251),
    }
    fehlen, unbekannt = w._game_patch_frameworks(patch)
    assert fehlen == ["Codeware", "ArchiveXL"] and unbekannt
    # ArchiveXL lief schon mit 2.51 (Log): bereit, auch ohne neues Datum
    gp.save(inst, {"fw_ok": {"archivexl": "2.51"}})
    assert w._game_patch_frameworks(patch) == (["Codeware"], False)


def test_framework_lief_laut_log(tmp_path):
    fws = [_fw("ArchiveXL", 4198), _fw("RED4ext", 2380)]
    w, inst = _fenster(tmp_path, frameworks=fws, log_version="2.51")
    bereit = R4_251.replace("Product version: 2.51\n", "Product version: 2.51\n"
                            "[x] [RED4ext] RED4ext has been successfully initialized\n")
    _logs(inst, {"red4ext-1.log": bereit})
    w._game_patch_scan_logs()
    assert gp.load(inst)["fw_ok"] == {"archivexl": "2.51", "red4ext": "2.51"}


def test_neuer_patch_wird_einmal_gemeldet(tmp_path, monkeypatch):
    fws = [_fw("Codeware", 7780)]
    w, inst = _fenster(tmp_path, frameworks=fws, patch=gp.Patch("2.51", PATCH_251))
    w._fw_update_results = lambda: {
        "Codeware": fu.FwResult("Codeware", 7780, "1.21.6", 2, uploaded=VOR_251)}
    fenster = []
    monkeypatch.setattr("anvil._mainwindow.game_patch.QTimer.singleShot",
                        lambda ms, f: fenster.append(f))
    w._game_patch_refresh(announce=True)
    level, titel, text = w._notification_center.add.call_args[0]
    assert level == "warning" and "2.51" in titel and "Codeware" in text and "2.50" in text
    assert len(fenster) == 1
    w._notification_center.reset_mock()
    w._game_patch_refresh(announce=True)
    w._notification_center.add.assert_not_called()
    # Jetzt gibt es Codeware fuer 2.51: einmal „bereit“
    w._fw_update_results = lambda: {
        "Codeware": fu.FwResult("Codeware", 7780, "1.22.0", 3, uploaded=PATCH_251 + 5)}
    w._game_patch_refresh()
    assert "2.51" in w._notification_center.add.call_args[0][2]
    w._notification_center.reset_mock()
    w._game_patch_refresh()
    w._notification_center.add.assert_not_called()


def test_unbekanntes_datum_holt_einmal_die_framework_pruefung(tmp_path, monkeypatch):
    w, inst = _fenster(tmp_path, frameworks=[_fw("Codeware", 7780)],
                       patch=gp.Patch("2.51", PATCH_251))
    w._fw_updates_check = mock.Mock(return_value=True)
    monkeypatch.setattr("anvil._mainwindow.game_patch.QTimer.singleShot", lambda ms, f: None)
    w._game_patch_refresh(announce=True)
    w._fw_updates_check.assert_called_once_with(quiet=True)
    w._notification_center.add.assert_not_called()
    # Nach der Pruefung: die Meldung kommt doch noch
    w._fw_update_results = lambda: {
        "Codeware": fu.FwResult("Codeware", 7780, "1.21.6", 2, uploaded=VOR_251)}
    w._game_patch_refresh()
    assert w._fw_updates_check.call_count == 1
    assert "Codeware" in w._notification_center.add.call_args[0][2]


def test_spielstart_fragt_wenn_steam_aktualisieren_wuerde(tmp_path):
    fws = [_fw("Codeware", 7780)]
    wartet = {"StateFlags": "6", "buildid": "26161058", "TargetBuildID": "27201887"}
    w, inst = _fenster(tmp_path, frameworks=fws, patch=gp.Patch("2.51", PATCH_251), steam=wartet)
    w._game_patch_confirm = mock.Mock(return_value=False)
    assert w._game_patch_launch_ok() is False
    text = w._game_patch_confirm.call_args[0][1]
    assert "2.51" in text and "Codeware" in text
    # Eigenes Werkzeug oder REDprelauncher: Steam aktualisiert nichts
    for anderes in ("", "REDprelauncher.exe"):
        w._game_patch_confirm.reset_mock()
        w._game_panel.selected_binary.return_value = anderes
        assert w._game_patch_launch_ok() is True
        w._game_patch_confirm.assert_not_called()


def test_spielstart_ohne_frage(tmp_path):
    fws = [_fw("Codeware", 7780)]
    # Steam offline / kein Update vorgemerkt
    ruhig = {"StateFlags": "4", "buildid": "26161058", "TargetBuildID": "26161058"}
    w, inst = _fenster(tmp_path, frameworks=fws, patch=gp.Patch("2.51", PATCH_251), steam=ruhig)
    w._game_patch_confirm = mock.Mock()
    assert w._game_patch_launch_ok() is True
    # Update vorgemerkt, aber alle Frameworks bereit
    wartet = {"StateFlags": "6", "buildid": "26161058"}
    w2, _ = _fenster(tmp_path / "b", frameworks=fws, patch=gp.Patch("2.51", PATCH_251), steam=wartet)
    w2._fw_update_results = lambda: {
        "Codeware": fu.FwResult("Codeware", 7780, "1.22.0", 3, uploaded=PATCH_251 + 5)}
    w2._game_patch_confirm = mock.Mock()
    assert w2._game_patch_launch_ok() is True
    w._game_patch_confirm.assert_not_called()
    w2._game_patch_confirm.assert_not_called()


def test_spielstart_ohne_patch_wissen_fragt_vorsichtig(tmp_path):
    wartet = {"StateFlags": "6", "buildid": "26161058"}
    w, inst = _fenster(tmp_path, frameworks=[_fw("Codeware", 7780)], steam=wartet)
    w._game_patch_confirm = mock.Mock(return_value=True)
    assert w._game_patch_launch_ok() is True
    w._game_patch_confirm.assert_called_once()


def test_alle_wartenden_mods_bereit(tmp_path):
    w, inst = _fenster(tmp_path, patch=gp.Patch("2.51", PATCH_251))
    vns = _mod(inst, "VNS", "dll", waitsForGame="2.51", waitsReason="dll",
               newestUploaded=str(PATCH_251 + 99))
    w._current_mod_entries = [vns]
    with mock.patch("anvil.models.mod_list_model.mod_entry_to_row",
                    return_value=SimpleNamespace(update_info=("version", "2.1.0", "2.2.0"),
                                                 game_wait="2.51", game_wait_reason="dll",
                                                 game_wait_ready="")):
        w._game_patch_mods_ready(gp.Patch("2.51", PATCH_251))
        w._game_patch_mods_ready(gp.Patch("2.51", PATCH_251))
    assert w._notification_center.add.call_count == 1
    assert "2.51" in w._notification_center.add.call_args[0][2]


# ── Fenster und Liste ────────────────────────────────────────────────

def test_alle_updates_holen_laesst_riskante_aus(app):
    from anvil.dialogs.update_all_dialog import UpdateAllDialog, UpdateItem
    dlg = UpdateAllDialog(None, [("Waffen", [
        UpdateItem("Always First Equip", "Always First Equip", "2.2.2", "2.2.3", game_risk="2.51"),
        UpdateItem("Kleid", "Kleid", "1", "2"),
    ]), ("Nur riskant", [
        UpdateItem("VNS", "VNS", "2.1", "2.2", game_risk="2.51"),
    ])])
    assert dlg.auswahl() == ["Kleid"]
    koepfe = dlg._koepfe()
    assert koepfe[0].checkState(0) == Qt.CheckState.Checked
    assert koepfe[1].checkState(0) == Qt.CheckState.Unchecked
    zeile = koepfe[0].child(0)
    assert "2.51" in zeile.text(1)
    # Wer will, schaltet es selbst ein
    zeile.setCheckState(0, Qt.CheckState.Checked)
    assert dlg.auswahl() == ["Always First Equip", "Kleid"]
    dlg.deleteLater()


def test_sanduhr_in_der_spalte_version(app):
    from anvil.models.mod_list_model import COL_VERSION, ModListModel
    from anvil.models._mod_list_model.rows import ModRow
    model = ModListModel()
    zeile = ModRow(True, "VNS", folder_name="VNS", game_wait="2.51", game_wait_reason="dll")
    leer = ModRow(True, "Kleid", folder_name="Kleid")
    model.set_mods([zeile, leer])
    a, b = model.index(0, COL_VERSION), model.index(1, COL_VERSION)
    assert model.data(a, Qt.ItemDataRole.DecorationRole) is not None
    assert "2.51" in model.data(a, Qt.ItemDataRole.ToolTipRole)
    assert model.data(b, Qt.ItemDataRole.DecorationRole) is None


def test_mod_eintrag_liest_die_sanduhr(tmp_path):
    from anvil.core.mod_entry import _build_entry
    from anvil.models.mod_list_model import mod_entry_to_row
    pfad = tmp_path / "VNS"
    pfad.mkdir()
    write_meta_ini(pfad, {"waitsForGame": "2.51", "waitsReason": "dll",
                          "newestUploaded": str(AFE_223), "newestGameVersions": "2.51"})
    e = _build_entry("VNS", True, 0, tmp_path)
    assert (e.waits_for_game, e.waits_reason) == ("2.51", "dll")
    assert (e.newest_uploaded, e.newest_game_versions) == (AFE_223, "2.51")
    zeile = mod_entry_to_row(e)
    assert (zeile.game_wait, zeile.game_wait_reason) == ("2.51", "dll")
