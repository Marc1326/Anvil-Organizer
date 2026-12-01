"""ReShade mit der Setup-.exe von reshade.me und Shadern wie im Installer
(Marc 01.12.2026)."""

from __future__ import annotations

import configparser
import io
import struct
import zipfile

import pytest

from anvil.core import reshade_shaders as rs
from anvil.core.reshade_manager import ReshadeManager, exe_bits, extract_setup_dll


def _setup_exe(pfad, dll=b"RESHADE64"):
    puffer = io.BytesIO()
    with zipfile.ZipFile(puffer, "w") as z:
        z.writestr("ReShade32.dll", b"RESHADE32")
        z.writestr("ReShade64.dll", dll)
    pfad.write_bytes(b"MZ" + b"\0" * 5000 + b"PK\x03\x04 kein zip" + puffer.getvalue())
    return pfad


def _pe(pfad, maschine):
    kopf = bytearray(512)
    kopf[0:2] = b"MZ"
    struct.pack_into("<I", kopf, 0x3C, 0x80)
    kopf[0x80:0x84] = b"PE\0\0"
    struct.pack_into("<H", kopf, 0x84, maschine)
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_bytes(bytes(kopf))


def test_dll_aus_der_setup_exe(tmp_path):
    exe = _setup_exe(tmp_path / "ReShade_Setup_6.8.0.exe")
    assert extract_setup_dll(exe, 64) == b"RESHADE64"
    assert extract_setup_dll(exe, 32) == b"RESHADE32"
    (tmp_path / "leer.exe").write_bytes(b"MZ nichts")
    with pytest.raises(ValueError):
        extract_setup_dll(tmp_path / "leer.exe")


def test_bits_aus_dem_spiel(tmp_path):
    _pe(tmp_path / "a64.exe", 0x8664)
    _pe(tmp_path / "a32.exe", 0x14C)
    assert exe_bits(tmp_path / "a64.exe") == 64
    assert exe_bits(tmp_path / "a32.exe") == 32
    assert exe_bits(tmp_path / "fehlt.exe") == 64


def test_installieren_aus_der_setup_exe(tmp_path):
    spiel = tmp_path / "spiel"
    _pe(spiel / "bin/x64/Cyberpunk2077.exe", 0x8664)
    exe = _setup_exe(tmp_path / "ReShade_Setup_6.8.0.exe")
    m = ReshadeManager(spiel, "bin/x64/Cyberpunk2077.exe")
    ok, _msg = m.install(exe, "dx12")
    assert ok
    assert (spiel / "bin/x64/dxgi.dll").read_bytes() == b"RESHADE64"
    ini = (spiel / "bin/x64/ReShade.ini").read_text()
    # Schlüssel in ReShades Schreibweise, Pfade mit Backslash
    assert "EffectSearchPaths = .\\reshade-shaders\\Shaders\\**" in ini
    assert "TextureSearchPaths = .\\reshade-shaders\\Textures\\**" in ini
    assert "KeyOverlay" in ini
    assert m.detect_installed()["dll_name"] == "dxgi.dll"


LISTE = """
[00]
Enabled=1
Required=1
PackageName=Standard effects
PackageDescription=Kleine Auswahl
InstallPath=.\\reshade-shaders\\Shaders
TextureInstallPath=.\\reshade-shaders\\Textures
DownloadUrl=https://github.com/crosire/reshade-shaders/archive/slim.zip

[01]
PackageName=OtisFX
InstallPath=.\\reshade-shaders\\Shaders\\OtisFX
TextureInstallPath=.\\reshade-shaders\\Textures\\OtisFX
DownloadUrl=https://github.com/FransBouma/OtisFX/archive/refs/heads/master.zip
DenyEffectFiles=Template.fx

[02]
PackageName=Böse
InstallPath=..\\..\\Windows
DownloadUrl=https://example.com/x.zip
"""


def test_paketliste_lesen():
    pakete = rs.parse_packages(LISTE)
    assert [p.name for p in pakete] == ["Standard effects", "OtisFX", "Böse"]
    std, otis, boese = pakete
    assert std.required and std.default
    assert otis.install_path == "reshade-shaders/Shaders/OtisFX"
    assert otis.repo_branch == ("FransBouma", "OtisFX", "master")
    assert std.repo_branch == ("crosire", "reshade-shaders", "slim")
    assert otis.deny == {"template.fx"}
    # Pfad aus dem Ordner heraus: auf den sicheren Standard zurück
    assert boese.install_path == "reshade-shaders/Shaders"


