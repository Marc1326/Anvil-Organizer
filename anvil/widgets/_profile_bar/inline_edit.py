"""Profil-Leiste: Profil direkt in der Leiste anlegen und umbenennen."""

from PySide6.QtWidgets import QPushButton, QLineEdit
from PySide6.QtCore import QTimer, QPoint

from anvil.core.translator import tr
from anvil.core.profile_name import is_valid_profile_name
from anvil.widgets._profile_bar.styles import _inline_input_style, INLINE_INPUT_WIDTH
from anvil.widgets._profile_bar.widgets import _FocusOutLineEdit


class _InlineEditMixin:
    def _start_inline_create(self):
        """Show inline input for new profile name."""
        if self._inline_input is not None:
            return  # Already open

        self._inline_confirmed = False
        self._scroll_before_input = self._scroll_area.horizontalScrollBar().value()

        edit = _FocusOutLineEdit()
        edit.setObjectName("profileInlineInput")
        edit.setPlaceholderText(tr("placeholder.profile_name"))
        edit.setFixedWidth(INLINE_INPUT_WIDTH)
        edit.setStyleSheet(_inline_input_style())

        # Vor dem "+" einfügen
        insert_index = self._tabs_layout.indexOf(self._btn_add)
        self._tabs_layout.insertWidget(insert_index, edit)
        edit.show()  # unsichtbar zählt es im sizeHint nicht mit
        self._update_container_width()

        edit.setFocus()
        edit.returnPressed.connect(lambda: self._finish_inline_create(edit))
        edit.focus_lost.connect(lambda: self._cancel_inline_create(edit))

        self._inline_input = edit
        # Erst im nächsten Zyklus — die QScrollArea kennt ihren Bereich
        # nach insertWidget noch nicht.
        QTimer.singleShot(0, self, lambda: self._reveal_input(edit))

    def _reveal_input(self, edit: QLineEdit) -> None:
        """Leiste schieben, bis das ganze Eingabefeld sichtbar ist.

        ensureWidgetVisible nimmt bei einem QLineEdit nur das Cursor-Rechteck.
        """
        if edit is not self._inline_input and edit is not self._rename_input:
            return  # zwischenzeitlich abgebrochen oder bestätigt

        scrollbar = self._scroll_area.horizontalScrollBar()
        visible = self._scroll_area.viewport().width()
        left = edit.mapTo(self._tabs_widget, QPoint(0, 0)).x()
        right = left + edit.width()

        # Passt das Feld nicht ins Sichtfenster, zählt die linke Kante.
        if edit.width() > visible or left < scrollbar.value():
            scrollbar.setValue(max(scrollbar.minimum(), left))
        elif right > scrollbar.value() + visible:
            scrollbar.setValue(min(scrollbar.maximum(), right - visible))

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

        # Remove input
        edit.setParent(None)
        edit.deleteLater()
        self._inline_input = None
        self._update_container_width()

        # Add new profile tab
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
        self._update_container_width()
        self._restore_scroll()

    def _restore_scroll(self) -> None:
        """Ansicht dorthin zurueckstellen, wo sie vor dem Feld stand."""
        self._scroll_area.horizontalScrollBar().setValue(self._scroll_before_input)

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

        # Hide the tab
        tab_index = self._tabs_layout.indexOf(tab)
        tab.hide()

        # Create input
        edit = _FocusOutLineEdit()
        edit.setObjectName("profileInlineInput")
        edit.setText(old_name)
        edit.setFixedWidth(max(INLINE_INPUT_WIDTH, tab.width()))
        edit.setStyleSheet(_inline_input_style())

        # Insert at the tab's position
        self._tabs_layout.insertWidget(tab_index, edit)
        edit.show()  # unsichtbar zählt es im sizeHint nicht mit
        self._update_container_width()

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

        # If empty or same name, cancel
        if not is_valid_profile_name(new_name) or new_name == old_name:
            self._cancel_inline_rename(edit, tab)
            return

        # Check if name already exists
        existing = [t.text() for t in self._tabs if t != tab]
        if new_name in existing:
            self._cancel_inline_rename(edit, tab)
            return

        self._rename_confirmed = True

        # Remove input
        edit.setParent(None)
        edit.deleteLater()
        self._rename_input = None
        self._rename_tab = None

        # Update tab
        tab.setText(new_name)
        tab.show()

        # Update active profile if needed
        if self._active_profile == old_name:
            self._active_profile = new_name

        self._update_container_width()
        self._scroll_to_tab(tab)  # langer Name: der Tab ist breiter als das Feld

        # Emit signal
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
        self._update_container_width()
