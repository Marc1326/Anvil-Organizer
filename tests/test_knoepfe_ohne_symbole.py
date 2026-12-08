"""Standard-Knöpfe (OK, Abbrechen …) zeigen keine System-Symbole."""

from PySide6.QtWidgets import QApplication, QDialogButtonBox, QProxyStyle, QStyle, QStyleFactory

from anvil.styles.icon_proxy_style import IconProxyStyle

HINT = QStyle.StyleHint.SH_DialogButtonBox_ButtonsHaveIcons


class _SystemMitSymbolen(QProxyStyle):
    # wie KDE/Breeze: Standard-Knöpfe bekommen Symbole
    def styleHint(self, hint, option=None, widget=None, data=None):
        if hint == HINT:
            return 1
        return super().styleHint(hint, option, widget, data)


def test_proxy_schaltet_knopf_symbole_ab():
    _app = QApplication.instance() or QApplication([])  # noqa: F841
    stil = IconProxyStyle(_SystemMitSymbolen(QStyleFactory.create("Fusion")))
    assert stil.styleHint(HINT) == 0


def test_ok_und_abbrechen_ohne_symbol():
    app = QApplication.instance() or QApplication([])
    vorher = app.style().name()
    app.setStyle(IconProxyStyle(_SystemMitSymbolen(QStyleFactory.create("Fusion"))))
    try:
        box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        for knopf in box.buttons():
            assert knopf.icon().isNull(), knopf.text()
        box.deleteLater()
    finally:
        app.setStyle(QStyleFactory.create(vorher) or QStyleFactory.create("Fusion"))