def _paket_zip(sha, dateien):
    puffer = io.BytesIO()
    with zipfile.ZipFile(puffer, "w") as z:
        for name, inhalt in dateien.items():
            z.writestr(name, inhalt)
        z.comment = sha.encode()
    return puffer.getvalue()


def test_paket_installieren_aktualisieren_entfernen(tmp_path):
    bin_dir = tmp_path / "bin/x64"
    std, otis, _ = rs.parse_packages(LISTE)
    rs.install_package(std, bin_dir, zip_bytes=_paket_zip("aaa", {
        "reshade-shaders-slim/Shaders/ReShade.fxh": "fxh",
        "reshade-shaders-slim/Textures/x.png": "png",
        "reshade-shaders-slim/README.md": "nein"}))
    rs.install_package(otis, bin_dir, zip_bytes=_paket_zip("bbb", {
        "OtisFX-master/Shaders/CinematicDOF.fx": "dof",
        "OtisFX-master/Shaders/Template.fx": "verboten",
        "OtisFX-master/Shaders/Alt.fx": "alt"}))
    w = bin_dir / "reshade-shaders"
    assert (w / "Shaders/ReShade.fxh").read_text() == "fxh"
    assert (w / "Textures/x.png").is_file()
    assert not (w / "README.md").exists()
    assert (w / "Shaders/OtisFX/CinematicDOF.fx").is_file()
    assert not (w / "Shaders/OtisFX/Template.fx").exists()
    state = rs.load_state(bin_dir)
    assert state["Standard effects"]["sha"] == "aaa" and state["OtisFX"]["sha"] == "bbb"
    # Update: Alt.fx fällt in der neuen Version weg
    rs.install_package(otis, bin_dir, zip_bytes=_paket_zip("ccc", {
        "OtisFX-master/Shaders/CinematicDOF.fx": "dof2"}))
    assert not (w / "Shaders/OtisFX/Alt.fx").exists()
    assert rs.load_state(bin_dir)["OtisFX"]["sha"] == "ccc"
    rs.remove_package("OtisFX", bin_dir)
    assert not (w / "Shaders/OtisFX/CinematicDOF.fx").exists()
    assert (w / "Shaders/ReShade.fxh").is_file()
    # Deinstallieren räumt alles weg, was Anvil angelegt hat
    rs.wipe(bin_dir)
    assert not w.exists()


def test_updates_pruefen(tmp_path, monkeypatch):
    bin_dir = tmp_path / "bin/x64"
    std, otis, _ = rs.parse_packages(LISTE)
    rs.install_package(std, bin_dir, zip_bytes=_paket_zip("aaa", {"x/Shaders/a.fx": "a"}))
    rs.install_package(otis, bin_dir, zip_bytes=_paket_zip("bbb", {"x/Shaders/b.fx": "b"}))
    neu = {std.url: "aaa", otis.url: "zzz"}
    monkeypatch.setattr(rs, "latest_sha", lambda url, timeout=15.0: neu[url])
    assert rs.check_updates(bin_dir) == (["OtisFX"], 0)

    def ohne_netz(url, timeout=15.0):
        raise OSError("offline")
    monkeypatch.setattr(rs, "latest_sha", ohne_netz)
    # Ohne Antwort ist nichts „aktuell“: beide als nicht geprüft gezählt
    assert rs.check_updates(bin_dir) == ([], 2)


def test_shader_seite_im_assistenten(tmp_path, monkeypatch):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from anvil.dialogs.reshade_wizard import ReshadeWizard, _PAGE_SHADERS
    spiel = tmp_path / "spiel"
    _pe(spiel / "bin/x64/Cyberpunk2077.exe", 0x8664)
    exe = _setup_exe(tmp_path / "ReShade_Setup.exe")
    ReshadeManager(spiel, "bin/x64/Cyberpunk2077.exe").install(exe, "dx12")
    dlg = ReshadeWizard(spiel, "bin/x64/Cyberpunk2077.exe", "Test")
    # Steam-Startoption steht zum Kopieren bereit
    assert dlg._proton_edit.text() == 'WINEDLLOVERRIDES="dxgi=n,b" %command%'
    seite = dlg._shader_page
    monkeypatch.setattr(seite, "load", lambda: seite._zeigen(rs.parse_packages(LISTE)))
    dlg._switch_page(_PAGE_SHADERS)
    liste = seite._liste
    std = liste.topLevelItem(0)
    otis = liste.topLevelItem(1)
    assert std.checkState(0) == Qt.CheckState.Checked
    assert not std.flags() & Qt.ItemFlag.ItemIsUserCheckable  # Pflicht
    assert otis.checkState(0) == Qt.CheckState.Unchecked
    assert seite.selected() == ["Standard effects"]
    dlg.deleteLater()


