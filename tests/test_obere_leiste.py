"""Obere Leiste im Aufbau mit Kästen: Symbol vor der Schrift, Farbe folgt dem Design."""

_LEISTE = """
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QToolButton
fenster.resize(1900, 1000)
fenster.show()
app.processEvents()
bar = fenster._toolbar
knoepfe = [b for b in bar.findChildren(QToolButton) if b.property("barIcon")]
"""


def test_symbole_neben_der_schrift(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_LEISTE + """
sichtbar = [b for b in knoepfe if b.isVisible()]
ergebnis["namen"] = [b.property("barIcon") for b in sichtbar]
ergebnis["leer"] = [b.property("barIcon") for b in sichtbar if b.icon().isNull()]
neben = Qt.ToolButtonStyle.ToolButtonTextBesideIcon
ergebnis["stil"] = [b.objectName() for b in sichtbar if b.toolButtonStyle() != neben]
fenster._update_toolbar_menu()
ergebnis["haken"] = fenster._act_icons_text.isChecked()
fenster._act_text_only.trigger()
fenster._save_ui_state()
fenster._restore_view_settings()
ergebnis["nur_text"] = all(b.toolButtonStyle() == Qt.ToolButtonStyle.ToolButtonTextOnly
                           for b in sichtbar if b.objectName() != "titleNotifBtn")
""", design="Anvil Cyber-Red")
    assert sorted(ergebnis["namen"]) == [
        "bar/backup.svg", "bar/bell.svg", "bar/folder.svg", "bar/instances.svg",
        "bar/light.svg", "bar/plugin.svg", "bar/refresh.svg"]
    assert ergebnis["leer"] == []
    assert ergebnis["stil"] == ["titleNotifBtn"]
    assert ergebnis["haken"] and ergebnis["nur_text"]


def test_symbole_nehmen_die_farbe_des_neuen_designs(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_LEISTE + """
from anvil.styles.dark_theme import apply_theme
def farbe():
    bild = knoepfe[0].icon().pixmap(96, 96).toImage()
    return next(bild.pixelColor(x, y).name() for y in range(96) for x in range(96)
                if bild.pixelColor(x, y).alpha() == 255)
for variante in ("red_m", "teal_m"):
    apply_theme(app, "Anvil Cyber-Red", variant=variante)
    fenster._update_title_theme_btn()
    ergebnis[variante] = farbe()
""", design="Anvil Cyber-Red")
    from anvil.styles import cyber_red
    for variante in ("red_m", "teal_m"):
        assert ergebnis[variante] == cyber_red.variant_colors(variante)["menu"].lower()
