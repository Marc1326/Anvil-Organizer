"""Profil-Karten links (Entwurf A) — Nachfolger der Profil-Leiste.

Übernommen aus Issue #103 (Eingabefeld außerhalb der Leiste): ein neu
eingefügtes Feld muss sichtbar werden, verzögerte Auswahl darf es nicht
wegschieben, ein Neuladen räumt ein offenes Feld weg. Dazu die Karten
selbst: wählen, neu, umbenennen, löschen, sortieren, Anzahl der Mods.
"""
import pytest
from PySide6.QtCore import QEvent, QEventLoop, QPoint, QPointF, Qt, QTimer
from PySide6.QtGui import QFocusEvent, QKeyEvent, QMouseEvent
from PySide6.QtWidgets import QApplication, QMessageBox

from anvil.core.translator import tr
from anvil.widgets.profile_cards import ProfileCards

MANY_PROFILES = ["Default"] + [f"Profile {i:02d}" for i in range(29)]
FEW_PROFILES = ["Default", "Vanilla", "Test"]


def _app() -> QApplication:
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def _close_cards():
    """Jede gezeigte Liste wieder schließen — sie filtert app-weit."""
    made: list[ProfileCards] = []
    _cards.made = made
    yield
    for cards in made:
        cards.close()
        cards.deleteLater()
    _app().processEvents()


def _cards(profiles: list[str], height: int = 400) -> ProfileCards:
    app = _app()
    cards = ProfileCards()
    cards.set_profiles(profiles, active=profiles[0])
    cards.resize(260, height)
    cards.show()
    app.processEvents()
    _cards.made.append(cards)
    return cards


def _settle(milliseconds: int = 250) -> None:
    loop = QEventLoop()
    QTimer.singleShot(milliseconds, loop.quit)
    loop.exec()


def _visible_height(cards: ProfileCards, widget) -> int:
    viewport = cards._scroll_area.viewport()
    top = widget.mapTo(viewport, widget.rect().topLeft()).y()
    bottom = top + widget.height()
    return max(0, min(bottom, viewport.height()) - max(top, 0))


def _key_event(key: Qt.Key, modifier=Qt.KeyboardModifier.NoModifier) -> QKeyEvent:
    return QKeyEvent(QEvent.Type.KeyPress, key, modifier)


# --- Karten ------------------------------------------------------------------

def test_cards_show_name_active_badge_and_count() -> None:
    cards = _cards(FEW_PROFILES)
    counts = {"Default": 41, "Vanilla": 0, "Test": None}
    cards.set_count_provider(counts.get)
    names = [c.text() for c in cards._tabs]
    assert names == FEW_PROFILES
    assert cards._tabs[0].isChecked() and not cards._tabs[1].isChecked()
    assert cards._tabs[0]._badge.isVisible()
    assert not cards._tabs[1]._badge.isVisible()
    assert cards._tabs[0].sub_text() == tr("profile.mods_on", count=41)
    assert cards._tabs[1].sub_text() == tr("profile.no_mods_on")
    assert cards._tabs[2].sub_text() == ""


def test_live_count_of_the_active_profile_wins() -> None:
    cards = _cards(FEW_PROFILES)
    cards.set_count_provider(lambda _name: 3)
    cards.update_active_count(7, 10)
    assert cards._tabs[0].sub_text() == tr("profile.mods_on", count=7)
    assert cards._tabs[1].sub_text() == tr("profile.mods_on", count=3)


def test_click_selects_after_the_double_click_delay() -> None:
    cards = _cards(FEW_PROFILES)
    seen = []
    cards.profile_changed.connect(seen.append)
    cards._tabs[1].clicked.emit()
    assert cards.current_profile() == "Default", "switched before the delay"
    _settle(300)
    assert seen == ["Vanilla"]
    assert cards.current_profile() == "Vanilla"
    assert cards._tabs[1].isChecked() and not cards._tabs[0].isChecked()


def test_a_real_mouse_click_selects_the_card() -> None:
    cards = _cards(FEW_PROFILES)
    card = cards._tabs[2]
    pos = QPointF(card.rect().center())
    for kind in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease):
        _app().sendEvent(card, QMouseEvent(
            kind, pos, card.mapToGlobal(pos), Qt.MouseButton.LeftButton,
            Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))
    _settle(300)
    assert cards.current_profile() == "Test"


def test_new_button_creates_a_profile() -> None:
    cards = _cards(FEW_PROFILES)
    created = []
    cards.profile_create_confirmed.connect(created.append)
    cards._new_btn.click()
    assert cards._inline_input is not None
    cards._inline_input.setText("  Neu 1 ")
    cards._finish_inline_create(cards._inline_input)
    assert created == ["Neu 1"]
    assert [c.text() for c in cards._tabs] == [*FEW_PROFILES, "Neu 1"]
    assert cards.current_profile() == "Neu 1"


