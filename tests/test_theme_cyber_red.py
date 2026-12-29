"""Viertes Design „Anvil Cyber-Red“: fünf Varianten, je leuchtend und matt, Aufbau mit Kästen."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from anvil.styles import cyber_red, dark_theme
from anvil.styles.dark_theme import (
    MODERN_THEME_CYBER,
    MODERN_THEME_DARK,
    MODERN_THEME_LIGHT,
    MODERN_THEME_RED as RED,
)
from anvil.styles.layout_mode import (
    LAYOUT_BOXES, LAYOUT_CLASSIC, layout_for_theme, set_active_layout,
)

SPRACHEN = ("de", "en", "es", "fr", "it", "pt", "ru")
LOCALES = Path(__file__).parents[1] / "anvil" / "locales"
MODERN = Path(__file__).parents[1] / "anvil" / "styles" / "modern"


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def _zurueck_auf_dunkel():
    yield
    set_active_layout(LAYOUT_CLASSIC)
    dark_theme.load_theme(MODERN_THEME_DARK)


def _einstellungen(tmp_path) -> QSettings:
    return QSettings(str(tmp_path / "AnvilOrganizer.conf"), QSettings.Format.IniFormat)


def _regeln(qss: str, selektor: str) -> list[str]:
    ohne = re.sub(r"/\*.*?\*/", "", qss, flags=re.S)
    return [rumpf for kopf, rumpf in re.findall(r"([^{}]+)\{([^}]*)\}", ohne)
            if selektor in (teil.strip() for teil in kopf.split(","))]


def _letzte_farbe(qss: str, selektor: str, eigenschaft: str) -> str:
    """Wert, den Qt am Ende nimmt: die letzte Regel mit dieser Eigenschaft."""
    wert = ""
    for rumpf in _regeln(qss, selektor):
        for zeile in rumpf.split(";"):
            name, _, rest = zeile.partition(":")
            if name.strip() == eigenschaft:
                wert = rest.strip()
    return wert


# ── Name, Liste, Aufbau ────────────────────────────────────────────

def test_cyber_red_ist_ein_modernes_design():
    assert RED == "Anvil Cyber-Red"
    assert dark_theme.is_modern_theme(RED)
    assert dark_theme.MODERN_THEMES[-1] == RED


def test_migration_laesst_cyber_red_stehen(tmp_path):
    s = _einstellungen(tmp_path)
    s.setValue("style/theme", RED)
    dark_theme.migrate_theme_settings(s)
    assert s.value("style/theme") == RED


def test_aufbau_mit_kaesten():
    assert layout_for_theme(RED) == LAYOUT_BOXES
    assert layout_for_theme(MODERN_THEME_CYBER) == LAYOUT_BOXES
    assert layout_for_theme(MODERN_THEME_DARK) == LAYOUT_CLASSIC


# ── Varianten ──────────────────────────────────────────────────────

def test_jede_variante_leuchtend_und_matt():
    hell = ["classic", "red", "teal", "calm", "yellow"]
    assert list(cyber_red.VARIANTS) == [*hell, *(f"{k}_m" for k in hell)]
    assert cyber_red.MATTE_VARIANTS == tuple(f"{k}_m" for k in hell)
    for key in hell:
        matt = cyber_red.VARIANTS[f"{key}_m"]
        for rolle, name in cyber_red.VARIANTS[key].items():
            # matt = dieselbe Farbe gedämpft, nur „AKTIV“ bleibt leuchtend
            erwartet = name if rolle == "badge" or name.endswith("_m") else name + "_m"
            # Ausnahme Rot matt: ganz ohne Gelb, aktives Profil türkis (Marc, 12.12.)
            if key == "red" and rolle in ("badge", "profile"):
                erwartet = {"badge": "teal", "profile": "teal_m"}[rolle]
            assert matt[rolle] == erwartet, (key, rolle)
    # Klassik matt ist genau die frühere Variante „Matt“
    assert cyber_red.VARIANTS["classic_m"] == dict(
        badge="teal", shared="red_m", title="teal_m", frame="red_m", switch="teal_m",
        button="white_m", button2="white_m", start="red_m", count="yellow_m",
        select="red_m", menu="red_m", profile="red_m")
    for rollen in cyber_red.VARIANTS.values():
        assert set(rollen) == set(cyber_red.ROLES)
        assert set(rollen.values()) <= set(cyber_red.COLORS)


@pytest.mark.parametrize("variante", list(cyber_red.VARIANTS))
def test_jede_variante_ersetzt_alle_platzhalter(variante):
    qss = dark_theme.load_theme(RED, variant=variante)
    assert qss
    assert "{{" not in qss and "}}" not in qss
    pal = dark_theme.current_palette()
    farben = cyber_red.variant_colors(variante)
    assert pal["accent"] == farben["switch"]
    assert pal["button2"] == farben["button2"]
    assert pal["square"] == "1"
    assert dark_theme.theme_radius(7) == 0


@pytest.mark.parametrize("variante", list(cyber_red.VARIANTS))
def test_rollen_gewinnen_gegen_cyberpunk(variante):
    """Die Rollen-Dateien hängen hinten: ihre Farben setzen sich durch."""
    set_active_layout(LAYOUT_BOXES)
    qss = dark_theme.load_theme(RED, variant=variante)
    f = cyber_red.variant_colors(variante)
    assert _letzte_farbe(qss, "#panelBoxTitle", "color") == f["title"]
    assert _letzte_farbe(qss, "#panelBox", "border-top") == f"2px solid {f['frame']}"
    assert _letzte_farbe(qss, "QPushButton", "color") == f["button"]
    assert _letzte_farbe(qss, "#modHeadBtn", "color") == f["button2"]
    assert _letzte_farbe(qss, "#startButton", "background") == f["start"]
    assert _letzte_farbe(qss, "#toolbarActiveValue", "color") == f["count"]
    assert _letzte_farbe(qss, "QTabBar::tab:selected", "color") == f["select"]
    assert _letzte_farbe(qss, "#mainMenuBtn", "color") == f["menu"]
    assert _letzte_farbe(qss, "#profileCard[active=\"true\"]", "border") == \
        f"1px solid {f['profile']}"
    assert _letzte_farbe(qss, "#profileCardBadge", "color") == f["badge"]
    normal, aktiv = cyber_red.profile_name_colors(variante)
    assert _letzte_farbe(qss, "#profileCardName", "color") == normal
    assert _letzte_farbe(qss, "#profileCard[active=\"true\"] #profileCardName", "color") == aktiv
    assert "{{" not in qss
    assert _letzte_farbe(qss, "#profileActionLink", "color") == f["button"]
    assert _letzte_farbe(qss, "#catEditLink:hover", "color") == \
        dark_theme.current_palette()["r_button_hover"]


def test_b_rot_alle_knoepfe_tuerkis_profil_gelb():
    f = cyber_red.variant_colors("red")
    assert f["button"] == f["button2"] == cyber_red.COLORS["teal"]
    assert f["profile"] == f["badge"] == cyber_red.COLORS["yellow"]


@pytest.mark.parametrize("variante", list(cyber_red.VARIANTS))
def test_geteilt_nie_wie_ok_warnung_oder_schrift(variante):
    """„Aus Default geteilt“ darf nicht wie Konflikt, Fehler oder Text aussehen."""
    dark_theme.load_theme(RED, variant=variante)
    pal = dark_theme.current_palette()
    assert pal["accent2"] not in {pal["ok"], pal["warn"], pal["txt"], pal["txt2"]}
    # Auswahl-Fläche nie in der Farbe von „geteilt“
    farbe = pal["accent2"].lstrip("#")
    rgb = ",".join(str(int(farbe[i:i + 2], 16)) for i in (0, 2, 4))
    assert rgb not in pal["row_select"]
    qss = dark_theme.load_theme(RED, variant=variante)
    assert _letzte_farbe(qss, "QAbstractItemView::item:selected", "background") == \
        pal["row_select"]


def test_kasten_regeln_nur_im_aufbau_mit_kaesten():
    """Wie bei Cyberpunk: im gewohnten Aufbau (bis zum Neustart) keine
    Kästen-Regeln, also keine gelbe Linie und kein umgefärbter Start-Knopf."""
    gelb = cyber_red.COLORS["yellow"]  # Start-Farbe der Variante „teal“
    set_active_layout(LAYOUT_CLASSIC)
    qss = dark_theme.load_theme(RED, variant="teal")
    assert "#panelBox {" not in qss
    assert "stop:0.34" not in qss
    assert _letzte_farbe(qss, "#startButton", "background") != gelb
    assert "stop:0.34" not in dark_theme.load_theme(RED, variant="red")
    set_active_layout(LAYOUT_BOXES)
    qss = dark_theme.load_theme(RED, variant="teal")
    assert "#panelBox {" in qss
    assert _letzte_farbe(qss, "#startButton", "background") == gelb
    qss = dark_theme.load_theme(RED, variant="red")  # nur B hat die Linien
    assert "stop:0.34" in qss
    linie = f"2px solid {cyber_red.COLORS['yellow']}"
    assert _letzte_farbe(qss, "#filterStrip", "border-right") == linie
    assert _letzte_farbe(qss, "#filterPanelBody", "border-right") == linie
    # Splitter-Griffe nur dort gelb, wo ein echter Splitter zwischen Kästen liegt
    # (auch kein Griff ohne Namen, sonst zwei Linien neben dem zugeklappten Filter-Panel)
    gelbe_griffe = set()
    ohne_kommentare = re.sub(r"/\*.*?\*/", "", qss, flags=re.S)
    for sel, block in re.findall(r"([^{}]*)\{([^}]*)\}", ohne_kommentare):
        if gelb not in block:
            continue
        for teil in sel.split(","):
            teil = teil.strip()
            if "::handle" not in teil or teil.startswith(("QScrollBar", "QSlider")):
                continue
            treffer = re.fullmatch(r"QSplitter#(\w+)::handle(:\w+)*", teil)
            assert treffer, teil
            gelbe_griffe.add(treffer.group(1))
    assert gelbe_griffe == {"mainSplitter", "layoutTopSplitter", "layoutVSplitter"}


def test_alte_variante_matt_wird_klassik_matt(tmp_path):
    s = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    s.setValue(cyber_red.SETTINGS_KEY, "matte")
    assert cyber_red.variant_pref(s) == "classic_m"


def test_unbekannte_variante_wird_klassik(tmp_path):
    s = _einstellungen(tmp_path)
    assert cyber_red.variant_pref(s) == "classic"
    s.setValue(cyber_red.SETTINGS_KEY, "yellow")
    assert cyber_red.variant_pref(s) == "yellow"
    s.setValue(cyber_red.SETTINGS_KEY, "quatsch")
    assert cyber_red.variant_pref(s) == "classic"
    dark_theme.load_theme(RED, variant="quatsch")
    assert dark_theme.current_palette()["accent"] == \
        cyber_red.variant_colors("classic")["switch"]


def test_cyberpunk_bleibt_unberuehrt():
    qss = dark_theme.load_theme(MODERN_THEME_CYBER, pair="neon")
    assert "r_title" not in qss
    assert "#profileInlineInput" not in "".join(
        k for k in re.findall(r"([^{}]+)\{", qss) if "r_profile" in k)
    assert "r_title" not in dark_theme.current_palette()
    assert cyber_red.COLORS["red"] not in qss


def test_symbole_in_eigenem_ordner():
    dark_theme.load_theme(RED)
    for name in ("check.svg", "down.svg", "switch-on-lg.svg", "switch-off-lg.svg"):
        assert (MODERN / "cyber-red" / name).is_file(), name
    assert "modern/cyber-red" in dark_theme.load_theme(RED)


# ── Texte ──────────────────────────────────────────────────────────

@pytest.mark.parametrize("sprache", SPRACHEN)
def test_texte_in_allen_sprachen(sprache):
    daten = json.loads((LOCALES / f"{sprache}.json").read_text(encoding="utf-8"))
    s = daten["settings"]
    assert s["design_cyber_red"] == "Cyber-Red"
    for key in ["red_variant", "row_bright", "row_matte",
                *(f"red_{cyber_red.label_key(v)}" for v in cyber_red.VARIANTS)]:
        assert s[key].strip(), key
    assert "red_matte" not in s
    assert "Anvil Cyber-Red" in daten["layout_switch"]["text_boxes_red"]


# ── Einstellungen ──────────────────────────────────────────────────

class _InstanceManager:
    def __init__(self, root):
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
    dlg = SettingsDialog(instance_manager=_InstanceManager(tmp_path / "inst"))
    yield dlg
    dlg._preview_timer.stop()
    dlg.deleteLater()
    app.setStyleSheet(vorher)


def test_vierte_karte_und_varianten_nur_bei_cyber_red(dialog):
    assert RED in dialog._design_buttons
    assert set(dialog._variant_buttons) == set(cyber_red.VARIANTS)
    dialog._btn_design_red.click()
    assert not dialog._variant_row.isHidden()
    assert dialog._pair_row.isHidden() and dialog._accent_row.isHidden()
    dialog._btn_design_cyber.click()
    assert dialog._variant_row.isHidden() and not dialog._pair_row.isHidden()
    dialog._btn_design_light.click()
    assert dialog._variant_row.isHidden() and not dialog._accent_row.isHidden()


def test_variante_wird_gespeichert(dialog):
    dialog._btn_design_red.click()
    dialog._variant_buttons["yellow"].click()
    assert dialog._variant_buttons["yellow"].isChecked()
    assert not dialog._variant_buttons["classic"].isChecked()
    dialog._preview_theme()
    assert dark_theme.current_palette()["accent"] == cyber_red.COLORS["yellow"]
    dialog.accept()
    s = dialog._settings()
    assert s.value("style/theme") == RED
    assert s.value(cyber_red.SETTINGS_KEY) == "yellow"


def test_abbrechen_nimmt_vorschau_zurueck(dialog, app):
    dark_theme.apply_theme(app, MODERN_THEME_LIGHT)
    dialog._previous_theme = MODERN_THEME_LIGHT
    dialog._btn_design_red.click()
    dialog._variant_buttons["teal"].click()
    dialog._preview_theme()
    assert dark_theme.current_palette()["accent"] == cyber_red.COLORS["teal"]
    dialog.reject()
    assert "r_title" not in dark_theme.current_palette()


# ── Hell-Knopf oben ────────────────────────────────────────────────

def test_hell_knopf_geht_von_cyber_red_nach_hell(app, tmp_path):
    from anvil._mainwindow.menus import _MenusMixin
    from anvil._mainwindow.notifications import _NotificationsMixin

    class _Fenster(_NotificationsMixin, _MenusMixin):
        def __init__(self, s):
            self._s = s
            self._classic_layout = True
            self.instance_manager = type(
                "_Inst", (), {"current_instance": staticmethod(lambda: "")})()

        def _settings(self):
            return self._s

        def styleSheet(self):
            return ""

        def _restore_view_settings(self):
            pass

        def _update_title_theme_btn(self):
            pass

        def _offer_layout_restart(self):
            pass

    s = _einstellungen(tmp_path)
    s.setValue("style/theme", RED)
    vorher = app.styleSheet()
    try:
        _Fenster(s)._on_title_theme_toggle()
    finally:
        app.setStyleSheet(vorher)
    assert s.value("style/theme") == MODERN_THEME_LIGHT


# ── Neustart-Hinweis ───────────────────────────────────────────────

def test_offener_neustart_hinweis_nennt_das_neue_design(app, tmp_path):
    from anvil._mainwindow.layout_switch import _LayoutSwitchMixin
    from anvil.core.translator import tr
    from PySide6.QtWidgets import QWidget

    class _Fenster(QWidget, _LayoutSwitchMixin):
        def __init__(self, s):
            super().__init__()
            self._s = s
            self._layout_mode = LAYOUT_CLASSIC

        def _settings(self):
            return self._s

    s = _einstellungen(tmp_path)
    fenster = _Fenster(s)
    try:
        s.setValue("style/theme", MODERN_THEME_CYBER)
        fenster._offer_layout_restart()
        box = fenster._layout_restart_box
        assert box.text() == tr("layout_switch.text_boxes")
        s.setValue("style/theme", RED)
        fenster._offer_layout_restart()
        assert fenster._layout_restart_box is box
        assert box.text() == tr("layout_switch.text_boxes_red")
        box.close()
    finally:
        fenster.deleteLater()


def test_vier_design_karten_passen_in_schmale_dialoge(dialog):
    """Auf 1366er Bildschirmen mit 125 % ist der Dialog nur ~1050 px breit."""
    gruppe = dialog._btn_design_red.parentWidget()
    assert gruppe.minimumSizeHint().width() <= 1010


def test_offenes_filter_panel_malt_die_gelbe_linie(app):
    """Die Linie muss wirklich gemalt werden, nicht nur im QSS stehen."""
    from anvil.widgets.filter_panel import FilterPanel

    set_active_layout(LAYOUT_BOXES)
    panel = FilterPanel()
    vorher = app.styleSheet()
    app.setStyleSheet(dark_theme.load_theme(RED, variant="red"))  # nur B hat Linien
    try:
        panel.set_open(True)
        panel.resize(224, 300)
        panel.show()
        app.processEvents()
        bild = panel.grab().toImage()
        gelb = cyber_red.COLORS["yellow"].lower()
        rechts = bild.pixelColor(bild.width() - 1, bild.height() // 2).name()
        assert rechts == gelb
        app.setStyleSheet(dark_theme.load_theme(RED, variant="classic"))
        app.processEvents()
        bild = panel.grab().toImage()
        assert bild.pixelColor(bild.width() - 1, bild.height() // 2).name() != gelb
        app.setStyleSheet(dark_theme.load_theme(RED, variant="red"))
        app.processEvents()
        panel.set_open(False)
        app.processEvents()
        assert not panel._content_widget.isVisible()
    finally:
        panel.close()
        panel.deleteLater()
        app.setStyleSheet(vorher)


@pytest.mark.parametrize("variante", list(cyber_red.VARIANTS))
def test_gelbe_linien_nur_bei_b(variante):
    """Marc: die gelben Trennlinien gehören nur zu Vorlage B („Rot“);
    wechselt man die Vorlage, verschwinden sie (Kästen-Aufbau)."""
    set_active_layout(LAYOUT_BOXES)
    qss = dark_theme.load_theme(RED, variant=variante)
    gelb = cyber_red.COLORS["yellow"]
    griff = _letzte_farbe(qss, "QSplitter#mainSplitter::handle:horizontal", "background")
    leiste = _letzte_farbe(qss, "#filterStrip", "border-right")
    if variante == "red":  # nur B leuchtend (Rot matt ganz ohne Gelb, Marc 12.12.)
        farbe = cyber_red.variant_lines(variante)
        assert farbe == gelb
        assert farbe in griff
        assert leiste == f"2px solid {farbe}"
    else:
        assert cyber_red.variant_lines(variante) is None
        for g in (gelb, cyber_red.COLORS["yellow_m"]):
            assert g not in (griff or "")
            assert g not in (leiste or "")
        assert "#filterPanelBody" not in qss


def test_matte_variante_unter_ihrer_leuchtenden(dialog):
    """Zwei Reihen „Leuchtend“/„Matt“, die matte Schwester steht genau darunter."""
    raster = dialog._variant_grid
    for key in cyber_red.MATTE_VARIANTS:
        oben = raster.getItemPosition(raster.indexOf(dialog._variant_buttons[key[:-2]]))
        unten = raster.getItemPosition(raster.indexOf(dialog._variant_buttons[key]))
        assert (oben[0], unten[0]) == (0, 1) and oben[1] == unten[1], key
        assert dialog._variant_buttons[key].text() == dialog._variant_buttons[key[:-2]].text()


@pytest.mark.parametrize("sprache", SPRACHEN)
def test_farbreihen_passen_in_jeder_sprache(app, monkeypatch, tmp_path, sprache):
    """Farbpaare (7 je Reihe) und Varianten (5 je Reihe) passen in jeder Sprache in den
    ~1050 px schmalen Dialog (1366er Bildschirm, 125 %); 1000 px lassen Platz für den Rand."""
    from anvil.core.translator import Translator
    from anvil.styles.dark_theme import MODERN_THEME_CYBER
    from anvil.widgets.settings_dialog import SettingsDialog
    pfad = tmp_path / "settings.ini"
    monkeypatch.setattr(SettingsDialog, "_settings", staticmethod(
        lambda: QSettings(str(pfad), QSettings.Format.IniFormat)))
    monkeypatch.setattr(SettingsDialog, "load_api_key", staticmethod(lambda: ""))
    monkeypatch.setattr("anvil.core.overlay_deployer.environment_problems",
                        lambda _u, _g: [])
    uebersetzer = Translator.instance()
    sprache_vorher = uebersetzer.current_language
    vorher = app.styleSheet()
    uebersetzer.load(sprache)
    try:
        for design in (MODERN_THEME_CYBER, RED):
            app.setStyleSheet(dark_theme.load_theme(design))
            dlg = SettingsDialog(instance_manager=_InstanceManager(tmp_path / "inst"))
            for reihe in (dlg._pair_row, dlg._variant_row):
                assert reihe.minimumSizeHint().width() <= 1000, (design, sprache)
            dlg.deleteLater()
    finally:
        uebersetzer.load(sprache_vorher)
        app.setStyleSheet(vorher)


@pytest.mark.parametrize("variant", list(cyber_red.VARIANTS))
def test_profilnamen_hellrot_nur_bei_klassik_rot_gelb(variant):
    """Wie die Listen im Spielmenü (Marc, 12.12.): hellrot bei Klassik/Rot/Gelb,
    sonst Schriftfarbe; das aktive Profil türkis — matt jeweils matt."""
    normal, aktiv = cyber_red.profile_name_colors(variant)
    matt = variant in cyber_red.MATTE_VARIANTS
    if variant.removesuffix("_m") in ("classic", "red", "yellow"):
        assert normal == cyber_red.COLORS["red_m" if matt else "red"]
    else:
        assert normal == cyber_red.BASE["txt"]
    assert aktiv == cyber_red.COLORS["teal_m" if matt else "teal"]
    # lesbar auf der Karte und auf der getönten Fläche des aktiven Profils
    palette = dark_theme._red_palette(variant)
    farbe = cyber_red.variant_colors(variant)
    assert dark_theme._contrast(normal, palette["panel2"]) >= 4.5
    assert dark_theme._contrast(aktiv, dark_theme._mix(palette["panel2"], farbe["profile"], 0.14)) >= 4.5


def test_aktiver_profilname_wird_tuerkis(app):
    """Der Name folgt dem Wechsel der aktiven Karte (Name wird neu poliert)."""
    from PySide6.QtGui import QPalette
    from anvil.widgets._profile_cards.widgets import ProfileCard
    vorher = app.styleSheet()
    app.setStyleSheet("#profileCardName { color: #ff0000; }"
                      " #profileCard[active=\"true\"] #profileCardName { color: #00ff00; }")
    try:
        karte = ProfileCard("ebb")
        karte.show()
        name = karte._name_lbl
        assert name.palette().color(QPalette.ColorRole.WindowText).name() == "#ff0000"
        karte.set_active(True)
        assert name.palette().color(QPalette.ColorRole.WindowText).name() == "#00ff00"
        karte.set_active(False)
        assert name.palette().color(QPalette.ColorRole.WindowText).name() == "#ff0000"
        karte.deleteLater()
    finally:
        app.setStyleSheet(vorher)


def test_profilnamen_regel_nur_bei_cyber_red_mit_kaesten():
    set_active_layout(LAYOUT_BOXES)
    assert "#profileCardName:disabled" not in dark_theme.load_theme(dark_theme.MODERN_THEME_CYBER)
    set_active_layout(LAYOUT_CLASSIC)
    assert _letzte_farbe(dark_theme.load_theme(RED, variant="red"), "#profileCardName", "color") == ""


@pytest.mark.parametrize("variante", ["red", "calm_m"])
def test_profilnamen_grau_wenn_gesperrt(app, variante):
    """Spiel läuft → Bereich gesperrt: Namen grau wie überall, nicht hellrot/türkis."""
    from PySide6.QtGui import QPalette
    from PySide6.QtWidgets import QWidget, QVBoxLayout
    from anvil.widgets._profile_cards.widgets import ProfileCard
    set_active_layout(LAYOUT_BOXES)
    vorher = app.styleSheet()
    app.setStyleSheet(dark_theme.load_theme(RED, variant=variante))
    try:
        huelle = QWidget()
        QVBoxLayout(huelle)
        karten = [ProfileCard("a", huelle), ProfileCard("b", huelle)]
        for karte in karten:
            huelle.layout().addWidget(karte)
        karten[1].set_active(True)
        huelle.show()
        farbe = lambda k: k._name_lbl.palette().color(QPalette.ColorRole.WindowText).name()
        normal, aktiv = cyber_red.profile_name_colors(variante)
        assert (farbe(karten[0]), farbe(karten[1])) == (normal, aktiv)
        huelle.setEnabled(False)
        grau = dark_theme.current_palette()["txt3"]
        assert farbe(karten[0]) == farbe(karten[1]) == grau
        huelle.deleteLater()
    finally:
        app.setStyleSheet(vorher)


def test_rot_matt_ganz_ohne_gelb(monkeypatch):
    """Marc, 12.12.: beim matten Rot kein Gelb — keine Linien, kein gelber Rahmen am
    aktiven Profil, kein gelbes „AKTIV“ (Gelb nur noch als Warn-/Update-Zeichen)."""
    rollen = cyber_red.variant_roles("red_m")
    assert not [r for r, name in rollen.items() if name.startswith("yellow")]
    assert cyber_red.variant_lines("red_m") is None
    # Warnfarbe umfärben: was dann noch gelb ist (hex, rgba oder Hover-Ton), ist kein Warnzeichen
    monkeypatch.setitem(cyber_red.BASE, "warn", "#123456")
    set_active_layout(LAYOUT_BOXES)
    qss = re.sub(r"/\*.*?\*/", "", dark_theme.load_theme(RED, variant="red_m"), flags=re.S)
    tokens = dark_theme.current_palette()
    gelb = {v.lower() for k, v in tokens.items() if isinstance(v, str)
            and any(g in v.lower() for g in ("#f2e600", "#c9a92a", "242,230,0", "201,169,42"))}
    assert not gelb, gelb
    for farbe in (cyber_red.COLORS["yellow"], cyber_red.COLORS["yellow_m"]):
        for teil in (farbe, ",".join(str(int(farbe[i:i + 2], 16)) for i in (1, 3, 5))):
            assert teil not in qss.lower().replace(" ", ""), teil


@pytest.mark.parametrize("variant", ["red_m", "red", "teal_m"])
def test_obere_leiste_in_knopffarbe_ohne_rand(app, variant):
    qss = dark_theme.load_theme(RED, variant=variant)
    normal = re.findall(r"QToolBar QToolButton, #titleThemeBtn, #titleNotifBtn \{([^}]*)\}", qss)
    farbe = cyber_red.variant_colors(variant)["button"]
    assert f"color: {farbe};" in normal[-1] and "border: none" in normal[-1]
    hover = re.findall(r"QToolBar QToolButton:hover, QToolBar QToolButton:pressed \{([^}]*)\}", qss)
    assert "border: none" in hover[-1]