# ── Befunde der Prüfung (Runde 1) ────────────────────────────────────

def test_eigene_dateien_des_nutzers_bleiben(tmp_path):
    bin_dir = tmp_path / "bin/x64"
    eigen = bin_dir / "reshade-shaders/Shaders/ReShade.fxh"
    eigen.parent.mkdir(parents=True)
    eigen.write_text("meine Fassung")
    meins = bin_dir / "reshade-shaders/Shaders/MeinEffekt.fx"
    meins.write_text("ganz meins")
    std, _otis, _ = rs.parse_packages(LISTE)
    rs.install_package(std, bin_dir, zip_bytes=_paket_zip("a", {"x/Shaders/ReShade.fxh": "paket"}))
    assert eigen.read_text() == "paket"
    rs.remove_package("Standard effects", bin_dir)
    # Die Fassung des Nutzers ist zurück, sein eigener Effekt nie angefasst
    assert eigen.read_text() == "meine Fassung"
    assert meins.read_text() == "ganz meins"
    # Vom Nutzer nachträglich geänderte Paketdatei wird nicht gelöscht
    rs.install_package(std, bin_dir, zip_bytes=_paket_zip("a", {"x/Shaders/Neu.fx": "paket"}))
    (bin_dir / "reshade-shaders/Shaders/Neu.fx").write_text("angepasst")
    rs.wipe(bin_dir)
    assert (bin_dir / "reshade-shaders/Shaders/Neu.fx").read_text() == "angepasst"
    assert meins.is_file()


def test_pfade_bleiben_im_paketordner(tmp_path):
    bin_dir = tmp_path / "bin/x64"
    _std, otis, _ = rs.parse_packages(LISTE)
    rs.install_package(otis, bin_dir, zip_bytes=_paket_zip("a", {
        "r/Shaders/../../.anvil-shader-packages.json": "{}",
        "r/Shaders/../Fremd.fx": "raus",
        "r/Shaders/" + rs.STATE_FILE: "{}",
        "r/Shaders/Gut.fx": "gut"}))
    w = bin_dir / "reshade-shaders"
    assert (w / "Shaders/OtisFX/Gut.fx").read_text() == "gut"
    assert not (w / "Shaders/Fremd.fx").exists()
    assert set(rs.load_state(bin_dir)) == {"OtisFX"}


def test_fehler_beim_entpacken_laesst_nichts_halbes_liegen(tmp_path):
    bin_dir = tmp_path / "bin/x64"
    std, _otis, _ = rs.parse_packages(LISTE)
    daten = bytearray(_paket_zip("a", {"x/Shaders/A.fx": "a" * 4000, "x/Shaders/B.fx": "b" * 4000}))
    i = daten.find(b"bbbb")
    daten[i:i + 4] = b"XXXX"  # CRC stimmt nicht mehr
    with pytest.raises(rs.ShaderError):
        rs.install_package(std, bin_dir, zip_bytes=bytes(daten))
    w = bin_dir / "reshade-shaders"
    assert not [p for p in w.rglob("*") if p.is_file()] if w.exists() else True
    assert rs.load_state(bin_dir) == {}


def test_alte_ini_mit_kleinen_schluesseln(tmp_path):
    spiel = tmp_path / "spiel"
    _pe(spiel / "bin/x64/Cyberpunk2077.exe", 0x8664)
    (spiel / "bin/x64/MeinPreset.ini").write_text("[x]\nTechniques=A\n")
    (spiel / "bin/x64/ReShade.ini").write_text(
        "[GENERAL]\npresetpath = .\\MeinPreset.ini\neffectsearchpaths = .\\eigene\\**\n"
        "[INPUT]\nkeyoverlay = 113,0,0,0\n")
    (spiel / "bin/x64/dxgi.dll").write_bytes(b"alt")
    m = ReshadeManager(spiel, "bin/x64/Cyberpunk2077.exe")
    assert m.get_active_preset() == "MeinPreset.ini"
    m.install(_setup_exe(tmp_path / "s.exe"), "dx12")
    cp = configparser.ConfigParser(interpolation=None, strict=False)
    cp.optionxform = str
    cp.read(spiel / "bin/x64/ReShade.ini")
    assert dict(cp["INPUT"]) == {"KeyOverlay": "113,0,0,0"}
    # Eigener Suchpfad bleibt, unserer kommt dazu
    assert cp["GENERAL"]["EffectSearchPaths"] == ".\\eigene\\**,.\\reshade-shaders\\Shaders\\**"
    assert "presetpath" not in cp["GENERAL"] and cp["GENERAL"]["PresetPath"] == ".\\MeinPreset.ini"