def test_duplicate_or_invalid_names_are_rejected() -> None:
    cards = _cards(FEW_PROFILES)
    seen = []
    cards.profile_create_rejected.connect(lambda key, name: seen.append((key, name)))
    cards._start_inline_create()
    cards._inline_input.setText("Vanilla")
    cards._finish_inline_create(cards._inline_input)
    cards._start_inline_create()
    cards._inline_input.setText("a/b")
    cards._finish_inline_create(cards._inline_input)
    assert seen == [("toast.profile_exists", "Vanilla"),
                    ("toast.profile_invalid_name", "a/b")]
    assert [c.text() for c in cards._tabs] == FEW_PROFILES


def test_rename_button_renames_the_active_profile() -> None:
    cards = _cards(FEW_PROFILES)
    cards._select_profile("Vanilla")
    renamed = []
    cards.profile_renamed.connect(lambda old, new: renamed.append((old, new)))
    cards._rename_btn.click()
    edit = cards._rename_input
    assert edit is not None and edit.text() == "Vanilla"
    edit.setText("Vanilla 2")
    cards._finish_inline_rename(edit, cards._rename_tab, "Vanilla")
    assert renamed == [("Vanilla", "Vanilla 2")]
    assert cards.current_profile() == "Vanilla 2"
    assert [c.text() for c in cards._tabs] == ["Default", "Vanilla 2", "Test"]


def test_double_click_renames_too_but_not_default() -> None:
    cards = _cards(FEW_PROFILES)
    cards._tabs[0].double_clicked.emit()
    assert cards._rename_input is None, "Default must not be renamed"
    cards._tabs[2].double_clicked.emit()
    assert cards._rename_input is not None
    assert cards._rename_tab is cards._tabs[2]


def test_default_cannot_be_renamed_or_deleted() -> None:
    cards = _cards(FEW_PROFILES)
    assert not cards._rename_btn.isEnabled()
    assert not cards._delete_btn.isEnabled()
    cards._select_profile("Test")
    assert cards._rename_btn.isEnabled() and cards._delete_btn.isEnabled()


def test_delete_button_asks_first(monkeypatch) -> None:
    cards = _cards(FEW_PROFILES)
    cards._select_profile("Test")
    deleted = []
    cards.profile_delete_requested.connect(deleted.append)
    monkeypatch.setattr(QMessageBox, "question",
                        lambda *_a, **_k: QMessageBox.StandardButton.No)
    cards._delete_btn.click()
    assert deleted == []
    monkeypatch.setattr(QMessageBox, "question",
                        lambda *_a, **_k: QMessageBox.StandardButton.Yes)
    cards._delete_btn.click()
    assert deleted == ["Test"]


def test_the_last_profile_cannot_be_deleted() -> None:
    cards = _cards(["Solo"])
    assert not cards._delete_btn.isEnabled()
    assert not cards._can_delete("Solo")


def test_dragging_reorders_but_default_stays_on_top() -> None:
    cards = _cards(["Default", "A", "B", "C"])
    order = []
    cards.profiles_reordered.connect(order.append)
    # C über A ziehen
    cards._drag_tab = cards._tabs[3]
    target = cards._tabs[1]
    above_a = target.mapToGlobal(QPoint(5, 2))
    cards._finish_drag(above_a)
    assert order[-1] == ["Default", "C", "A", "B"]
    # Ganz nach oben gezogen landet sie trotzdem unter Default
    cards._drag_tab = cards._tabs[2]
    cards._finish_drag(cards._tabs[0].mapToGlobal(QPoint(5, 1)))
    assert order[-1][0] == "Default"
    assert [c.text() for c in cards._tabs] == order[-1]


def _maus(card, kind, pos: QPoint, buttons=Qt.MouseButton.LeftButton):
    _app().sendEvent(card, QMouseEvent(
        kind, QPointF(pos), QPointF(card.mapToGlobal(pos)), Qt.MouseButton.LeftButton,
        buttons, Qt.KeyboardModifier.NoModifier))


