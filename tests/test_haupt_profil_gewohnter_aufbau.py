"""Haupt-Profil im gewohnten Aufbau (Dunkel/Hell): Reiter statt Karten."""

from unittest import mock

from PySide6.QtWidgets import QApplication

from anvil.core.translator import tr
from anvil.widgets import profile_bar as PB

from anvil.widgets.profile_bar import ProfileBar


def _app() -> QApplication:
    return QApplication.instance() or QApplication([])


def _leiste():
    _app()
    bar = ProfileBar()
    bar.set_profiles(["Default", "Gameplay", "Kleiderschrank"], active="Default")
    bar._select_profile("Default", animate=False)
    return bar


def _tab(bar, name):
    return next(t for t in bar._tabs if t.text() == name)


def test_punkt_zeigt_was_ins_spiel_geht_name_bleibt_echt():
    bar = _leiste()
    bar.set_main_available(True)
    bar.set_game_profiles(["Default", "Gameplay"])
    from PySide6.QtWidgets import QPushButton
    assert QPushButton.text(_tab(bar, "Gameplay")).startswith("● ")
    assert _tab(bar, "Gameplay").text() == "Gameplay"
    assert not QPushButton.text(_tab(bar, "Kleiderschrank")).startswith("●")
    bar.set_main_available(False)
    assert not QPushButton.text(_tab(bar, "Gameplay")).startswith("●")
    bar.deleteLater()


def test_kleiderschrank_reiter_versteckt():
    bar = _leiste()
    bar.set_hidden_profiles({"Kleiderschrank"})
    assert _tab(bar, "Kleiderschrank").isHidden()
    bar.set_profiles(["Default", "Gameplay", "Kleiderschrank"], active="Default")
    assert _tab(bar, "Kleiderschrank").isHidden()     # auch nach dem Neubau der Reiter
    bar.deleteLater()


def _menue_waehlen(bar, name, text):
    """Rechtsklick auf den Reiter, Eintrag *text* wählen (ohne echtes Menü)."""
    class _Aktion:
        def __init__(self, t):
            self._t, self._an = t, False

        def text(self):
            return self._t

        def setCheckable(self, _a):
            pass

        def setChecked(self, an):
            self._an = an

        def isChecked(self):
            return self._an

        def setToolTip(self, _t):
            pass

    class _Menue:
        def __init__(self, *_a):
            self.aktionen = []

        def addAction(self, t):
            self.aktionen.append(_Aktion(t))
            return self.aktionen[-1]

        def addSeparator(self):
            pass

        def setToolTipsVisible(self, _an):
            pass

        def exec(self, *_a):
            gewaehlt = next(a for a in self.aktionen if a.text() == text)
            if gewaehlt.text() == tr("main_profile.in_game"):
                gewaehlt.setChecked(not gewaehlt.isChecked())   # Klick schaltet um
            return gewaehlt

        def deleteLater(self):
            pass

    with mock.patch.object(PB, "QMenu", _Menue):
        bar._show_tab_context_menu(_tab(bar, name), _tab(bar, name).rect().center())


def test_rechtsklick_im_spiel_und_ansehen():
    bar = _leiste()
    bar.set_main_available(True)
    bar.set_game_profiles(["Default"])
    an, ansehen = [], []
    bar.game_profile_toggled.connect(lambda n, a: an.append((n, a)))
    bar.main_view_requested.connect(lambda: ansehen.append(True))
    _menue_waehlen(bar, "Gameplay", tr("main_profile.in_game"))
    assert an == [("Gameplay", True)]
    _menue_waehlen(bar, "Gameplay", tr("main_profile.view"))
    assert ansehen == [True]
    bar.deleteLater()


def test_ohne_haupt_profil_bleibt_das_alte_menue():
    bar = _leiste()
    geloescht = []
    bar.profile_delete_requested.connect(geloescht.append)
    _menue_waehlen(bar, "Gameplay", tr("context.delete_profile"))
    assert geloescht == ["Gameplay"]
    bar.deleteLater()


def test_haupt_profil_ansehen_waehlt_keinen_reiter_klick_kehrt_zurueck():
    bar = _leiste()
    bar.set_main_available(True)
    bar.set_main_selected(True)
    assert not any(t.isChecked() for t in bar._tabs)
    gewechselt = []
    bar.profile_changed.connect(gewechselt.append)
    bar._on_tab_clicked("Default")          # derselbe Reiter: zurück ins Profil
    bar._click_timer.stop()
    bar._on_click_timer_timeout()
    assert gewechselt == ["Default"]
    assert _tab(bar, "Default").isChecked() and not bar.main_selected()
    bar.deleteLater()


def test_neue_reiter_im_haupt_profil_bleiben_ungewaehlt():
    bar = _leiste()
    bar.set_main_available(True)
    bar.set_main_selected(True)
    bar.set_profiles(["Default", "Gameplay"], active="Default")   # z. B. nach Löschen
    bar._select_profile("Default", animate=False, keep_main=True)  # wie die verzögerte Wahl
    assert bar.main_selected()
    assert not any(t.isChecked() for t in bar._tabs)
    bar.deleteLater()


def test_versteckter_reiter_wird_kein_eigenes_fenster():
    bar = _leiste()
    bar.set_hidden_profiles({"Kleiderschrank"})
    bar.set_profiles(["Default", "Gameplay", "Kleiderschrank"], active="Default")
    assert not any(t.isWindow() for t in bar._tabs)
    bar.deleteLater()


def test_kopplungs_tipp_bleibt_ohne_haupt_profil():
    bar = _leiste()
    bar.set_default_coupling("Gameplay", ["Gameplay"])
    tipp = _tab(bar, "Default").toolTip()
    assert tipp
    bar.set_main_available(False)
    assert _tab(bar, "Default").toolTip() == tipp
    bar.deleteLater()


def test_umbenennen_reiter_bleibt_hinter_dem_feld():
    bar = _leiste()
    tab = _tab(bar, "Gameplay")
    tab.hide()
    bar._rename_tab = tab
    bar.set_hidden_profiles({"Kleiderschrank"})
    assert tab.isHidden()
    bar._rename_tab = None
    bar.deleteLater()


def test_ziehen_und_designwechsel_waehlen_im_haupt_profil_keinen_reiter():
    from anvil.widgets._profile_bar.styles import _tab_style_normal
    bar = _leiste()
    bar.set_main_available(True)
    bar.set_main_selected(True)
    bar.apply_theme_metrics()
    assert _tab(bar, "Default").styleSheet() == _tab_style_normal()
    bar._drag_tab = _tab(bar, "Default")
    bar._reset_drag_state()
    assert _tab(bar, "Default").styleSheet() == _tab_style_normal()
    bar.deleteLater()