def test_dxgi_als_link_einer_mod_wird_nicht_beschrieben(tmp_path):
    spiel = tmp_path / "spiel"
    _pe(spiel / "bin/x64/Cyberpunk2077.exe", 0x8664)
    mod = tmp_path / "mods/X/dxgi.dll"
    mod.parent.mkdir(parents=True)
    mod.write_bytes(b"mod")
    (spiel / "bin/x64/dxgi.dll").symlink_to(mod)
    ReshadeManager(spiel, "bin/x64/Cyberpunk2077.exe").install(_setup_exe(tmp_path / "s.exe"), "dx12")
    assert mod.read_bytes() == b"mod"
    assert (spiel / "bin/x64/dxgi.dll").read_bytes() == b"RESHADE64"


def test_nur_eine_arbeit_je_spiel(tmp_path):
    from anvil.dialogs import _reshade_shader_page as sp
    bin_dir = tmp_path / "bin/x64"

    class _Fake:
        binary_dir = bin_dir
    sp._LAUFEND.add(_Fake)
    try:
        assert sp.busy(bin_dir)
        assert not sp.busy(tmp_path / "anderes")
    finally:
        sp._LAUFEND.discard(_Fake)


# ── Alle/Keine, Beschreibungen, nur eingeschaltete Effekte laden ─────

def test_alle_und_keine(tmp_path):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from anvil.dialogs._reshade_shader_page import ShaderPage
    seite = ShaderPage(tmp_path / "bin/x64", tmp_path / "cache.ini")
    seite._zeigen(rs.parse_packages(LISTE))
    seite._btn_all.click()
    assert seite.selected() == [p.name for p in rs.parse_packages(LISTE)]
    seite._btn_none.click()
    # Pflicht bleibt immer angehakt
    assert seite.selected() == ["Standard effects"]
    assert seite._liste.topLevelItem(0).checkState(0) == Qt.CheckState.Checked
    seite.deleteLater()


def test_beschreibung_uebersetzt_sonst_original(tmp_path):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from anvil.dialogs import _reshade_shader_page as sp
    std, otis, _ = rs.parse_packages(LISTE)
    assert sp.package_key("SweetFX by CeeJay.dk") == "sweetfx_by_ceejay_dk"
    assert sp.description(std) != std.description  # übersetzt
    unbekannt = rs.Package(name="Gibt es nicht", description="Original text")
    assert sp.description(unbekannt) == "Original text"


def test_alle_paket_beschreibungen_in_allen_sprachen():
    import json
    from pathlib import Path
    ordner = Path(__file__).parent.parent / "anvil/locales"
    sprachen = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in ordner.glob("*.json")}
    schluessel = set(sprachen["en"]["reshade_packages"])
    assert len(schluessel) >= 46
    for name, daten in sprachen.items():
        assert set(daten["reshade_packages"]) == schluessel, name
        assert all(v.strip() for v in daten["reshade_packages"].values()), name


def test_nur_eingeschaltete_effekte_laden(tmp_path):
    spiel = tmp_path / "spiel"
    _pe(spiel / "bin/x64/Cyberpunk2077.exe", 0x8664)
    ReshadeManager(spiel, "bin/x64/Cyberpunk2077.exe").install(_setup_exe(tmp_path / "s.exe"), "dx12")
    cp = configparser.ConfigParser(interpolation=None, strict=False)
    cp.optionxform = str
    cp.read(spiel / "bin/x64/ReShade.ini")
    assert cp["GENERAL"]["SkipLoadingDisabledEffects"] == "1"
    # Hat der Nutzer es in ReShade ausgeschaltet, bleibt es aus
    ini = spiel / "bin/x64/ReShade.ini"
    ini.write_text(ini.read_text().replace("SkipLoadingDisabledEffects = 1", "SkipLoadingDisabledEffects = 0"))
    ReshadeManager(spiel, "bin/x64/Cyberpunk2077.exe").install(_setup_exe(tmp_path / "s.exe"), "dx12")
    cp.read(ini)
    assert cp["GENERAL"]["SkipLoadingDisabledEffects"] == "0"