def test_a_drag_released_outside_does_not_swallow_the_next_click() -> None:
    cards = _cards(["Default", "A", "B", "C"])
    card = cards._tabs[1]
    _maus(card, QEvent.Type.MouseButtonPress, QPoint(10, 10))
    _settle(250)  # Zieh-Verzögerung
    _maus(card, QEvent.Type.MouseMove, QPoint(10, 150))
    assert cards._drag_active
    _maus(card, QEvent.Type.MouseButtonRelease, QPoint(10, 150), Qt.MouseButton.NoButton)
    assert cards._suppress_click is False
    seen = []
    cards.profile_changed.connect(seen.append)
    target = next(c for c in cards._tabs if c.text() == "C")
    target.clicked.emit()
    _settle(300)
    assert seen == ["C"]


def test_space_selects_a_focused_card() -> None:
    cards = _cards(FEW_PROFILES)
    _app().sendEvent(cards._tabs[2], _key_event(Qt.Key.Key_Space))
    _settle(300)
    assert cards.current_profile() == "Test"


def test_release_after_a_drag_is_not_a_click() -> None:
    cards = _cards(FEW_PROFILES)
    cards._suppress_click = True
    cards._on_tab_clicked("Test")
    assert not cards._click_timer.isActive()
    assert cards._suppress_click is False


# --- das Eingabefeld (Issue #103) --------------------------------------------

def test_inline_input_is_fully_visible_with_many_profiles() -> None:
    cards = _cards(MANY_PROFILES, height=300)
    cards._start_inline_create()
    _settle(50)
    edit = cards._inline_input
    assert edit is not None and edit.isVisible()
    assert _visible_height(cards, edit) == edit.height()


def test_inline_input_is_fully_visible_with_few_profiles() -> None:
    cards = _cards(FEW_PROFILES)
    cards._start_inline_create()
    _settle(50)
    edit = cards._inline_input
    assert _visible_height(cards, edit) == edit.height()


def test_a_pending_card_click_does_not_scroll_the_field_away() -> None:
    cards = _cards(MANY_PROFILES, height=300)
    cards._on_tab_clicked(MANY_PROFILES[1])
    cards._start_inline_create()
    _settle()
    edit = cards._inline_input
    assert _visible_height(cards, edit) == edit.height()


def test_reloading_the_profiles_drops_an_open_field() -> None:
    cards = _cards(MANY_PROFILES)
    cards._start_inline_create()
    edit = cards._inline_input
    cards.set_profiles(MANY_PROFILES, active=MANY_PROFILES[0])
    assert cards._inline_input is None
    assert edit.parent() is None, "the old field is still hanging in the list"
    cards._start_inline_create()
    assert cards._inline_input is not None, '"Neu" stopped working'


def test_rename_field_is_fully_visible_on_a_far_out_card() -> None:
    cards = _cards(MANY_PROFILES, height=300)
    cards._start_inline_rename(cards._tabs[25])
    _settle(50)
    edit = cards._rename_input
    assert _visible_height(cards, edit) == edit.height()


def test_cancelling_puts_the_view_back_where_it_was() -> None:
    cards = _cards(MANY_PROFILES, height=300)
    scrollbar = cards._scroll_area.verticalScrollBar()
    scrollbar.setValue(200)
    cards._start_inline_create()
    _settle(50)
    assert scrollbar.value() != 200, "the reveal should have moved the view"
    cards._cancel_inline_create(cards._inline_input)
    assert scrollbar.value() == 200


def test_switching_windows_keeps_the_half_typed_name() -> None:
    cards = _cards(MANY_PROFILES)
    cards._start_inline_create()
    cards._inline_input.setText("halb getippt")
    cards._inline_input.focusOutEvent(
        QFocusEvent(QEvent.Type.FocusOut, Qt.FocusReason.ActiveWindowFocusReason))
    assert cards._inline_input is not None, "the field was dropped"
    assert cards._inline_input.text() == "halb getippt"


def test_clicking_elsewhere_still_closes_the_field() -> None:
    cards = _cards(MANY_PROFILES)
    cards._start_inline_create()
    cards._inline_input.focusOutEvent(
        QFocusEvent(QEvent.Type.FocusOut, Qt.FocusReason.MouseFocusReason))
    assert cards._inline_input is None


# --- Pos1 / Ende -------------------------------------------------------------

def test_end_and_home_jump_through_the_list() -> None:
    cards = _cards(MANY_PROFILES, height=300)
    scrollbar = cards._scroll_area.verticalScrollBar()
    assert cards.eventFilter(cards._tabs[0], _key_event(Qt.Key.Key_End)) is True
    assert scrollbar.value() == scrollbar.maximum() > 0
    assert cards.eventFilter(
        cards._tabs[0],
        _key_event(Qt.Key.Key_Home, Qt.KeyboardModifier.KeypadModifier)) is True
    assert scrollbar.value() == scrollbar.minimum()


