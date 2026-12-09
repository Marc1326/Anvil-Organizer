"""Rechtsklick „In Profil verschieben“: Profil anklicken verschiebt, darüber
fahren zeigt rechts die Trenner dieses Profils."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import QApplication, QMenu, QStyle

from anvil.core.shared_mods import DEFAULT_PROFILE
from anvil.core.translator import tr
from anvil.styles.icon_proxy_style import NO_SUBMENU_ARROW as NO_ARROW


def _menu_text(name: str) -> str:
    """„&“ in Namen verdoppeln, sonst wird es zum Tastenkürzel."""
    return name.replace("&", "&&")


class ClickableSubmenus(QObject):
    """Klick (oder Enter) auf einen Untermenue-Titel waehlt ihn aus.

    Qt oeffnet bei einem Untermenue nur das Fenster daneben. Hier soll der
    Profilname selbst die Aktion sein -- die Trenner sind nur ein Zusatz.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.chosen = None

    def watch(self, menu: QMenu) -> None:
        menu.installEventFilter(self)

    @staticmethod
    def _activates(menu: QMenu, key) -> bool:
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            return True
        return key == Qt.Key.Key_Space and bool(menu.style().styleHint(
            QStyle.StyleHint.SH_Menu_SpaceActivatesItem, None, menu))

    @staticmethod
    def _action_under(menu: QMenu, pos):
        # Ist die Trennerliste offen, bekommt sie das Loslassen, auch wenn die
        # Maus ueber dem Profilnamen im Menue darunter steht
        while isinstance(menu, QMenu):
            lokal = menu.mapFromGlobal(pos)
            if menu.rect().contains(lokal):
                return menu.actionAt(lokal)
            menu = menu.parent()
        return None

    def eventFilter(self, obj, event):
        if not isinstance(obj, QMenu):
            return False
        act = None
        if event.type() == QEvent.Type.MouseButtonRelease:
            # Wie bei normalen Eintraegen: auch die rechte Taste loest aus
            act = self._action_under(obj, event.globalPosition().toPoint())
        elif event.type() == QEvent.Type.KeyPress and self._activates(obj, event.key()):
            act = obj.activeAction()
        if act is None or act.menu() is None or not act.property(NO_ARROW):
            return False
        self.chosen = act
        # Die ganze Kette schliessen -- exec() des Hauptmenues kehrt zurueck
        offen = QApplication.activePopupWidget()
        while offen is not None:
            offen.close()
            naechstes = QApplication.activePopupWidget()
            if naechstes is offen:
                break
            offen = naechstes
        return True


def add_move_entries(window, menu: QMenu, entries: list, targets: list[str]):
    """Einträge zum Verschieben anhängen.

    Returns:
        (Aktion -> (Zielprofil, Trenner oder None), ClickableSubmenus)
    """
    act_move: dict = {}
    klick = ClickableSubmenus(menu)
    # Ein Trenner nimmt seinen Platz mit -- dann keine Trennerwahl
    mit_trenner = not any(e.is_separator for e in entries)
    offen = window._open_frameworks() if targets and mit_trenner else set()

    def untermenue(eltern, text):
        # Mit festem Elternteil -- ein per addMenu(str) angelegtes Menue
        # raeumt PySide weg, sobald jemand action.menu() abfragt
        unter = QMenu(text, eltern)
        eltern.addMenu(unter)
        return unter

    def ziel_eintrag(eltern, text, ziel):
        trenner = (window._move_separator_targets(ziel, offen)
                   if mit_trenner else [])
        if not trenner:
            act_move[eltern.addAction(text)] = (ziel, None)
            return
        unter = untermenue(eltern, text)
        titel = unter.menuAction()
        titel.setProperty(NO_ARROW, True)
        act_move[titel] = (ziel, None)
        klick.watch(eltern)
        klick.watch(unter)
        for i, (ordner, anzeige) in enumerate(trenner):
            if i:
                unter.addSeparator()
            act_move[unter.addAction(_menu_text(anzeige))] = (ziel, ordner)

    if DEFAULT_PROFILE in targets:
        ziel_eintrag(menu, tr("context.move_to_default"), DEFAULT_PROFILE)
    andere = [z for z in targets if z != DEFAULT_PROFILE]
    if andere:
        move_menu = untermenue(menu, tr("context.move_to_profile"))
        for ziel in andere:
            ziel_eintrag(move_menu, _menu_text(ziel), ziel)
    return act_move, klick
