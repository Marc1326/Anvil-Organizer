"""Profil-Karten: Profil direkt in der Liste anlegen und umbenennen."""

from PySide6.QtWidgets import QPushButton, QLineEdit
from PySide6.QtCore import QPoint, QTimer

from anvil.core.translator import tr
from anvil.core.profile_name import is_valid_profile_name
from anvil.widgets._profile_cards.widgets import _FocusOutLineEdit


class _InlineEditMixin:
    def _start_inline_create(self):
        """Show inline input for new profile name."""
        if self._inline_input is not None:
            return  # Already open

        self._inline_confirmed = False
        self._scroll_before_input = self._scroll_area.verticalScrollBar().value()

        edit = _FocusOutLineEdit()
        edit.setObjectName("profileInlineInput")
        edit.setPlaceholderText(tr("placeholder.profile_name"))

        # Unter der letzten Karte einfügen
        insert_index = self._tabs_layout.indexOf(self._btn_add)
        self._tabs_layout.insertWidget(insert_index, edit)
        edit.show()

        edit.setFocus()
        edit.returnPressed.connect(lambda: self._finish_inline_create(edit))
        edit.focus_lost.connect(lambda: self._cancel_inline_create(edit))

        self._inline_input = edit
        # Erst im nächsten Zyklus — die QScrollArea kennt ihren Bereich
        # nach insertWidget noch nicht.
        QTimer.singleShot(0, self, lambda: self._reveal_input(edit))

    def _reveal_input(self, edit: QLineEdit) -> None:
        """Liste schieben, bis das ganze Eingabefeld sichtbar ist.

        ensureWidgetVisible nimmt bei einem QLineEdit nur das Cursor-Rechteck.
        """
        if edit is not self._inline_input and edit is not self._rename_input:
            return  # zwischenzeitlich abgebrochen oder bestätigt
        scrollbar = self._scroll_area.verticalScrollBar()
        visible = self._scroll_area.viewport().height()
        top = edit.mapTo(self._tabs_widget, QPoint(0, 0)).y()
        bottom = top + edit.height()
        if edit.height() > visible or top < scrollbar.value():
            scrollbar.setValue(max(scrollbar.minimum(), top))
        elif bottom > scrollbar.value() + visible:
            scrollbar.setValue(min(scrollbar.maximum(), bottom - visible))

    def _finish_inline_create(self, edit: QLineEdit):
        """Handle Enter press - create the profile."""
        name = edit.text().strip()
        if not is_valid_profile_name(name):
            # Tell the user why nothing happened instead of just
            # dropping the input silently.
            self.profile_create_rejected.emit("toast.profile_invalid_name", name)
            self._cancel_inline_create(edit)
            return

        current_profiles = [tab.text() for tab in self._tabs]
        if name in current_profiles:
            self.profile_create_rejected.emit("toast.profile_exists", name)
            self._cancel_inline_create(edit)
            return

        self._inline_confirmed = True

        edit.setParent(None)
        edit.deleteLater()
        self._inline_input = None

        current_profiles.append(name)
        self.set_profiles(current_profiles, active=name)
        self.profile_create_confirmed.emit(name)

    def _cancel_inline_create(self, edit: QLineEdit):
        """Handle Escape or focus loss - cancel creation."""
        if self._inline_confirmed:
            return  # Already confirmed via Enter

        if self._inline_input is None:
            return  # Already cleaned up

        # Erst austragen: setParent(None) löst noch ein FocusOut aus
        self._inline_input = None
        edit.setParent(None)
        edit.deleteLater()
        self._restore_scroll()

    def _restore_scroll(self) -> None:
        """Ansicht dorthin zurueckstellen, wo sie vor dem Feld stand."""
        self._scroll_area.verticalScrollBar().setValue(self._scroll_before_input)

    def _start_inline_rename(self, tab: QPushButton):
        """Show inline input for renaming a profile."""
        if tab.text() == "Default" and not self._default_normal:
            return  # Default-Profil nicht umbenennen
        if self._rename_input is not None:
            return  # Already renaming

        # Cancel pending click (double-click should not switch profile)
        self._click_timer.stop()
        self._pending_click_profile = None

        self._rename_confirmed = False
        old_name = tab.text()

        tab_index = self._tabs_layout.indexOf(tab)
        tab.hide()

        edit = _FocusOutLineEdit()
        edit.setObjectName("profileInlineInput")
        edit.setText(old_name)

        self._tabs_layout.insertWidget(tab_index, edit)
        edit.show()

        edit.setFocus()
        edit.selectAll()
        edit.returnPressed.connect(lambda: self._finish_inline_rename(edit, tab, old_name))
        edit.focus_lost.connect(lambda: self._cancel_inline_rename(edit, tab))

        self._rename_input = edit
        self._rename_tab = tab
        QTimer.singleShot(0, self, lambda: self._reveal_input(edit))

    def _finish_inline_rename(self, edit: QLineEdit, tab: QPushButton, old_name: str):
        """Handle Enter press - rename the profile."""
        new_name = edit.text().strip()

        if not is_valid_profile_name(new_name) or new_name == old_name:
            self._cancel_inline_rename(edit, tab)
            return

        existing = [t.text() for t in self._tabs if t != tab]
        if new_name in existing:
            self._cancel_inline_rename(edit, tab)
            return

        self._rename_confirmed = True

        edit.setParent(None)
        edit.deleteLater()
        self._rename_input = None
        self._rename_tab = None

        tab.setText(new_name)
        tab.show()

        if self._active_profile == old_name:
            self._active_profile = new_name

        self._scroll_to_tab(tab)
        self._update_action_buttons()
        self.profile_renamed.emit(old_name, new_name)

    def _cancel_inline_rename(self, edit: QLineEdit, tab: QPushButton):
        """Handle Escape or focus loss - cancel rename."""
        if self._rename_confirmed:
            return  # Already confirmed via Enter

        if self._rename_input is None:
            return  # Already cleaned up

        self._rename_input = None
        edit.setParent(None)
        edit.deleteLater()
        tab.show()
        self._rename_tab = None