def test_scroll_keys_are_left_alone_while_typing_or_with_modifiers() -> None:
    cards = _cards(MANY_PROFILES, height=300)
    assert cards.eventFilter(
        cards._tabs[0],
        _key_event(Qt.Key.Key_End, Qt.KeyboardModifier.ControlModifier)) is False
    cards._start_inline_create()
    assert cards.eventFilter(cards._tabs[0], _key_event(Qt.Key.Key_Home)) is False


def _press_through_window(field) -> None:
    """Klick, wie er wirklich ankommt: erst beim Fenster (QWindow), dann beim Feld."""
    from PySide6.QtTest import QTest
    window = field.window().windowHandle()
    pos = field.mapTo(field.window(), QPoint(5, 5))
    QTest.mouseClick(window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, pos)
    _app().processEvents()


def test_click_into_the_new_field_keeps_it_open() -> None:
    cards = _cards(FEW_PROFILES)
    cards._start_inline_create()
    _app().processEvents()
    edit = cards._inline_input
    _press_through_window(edit)
    assert cards._inline_input is edit


def test_click_into_the_rename_field_keeps_it_open() -> None:
    cards = _cards(FEW_PROFILES)
    cards._start_inline_rename(cards._tabs[1])
    _app().processEvents()
    edit = cards._rename_input
    _press_through_window(edit)
    assert cards._rename_input is edit


def test_click_beside_the_field_still_closes_it() -> None:
    cards = _cards(FEW_PROFILES)
    cards._start_inline_create()
    _app().processEvents()
    _press_through_window(cards._tabs[0])
    assert cards._inline_input is None


def test_right_click_into_the_field_keeps_it_open() -> None:
    from PySide6.QtTest import QTest
    cards = _cards(FEW_PROFILES)
    cards._start_inline_create()
    _app().processEvents()
    edit = cards._inline_input
    pos = edit.mapTo(edit.window(), QPoint(5, 5))
    QTest.mouseClick(edit.window().windowHandle(), Qt.MouseButton.RightButton,
                     Qt.KeyboardModifier.NoModifier, pos)
    _app().processEvents()
    assert cards._inline_input is edit
    # Das eigene Menü nimmt den Fokus: das Feld bleibt
    edit.focusOutEvent(QFocusEvent(QEvent.Type.FocusOut, Qt.FocusReason.PopupFocusReason))
    assert cards._inline_input is edit


def test_click_in_the_fields_menu_keeps_it_open() -> None:
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QMenu
    cards = _cards(FEW_PROFILES)
    cards._start_inline_create()
    _app().processEvents()
    edit = cards._inline_input
    menu = QMenu(edit)
    menu.addAction("Alles auswählen")
    menu.popup(edit.mapToGlobal(QPoint(5, 5)))
    _app().processEvents()
    ziel = menu.actionGeometry(menu.actions()[0]).center()
    QTest.mouseClick(menu.windowHandle(), Qt.MouseButton.LeftButton,
                     Qt.KeyboardModifier.NoModifier, ziel)
    _app().processEvents()
    menu.close()
    assert cards._inline_input is edit


def test_escape_cancels_the_field() -> None:
    from PySide6.QtTest import QTest
    cards = _cards(FEW_PROFILES)
    cards._start_inline_create()
    _app().processEvents()
    QTest.keyClick(cards._inline_input, Qt.Key.Key_Escape)
    _app().processEvents()
    assert cards._inline_input is None
    cards._start_inline_rename(cards._tabs[1])
    _app().processEvents()
    QTest.keyClick(cards._rename_input, Qt.Key.Key_Escape)
    _app().processEvents()
    assert cards._rename_input is None
    assert cards._tabs[1].isVisible()


def test_escape_cancels_only_once() -> None:
    from PySide6.QtTest import QTest
    cards = _cards(FEW_PROFILES)
    cards._start_inline_create()
    _app().processEvents()
    aufrufe = []
    alt = cards._restore_scroll
    cards._restore_scroll = lambda: (aufrufe.append(1), alt())
    QTest.keyClick(cards._inline_input, Qt.Key.Key_Escape)
    _app().processEvents()
    assert aufrufe == [1]


def test_escape_cancels_the_rename_only_once() -> None:
    from PySide6.QtTest import QTest
    cards = _cards(FEW_PROFILES)
    tab = cards._tabs[1]
    cards._start_inline_rename(tab)
    _app().processEvents()
    aufrufe = []
    alt = tab.show
    tab.show = lambda: (aufrufe.append(1), alt())
    QTest.keyClick(cards._rename_input, Qt.Key.Key_Escape)
    _app().processEvents()
    assert aufrufe == [1]