# Paketnamen der echten EffectPackages.ini (Stand 01.12.2026)
ECHTE_PAKETE = [
    "Standard effects",
    "SweetFX by CeeJay.dk",
    "Legacy effects",
    "OtisFX by Otis_Inf",
    "Depth3D by BlueSkyDefender",
    "FXShaders by luluco250",
    "reshade-shaders by Daodan",
    "Shaders by brussell",
    "fubax-shaders by Fubaxiusz",
    "qUINT by Marty McFly",
    "dh-reshade-shaders by AlucardDH",
    "Warp-FX by Radegast",
    "Color effects by prod80",
    "CorgiFX by originalnicodr",
    "Insane-Shaders by Lord of Lunacy",
    "CobraFX by SirCobra",
    "AstrayFX by BlueSkyDefender",
    "CRT-Royale-ReShade by akgunter",
    "RSRetroArch by Matsilagi",
    "VRToolkit by retroluxfilm",
    "FGFX by AlexTuduran",
    "CShade by papadanku",
    "ReShade_HDR_shaders by Lilium",
    "iMMERSE by Marty McFly",
    "vort_Shaders by vortigern11",
    "BX-Shade by BarricadeMKXX",
    "SHADERDECK by TreyM",
    "METEOR by Marty McFly",
    "Ann-ReShade by Anastasia Bouwsma",
    "AdvancedAutoHDR by Pumbo",
    "ZenteonFX Shaders by Zenteon",
    "GShade-Shaders by Marot",
    "Ptho-FX by PthoEastCoast",
    "potatoFX by PotatoFury",
    "The Anagrama Collection by nullfractal",
    "Reshade Simple HDR Shaders by MaxG3D",
    "reshade-shaders by Barbatos",
    "smolbbsoopshaders by smolbbsoop",
    "BFBFX by yaboi BFB",
    "Rendepth by cybereality",
    "Retro Shaders by P0NYSLAYSTATION",
    "LumeniteFX",
    "Shades by JakobPCoder",
    "verfx Shaders by vertver",
    "UniqFX by dwojtasik",
    "Azen by Zenteon"
]


def test_jedes_echte_paket_hat_eine_beschreibung():
    import json
    from pathlib import Path
    from anvil.dialogs._reshade_shader_page import package_key
    en = json.loads((Path(__file__).parent.parent / "anvil/locales/en.json").read_text(encoding="utf-8"))
    schluessel = [package_key(n) for n in ECHTE_PAKETE]
    assert len(set(schluessel)) == len(ECHTE_PAKETE)  # keine Kollisionen
    assert set(schluessel) == set(en["reshade_packages"])


def test_zwei_zeilen_hintergrund_einmal_gezeichnet(tmp_path):
    from PySide6.QtGui import QColor
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from anvil.styles import dark_theme as dt
    from anvil.dialogs._reshade_shader_page import ShaderPage
    alt = app.styleSheet()
    try:
        dt.apply_theme(app, "Anvil Dunkel")
        seite = ShaderPage(tmp_path / "bin/x64", tmp_path / "cache.ini")
        seite.resize(700, 400)
        # Alle mit Beschreibung, damit jede Zeile zweizeilig ist
        pakete = [rs.Package(name=f"P{i}", description=f"Text {i}", url="x") for i in range(3)]
        seite._zeigen(pakete)
        seite.show()
        liste = seite._liste
        vp = liste.viewport()
        r = liste.visualItemRect(liste.topLevelItem(1))
        assert r.height() > liste.fontMetrics().height() * 2
        # Hover (halbdurchsichtige Theme-Farbe) -- doppelt gezeichnet wäre oben dunkler
        QTest.mouseMove(vp, r.center())
        app.processEvents()
        vp.repaint()
        app.processEvents()
        bild = vp.grab().toImage()
        x = liste.columnWidth(0) - 40  # in der Namensspalte, rechts vom Text
        assert QColor(bild.pixel(x, r.y() + 5)).name() == QColor(bild.pixel(x, r.bottom() - 5)).name()
        seite.deleteLater()
    finally:
        app.setStyleSheet(alt)


def test_rueckfrage_vor_dem_entfernen(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication, QMessageBox
    QApplication.instance() or QApplication([])
    from anvil.dialogs._reshade_shader_page import ShaderPage
    bin_dir = tmp_path / "bin/x64"
    _std, otis, _ = rs.parse_packages(LISTE)
    rs.install_package(otis, bin_dir, zip_bytes=_paket_zip("a", {"r/Shaders/A.fx": "a"}))
    seite = ShaderPage(bin_dir, tmp_path / "cache.ini")
    seite._zeigen(rs.parse_packages(LISTE))
    gefragt = []
    monkeypatch.setattr(QMessageBox, "question",
                        lambda *a, **k: gefragt.append(a) or QMessageBox.StandardButton.No)
    seite._btn_none.click()
    seite.apply()
    assert gefragt and "OtisFX" in gefragt[0][2]
    assert "OtisFX" in rs.load_state(bin_dir)  # Nein = nichts entfernt
    seite.deleteLater()
