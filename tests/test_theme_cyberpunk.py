"""Drittes Design „Cyberpunk“: wählbar, gespeichert, Farbpaare, eckig.

Gespeichert wird es als „Anvil Cyberpunk“ -- „Cyberpunk“ allein war ein
altes klassisches Theme und wird weiter auf „Anvil Dunkel“ umgestellt.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from PySide6.QtCore import QRect, QSettings, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication, QStyleOptionViewItem

from anvil.styles import dark_theme
from anvil.styles.dark_theme import (
    MODERN_CYBER_PAIRS,
    MODERN_THEME_CYBER,
    MODERN_THEME_DARK,
    MODERN_THEME_LIGHT,
)

CYBER = MODERN_THEME_CYBER
SPRACHEN = ("de", "en", "es", "fr", "it", "pt", "ru")
LOCALES = Path(__file__).parents[1] / "anvil" / "locales"
NEUE_KEYS = ("design_cyberpunk", "accent_magenta", "color_pair", "pair_neon",
             "pair_classic", "pair_matrix", "pair_blood", "pair_violet")


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def _einstellungen(tmp_path) -> QSettings:
    return QSettings(str(tmp_path / "AnvilOrganizer.conf"), QSettings.Format.IniFormat)


def _regel(qss: str, selektor: str) -> list[str]:
    """Alle Regelblöcke, deren Selektorliste *selektor* enthält."""
    ohne_kommentare = re.sub(r"/\*.*?\*/", "", qss, flags=re.S)
    return [rumpf for kopf, rumpf in re.findall(r"([^{}]+)\{([^}]*)\}", ohne_kommentare)
            if selektor in (teil.strip() for teil in kopf.split(","))]


# ── Name und Migration ──────────────────────────────────────────────

def test_cyberpunk_ist_ein_modernes_design():
    assert CYBER == "Anvil Cyberpunk"
    assert dark_theme.is_modern_theme(CYBER)
    assert dark_theme.MODERN_THEMES[:3] == [MODERN_THEME_DARK, MODERN_THEME_LIGHT, CYBER]


def test_migration_laesst_cyberpunk_stehen(tmp_path):
    s = _einstellungen(tmp_path)
    s.setValue("style/theme", CYBER)
    dark_theme.migrate_theme_settings(s)
    assert s.value("style/theme") == CYBER


def test_altes_klassisches_cyberpunk_wird_weiter_dunkel(tmp_path):
    s = _einstellungen(tmp_path)
    s.setValue("style/theme", "Cyberpunk")
    dark_theme.migrate_theme_settings(s)
    assert s.value("style/theme") == MODERN_THEME_DARK


# ── Palette und QSS ────────────────────────────────────────────────

@pytest.mark.parametrize("paar", list(MODERN_CYBER_PAIRS))
def test_jedes_farbpaar_ersetzt_alle_platzhalter(paar):
    qss = dark_theme.load_theme(CYBER, pair=paar)
    assert qss
    assert "{{" not in qss and "}}" not in qss
    haupt, zweit = MODERN_CYBER_PAIRS[paar]
    pal = dark_theme.current_palette()
    assert pal["accent"] == haupt
    assert pal["accent2"] == zweit
    assert haupt in qss
    # Pinke Zweitfarbe (Nacht, Neon) steht nirgends mehr im QSS: Knöpfe und
    # kleine Überschriften tragen dort die Hauptfarbe
    assert (zweit in qss) != dark_theme._is_pink(zweit)
    # Jeder Token des Templates hat einen Wert
    vorlage = (dark_theme.get_styles_dir() / "modern" / "anvil-modern.qss").read_text()
    zusatz = (dark_theme.get_styles_dir() / "modern" / "anvil-cyberpunk.qss").read_text()
    tokens = set(re.findall(r"\{\{(\w+)\}\}", vorlage + zusatz))
    assert tokens <= set(pal) | {"icons"}


def test_farbpaare_wie_besprochen():
    assert list(MODERN_CYBER_PAIRS) == [
        "neon", "classic", "matrix", "blood", "violet", "ember_bright", "deepsea_bright",
        "night", "classic_m", "matrix_m", "blood_m", "violet_m", "ember", "deepsea"]
    tuerkis = MODERN_CYBER_PAIRS["neon"][0]
    assert MODERN_CYBER_PAIRS["neon"][1] == "#ff2bd6"  # Magenta
    for paar in ("classic", "matrix", "blood", "violet"):
        assert MODERN_CYBER_PAIRS[paar][1] == tuerkis
    assert dark_theme.MODERN_DEFAULT_PAIR == "neon"


def test_unbekanntes_paar_wird_neon():
    dark_theme.load_theme(CYBER, pair="gibtsnicht")
    assert dark_theme.theme_color("accent") == MODERN_CYBER_PAIRS["neon"][0]


def test_cyberpunk_ist_eckig():
    qss = dark_theme.load_theme(CYBER)
    assert re.findall(r"radius:\s*[\d.]+px", qss) == []
    assert len(re.findall(r"radius:\s*0\b", qss)) > 50


def test_cyberpunk_icons_eckig_und_vorhanden():
    qss = dark_theme.load_theme(CYBER)
    ordner = dark_theme.get_styles_dir() / "modern" / "cyberpunk"
    assert f'url("{ordner.as_posix()}/switch-on.svg")' in qss
    for name in ("check.svg", "down.svg", "switch-off.svg", "switch-on.svg",
                 "switch-off-lg.svg", "switch-on-lg.svg"):
        inhalt = (ordner / name).read_text()
        assert "<svg" in inhalt
        if name.startswith("switch"):
            assert "<rect" in inhalt and "<circle" not in inhalt


def test_cyberpunk_regeln_im_zusatz():
    qss = dark_theme.load_theme(CYBER, pair="neon")
    haupt, zweit = MODERN_CYBER_PAIRS["neon"]
    kopf = _regel(qss, "QHeaderView::section")[-1]
    assert "monospace" in kopf
    knopf = _regel(qss, "QPushButton")[-1]
    assert "transparent" in knopf and haupt in knopf
    zweitknopf = _regel(qss, "#setCancelBtn")[-1]
    # Neon ist pink -- Knoepfe tragen dann die Hauptfarbe (Marc 06.12.)
    assert haupt in zweitknopf and zweit not in zweitknopf
    leiste = _regel(qss, "#sectionBar")[-1]
    assert "border-left" in leiste and haupt in leiste
    leistentitel = _regel(qss, "#sectionBarLabel")[-1]
    assert "monospace" in leistentitel
    zahl = _regel(qss, "#toolbarActiveValue")[-1]
    assert "monospace" in zahl


def test_dunkel_und_hell_bleiben_rund_und_ohne_zusatz():
    for name in (MODERN_THEME_DARK, MODERN_THEME_LIGHT):
        qss = dark_theme.load_theme(name)
        assert "border-radius: 7px" in qss
        assert "monospace;\n  color" not in qss
        pal = dark_theme.current_palette()
        assert not {"square", "mono", "accent2"} & set(pal)
        assert dark_theme.theme_radius(7) == 7
        assert dark_theme.theme_corners("border-radius: 6px;") == "border-radius: 6px;"


def test_eckig_hilfen_im_cyberpunk():
    dark_theme.load_theme(CYBER)
    assert dark_theme.theme_radius(9) == 0
    assert dark_theme.theme_corners(
        "a { border-radius: 6px; border-top-left-radius: 7.5px; }"
    ) == "a { border-radius: 0; border-top-left-radius: 0; }"


def test_pair_pref_liest_und_prueft(tmp_path):
    s = _einstellungen(tmp_path)
    assert dark_theme.pair_pref(s) == "neon"
    s.setValue("style/cyber_pair", "matrix")
    assert dark_theme.pair_pref(s) == "matrix"
    s.setValue("style/cyber_pair", "quatsch")
    assert dark_theme.pair_pref(s) == "neon"


# ── Akzent Magenta bei Dunkel/Hell ─────────────────────────────────

def test_akzent_magenta_bei_dunkel_und_hell(tmp_path):
    assert "magenta" in dark_theme.MODERN_ACCENTS
    for name in (MODERN_THEME_DARK, MODERN_THEME_LIGHT):
        farbe = dark_theme.MODERN_ACCENTS["magenta"][name][0]
        dark_theme.load_theme(name, accent="magenta")
        assert dark_theme.theme_color("accent") == farbe
    s = _einstellungen(tmp_path)
    s.setValue("style/accent", "magenta")
    assert dark_theme.style_prefs(s)[0] == "magenta"


# ── Texte ──────────────────────────────────────────────────────────

def test_neue_texte_in_allen_sprachen():
    for sprache in SPRACHEN:
        daten = json.loads((LOCALES / f"{sprache}.json").read_text(encoding="utf-8"))
        for key in NEUE_KEYS:
            assert daten["settings"].get(key), f"{sprache}: settings.{key}"


# ── Paint-Code ─────────────────────────────────────────────────────

def _schalter_bild(app, design: str) -> QImage:
    from anvil.widgets._mod_list.delegates import CheckboxDelegate
    dark_theme.load_theme(design)
    deleg = CheckboxDelegate()
    deleg._show_grip = False
    img = QImage(60, 30, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    try:
        opt = QStyleOptionViewItem()
        opt.rect = QRect(0, 0, 60, 30)
        deleg._paint_switch(p, opt, True)
    finally:
        p.end()
    return img


def test_modliste_schalter_eckig_nur_im_cyberpunk(app):
    # Track liegt bei x=8..42, y=6..24 -- die Ecke ist nur eckig gefüllt
    rund = _schalter_bild(app, MODERN_THEME_DARK)
    assert QColor.fromRgba(rund.pixel(8, 6)).alpha() < 128
    eckig = _schalter_bild(app, CYBER)
    assert QColor.fromRgba(eckig.pixel(8, 6)).alpha() == 255
    assert QColor.fromRgba(eckig.pixel(8, 6)).name() == dark_theme.theme_color("accent")


def test_versionen_und_prioritaet_in_monospace(app):
    from anvil.models.mod_list_model import COL_NAME, COL_PRIORITY, COL_VERSION, ModListModel, ModRow
    model = ModListModel()
    model.set_mods([ModRow(True, "A", version="1.0", folder_name="A")])
    dark_theme.load_theme(CYBER)
    for col in (COL_VERSION, COL_PRIORITY):
        font = model.data(model.index(0, col), Qt.ItemDataRole.FontRole)
        assert font is not None and font.family() == "monospace"
    assert model.data(model.index(0, COL_NAME), Qt.ItemDataRole.FontRole) is None
    dark_theme.load_theme(MODERN_THEME_DARK)
    assert model.data(model.index(0, COL_VERSION), Qt.ItemDataRole.FontRole) is None


def test_profilleiste_eckig_im_cyberpunk():
    from anvil.widgets._profile_bar import styles
    dark_theme.load_theme(CYBER)
    assert "border-radius: 7px" not in styles._button_style()
    assert "border-radius: 0" in styles._tab_style_selected()
    dark_theme.load_theme(MODERN_THEME_DARK)
    assert "border-radius: 7px" in styles._button_style()


def test_profilkarten_eckig_im_cyberpunk():
    from anvil.styles import layout_mode
    layout_mode.set_active_layout(layout_mode.LAYOUT_BOXES)

    def karte(qss):
        return re.search(r"#profileCard \{[^}]*\}", qss).group(0)
    assert "border-radius: 0" in karte(dark_theme.load_theme(CYBER))
    assert "border-radius: 7px" in karte(dark_theme.load_theme(MODERN_THEME_DARK))


# ── Einstellungen → Stil ───────────────────────────────────────────

class _InstanceManager:
    def __init__(self, root: Path):
        self._root = root
        (root / "Test").mkdir(parents=True, exist_ok=True)

    def current_instance(self):
        return "Test"

    def load_instance(self, _name):
        return {}

    def save_instance(self, _name, _data):
        pass

    def instances_path(self):
        return self._root


@pytest.fixture
def dialog(app, monkeypatch, tmp_path):
    from anvil.widgets.settings_dialog import SettingsDialog
    pfad = tmp_path / "settings.ini"
    monkeypatch.setattr(SettingsDialog, "_settings", staticmethod(
        lambda: QSettings(str(pfad), QSettings.Format.IniFormat)))
    monkeypatch.setattr(SettingsDialog, "load_api_key", staticmethod(lambda: ""))
    monkeypatch.setattr("anvil.core.overlay_deployer.environment_problems",
                        lambda _u, _g: [])
    vorher = app.styleSheet()
    offen = []

    def bauen():
        dlg = SettingsDialog(instance_manager=_InstanceManager(tmp_path / "inst"))
        offen.append(dlg)
        return dlg

    yield bauen, (lambda: QSettings(str(pfad), QSettings.Format.IniFormat))
    for dlg in offen:
        dlg.deleteLater()
    app.setStyleSheet(vorher)


def test_drei_design_karten(dialog):
    bauen, _ = dialog
    dlg = bauen()
    karten = [dlg._btn_design_dark, dlg._btn_design_light, dlg._btn_design_cyber]
    assert [k.objectName() for k in karten] == ["designCard"] * 3
    from anvil.core.translator import tr
    assert dlg._btn_design_cyber.text() == tr("settings.design_cyberpunk")
    assert dlg._btn_design_dark.isChecked()
    assert not dlg._btn_design_cyber.isChecked()


def test_cyberpunk_waehlen_zeigt_farbpaare_statt_akzent(dialog):
    bauen, _ = dialog
    dlg = bauen()
    dlg.show()
    assert set(dlg._pair_buttons) == set(MODERN_CYBER_PAIRS)
    from anvil.core.translator import tr
    assert dlg._accent_buttons["magenta"].text().strip() == tr("settings.accent_magenta")
    assert not dlg._accent_row.isHidden() and dlg._pair_row.isHidden()
    dlg._btn_design_cyber.click()
    assert dlg._selected_modern_theme() == CYBER
    assert dlg._btn_design_cyber.isChecked() and not dlg._btn_design_dark.isChecked()
    assert not dlg._pair_row.isHidden() and dlg._accent_row.isHidden()
    dlg._btn_design_light.click()
    assert not dlg._accent_row.isHidden() and dlg._pair_row.isHidden()


def test_cyberpunk_und_paar_werden_gespeichert_und_geladen(dialog, app):
    bauen, einst = dialog
    dlg = bauen()
    dlg._btn_design_cyber.click()
    dlg._pair_buttons["matrix"].click()
    assert dlg._pair_buttons["matrix"].isChecked()
    assert not dlg._pair_buttons["neon"].isChecked()
    dlg._preview_theme()
    assert MODERN_CYBER_PAIRS["matrix"][0] in app.styleSheet()
    dlg.accept()
    s = einst()
    assert s.value("style/theme") == CYBER
    assert s.value("style/cyber_pair") == "matrix"
    neu = bauen()
    assert neu._btn_design_cyber.isChecked()
    assert neu._pair_buttons["matrix"].isChecked()
    assert neu._selected_pair == "matrix"


def test_abbrechen_stellt_vorheriges_paar_wieder_her(dialog, app):
    bauen, einst = dialog
    s = einst()
    s.setValue("style/theme", CYBER)
    s.setValue("style/cyber_pair", "blood")
    s.sync()
    dlg = bauen()
    dlg._pair_buttons["violet"].click()
    dlg._preview_theme()
    assert MODERN_CYBER_PAIRS["violet"][0] in app.styleSheet()
    dlg.reject()
    assert dark_theme.theme_color("accent") == MODERN_CYBER_PAIRS["blood"][0]
    assert einst().value("style/cyber_pair") == "blood"


# ── Hell/Dunkel-Umschalter in der Titelzeile ───────────────────────

def test_umschalter_aus_cyberpunk_geht_nach_hell(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess("""
        from anvil.styles import dark_theme
        s = fenster._settings()
        s.setValue("style/theme", "Anvil Cyberpunk")
        s.setValue("style/cyber_pair", "classic")
        s.sync()
        fenster._update_title_theme_btn()
        ergebnis["knopf_vorher"] = fenster._title_theme_btn.text()
        ergebnis["soll_vorher"] = tr("settings.design_light")
        fenster._on_title_theme_toggle()
        ergebnis["theme"] = fenster._settings().value("style/theme", "")
        ergebnis["knopf_nachher"] = fenster._title_theme_btn.text()
        ergebnis["soll_nachher"] = tr("settings.design_dark")
        fenster._on_title_theme_toggle()
        ergebnis["zurueck"] = fenster._settings().value("style/theme", "")
    """)
    assert ergebnis["knopf_vorher"] == ergebnis["soll_vorher"]
    assert ergebnis["theme"] == "Anvil Hell"
    assert ergebnis["knopf_nachher"] == ergebnis["soll_nachher"]
    assert ergebnis["zurueck"] == "Anvil Dunkel"


def test_start_mit_cyberpunk_laedt_das_paar(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess("""
        from anvil.styles import dark_theme
        s = fenster._settings()
        s.setValue("style/theme", "Anvil Cyberpunk")
        s.setValue("style/cyber_pair", "violet")
        s.sync()
        from anvil.mainwindow import MainWindow
        zweites = MainWindow()
        ergebnis["accent"] = dark_theme.theme_color("accent")
        ergebnis["qss"] = "#b26bff" in app.styleSheet()
    """)
    assert ergebnis == {"accent": MODERN_CYBER_PAIRS["violet"][0], "qss": True}


def test_einstellungen_ok_wendet_das_paar_im_fenster_an(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess("""
        from anvil.styles import dark_theme
        from anvil.widgets.settings_dialog import SettingsDialog
        def ok(dlg):
            s = fenster._settings()
            s.setValue("style/theme", "Anvil Cyberpunk")
            s.setValue("style/cyber_pair", "blood")
            s.sync()
            return SettingsDialog.DialogCode.Accepted
        SettingsDialog.exec = ok
        fenster._on_menu_settings()
        ergebnis["accent"] = dark_theme.theme_color("accent")
    """)
    assert ergebnis == {"accent": MODERN_CYBER_PAIRS["blood"][0]}


def test_kategorie_chips_und_cover_eckig_im_cyberpunk():
    from anvil.dialogs._mod_detail_dialog.categories import _category_chip_style
    from anvil.widgets._game_panel.helpers import _game_btn_style
    dark_theme.load_theme(CYBER)
    assert "13px" not in _category_chip_style()
    assert "9px" not in _game_btn_style()
    dark_theme.load_theme(MODERN_THEME_DARK)
    assert "border-radius: 13px" in _category_chip_style()
    assert "border-radius: 9px" in _game_btn_style()


def test_cyberpunk_karte_zeigt_das_gewaehlte_paar(dialog):
    bauen, _ = dialog
    dlg = bauen()
    for paar in ("matrix", "violet"):
        dlg._pair_buttons[paar].click()
        bild = dlg._btn_design_cyber.icon().pixmap(222, 67).toImage()
        assert bild.pixelColor(1, 30).name() == MODERN_CYBER_PAIRS[paar][0]


# ── Rest der Widgets eckig, Rahmen-Kontrast ────────────────────────

@pytest.mark.parametrize("paar", list(MODERN_CYBER_PAIRS))
def test_rahmen_heben_sich_vom_hintergrund_ab(paar):
    dark_theme.load_theme(CYBER, pair=paar)
    pal = dark_theme.current_palette()
    assert dark_theme._contrast(pal["line"], pal["bg"]) >= 1.8


def _ecke_deckend(img: QImage, x: int, y: int) -> bool:
    return QColor.fromRgba(img.pixel(x, y)).alpha() == 255


@pytest.mark.parametrize("design, eckig", [(CYBER, True), (MODERN_THEME_DARK, False)])
def test_widget_qss_eckig_nur_im_cyberpunk(app, design, eckig):
    from anvil.widgets.log_panel import LevelBadge, LogEntry, LogPanel
    from anvil.widgets.toast import Toast
    from PySide6.QtWidgets import QWidget
    geladen = dark_theme.load_theme(design)
    eltern = QWidget()
    badge = LevelBadge("info")
    texte = [
        LogEntry("info", "x", "00:00").styleSheet(),
        badge.styleSheet(),
        LogPanel()._scroll_area.styleSheet(),
        # Die Meldung hat kein eigenes QSS mehr, sie steht im Design (#toast)
        re.search(r"#toast \{[^}]*\}", geladen).group(0),
    ]
    assert Toast(eltern, "x", duration=10).styleSheet() == ""
    badge.setChecked(True)
    badge.set_count(1)
    texte.append(badge.styleSheet())
    for qss in texte:
        radien = re.findall(r"radius:\s*([\d.]+)px", qss)
        if eckig:
            assert radien == [] and "radius: 0" in qss
        else:
            assert radien and all(float(r) > 0 for r in radien)


@pytest.mark.parametrize("design, eckig", [(CYBER, True), (MODERN_THEME_DARK, False)])
def test_chips_und_kacheln_eckig_nur_im_cyberpunk(app, design, eckig):
    from PySide6.QtGui import QStandardItem, QStandardItemModel
    from PySide6.QtWidgets import QListView, QStyle
    from anvil.widgets._instance_wizard.delegate import _GameTileDelegate
    from anvil.widgets.instance_dropdown import _chip_pixmap
    from anvil.widgets.instance_manager_dialog import (
        InstanceManagerDialog, _InstanceListDelegate)
    dark_theme.load_theme(design)

    chip = _chip_pixmap(None, "Spiel", 26, 26, color="#3d4a52").toImage()
    assert _ecke_deckend(chip, 0, 0) is eckig
    feld = InstanceManagerDialog._swatch_pixmap("#3d4a52", False).toImage()
    assert _ecke_deckend(feld, 1, 1) is eckig

    modell = QStandardItemModel()
    eintrag = QStandardItem("Spiel")
    eintrag.setData("kurz", Qt.ItemDataRole.UserRole)
    eintrag.setData("#3d4a52", Qt.ItemDataRole.UserRole + 1)
    modell.appendRow(eintrag)
    ansicht = QListView()
    for deleg, rect, ecke, auswahl in (
        (_GameTileDelegate(ansicht), QRect(0, 0, 200, 68), (4, 4), False),
        (_InstanceListDelegate(ansicht), QRect(0, 0, 200, 42), (18, 26 + 8 - 1), False),
        (_InstanceListDelegate(ansicht), QRect(0, 0, 200, 42), (8, 1), True),
    ):
        img = QImage(rect.size(), QImage.Format.Format_ARGB32)
        img.fill(Qt.GlobalColor.transparent)
        p = QPainter(img)
        try:
            opt = QStyleOptionViewItem()
            opt.rect = rect
            if auswahl:
                opt.state |= QStyle.StateFlag.State_Selected
            deleg.paint(p, opt, modell.index(0, 0))
        finally:
            p.end()
        x, y = ecke
        assert (QColor.fromRgba(img.pixel(x, y)).alpha() > 0) is eckig, (deleg, ecke)


@pytest.mark.parametrize("design", [CYBER, MODERN_THEME_DARK, dark_theme.MODERN_THEME_LIGHT])
def test_meldung_nimmt_die_farben_des_designs(app, design):
    """Marc 01.12.: die Meldung war fest tuerkis und passte zu keinem Design."""
    from anvil.widgets.toast import Toast
    from PySide6.QtWidgets import QWidget
    qss = dark_theme.load_theme(design)
    farben = dark_theme.current_palette()
    block = re.search(r"#toast \{[^}]*\}", qss).group(0)
    assert farben["accent"].lower() in block.lower()
    assert "#006868" not in block
    eltern = QWidget()
    eltern.setStyleSheet(qss)
    eltern.resize(400, 200)
    toast = Toast(eltern, "ArchiveXL aktualisiert", duration=10)
    assert toast.objectName() == "toast"
    eltern.deleteLater()


def test_jedes_paar_hat_eine_schwester_in_der_anderen_reihe():
    """Leuchtend oben, matt darunter — gleicher Name, gleiche Spalte (Marc, 12.12.)."""
    hell, matt = dark_theme.MODERN_CYBER_BRIGHT_PAIRS, dark_theme.MODERN_CYBER_DARK_PAIRS
    assert len(hell) == len(matt) == 7
    assert set(hell) | set(matt) == set(MODERN_CYBER_PAIRS)
    namen = [dark_theme.pair_label_key(k) for k in hell]
    assert namen == ["neon", "classic", "matrix", "blood", "violet", "ember", "deepsea"]
    # Nacht ist das matte Neon, sonst heißen die Schwestern gleich
    assert [dark_theme.pair_label_key(k) for k in matt] == ["night", *namen[1:]]
    for oben, unten in zip(hell, matt):
        assert MODERN_CYBER_PAIRS[oben] != MODERN_CYBER_PAIRS[unten]


def test_matte_paare_unter_den_leuchtenden(dialog):
    bauen, _ = dialog
    dlg = bauen()
    raster = dlg._pair_grid
    for spalte, (oben, unten) in enumerate(zip(dark_theme.MODERN_CYBER_BRIGHT_PAIRS,
                                               dark_theme.MODERN_CYBER_DARK_PAIRS), start=1):
        assert raster.getItemPosition(raster.indexOf(dlg._pair_buttons[oben]))[:2] == (0, spalte)
        assert raster.getItemPosition(raster.indexOf(dlg._pair_buttons[unten]))[:2] == (1, spalte)


def _hell_und_saettigung(farbe: str) -> tuple[float, float]:
    import colorsys

    def kanal(c: float) -> float:
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (int(farbe[i:i + 2], 16) / 255 for i in (1, 3, 5))
    hell = 0.2126 * kanal(r) + 0.7152 * kanal(g) + 0.0722 * kanal(b)
    return hell, colorsys.rgb_to_hsv(r, g, b)[1]


def test_matt_ist_gedaempfter_als_die_schwester():
    """Matt = weniger satt und nicht heller als die leuchtende Schwester."""
    for oben, unten in zip(dark_theme.MODERN_CYBER_BRIGHT_PAIRS,
                           dark_theme.MODERN_CYBER_DARK_PAIRS):
        h_oben, s_oben = _hell_und_saettigung(MODERN_CYBER_PAIRS[oben][0])
        h_unten, s_unten = _hell_und_saettigung(MODERN_CYBER_PAIRS[unten][0])
        assert h_unten <= h_oben and s_unten < s_oben, (oben, unten)


def test_keine_hauptfarbe_ist_pink():
    """Die Hauptfarbe trägt die Hauptknöpfe — dort nie Pink (Marc)."""
    for paar, (haupt, _zweit) in MODERN_CYBER_PAIRS.items():
        assert not dark_theme._is_pink(haupt), paar
