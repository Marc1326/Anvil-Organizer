"""Hauptfenster: Mod-Handy in Cyberpunk einrichten, mitstarten und melden, ob es läuft."""

from __future__ import annotations

from PySide6.QtCore import QEventLoop, QThread, QTimer, Qt, Signal
from PySide6.QtWidgets import QApplication, QMessageBox, QProgressDialog

from anvil.core import phone_helper, phone_setup
from anvil.core.translator import tr
from anvil.widgets.toast import Toast

POLL_MS = 1000
TOAST_MS = 8000
CLEAN_UP_S = 5
# Kürzel aus handy.py; alles andere ist der Text eines unerwarteten Fehlers
REASONS = ("mod_off", "no_proton", "not_started", "no_window", "silent", "died", "niri_config", "busy", "sandbox",
           "not_ready")


class _PhoneSetup(QThread):
    progress = Signal(int, int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.error: str | None = None      # None = abgebrochen, "" = geklappt

    def run(self) -> None:
        try:
            phone_setup.install(self.progress.emit, self.isInterruptionRequested)
            self.error = ""
        except phone_setup.Stopped:
            pass
        except phone_setup.BadDownload:
            self.error = tr("phone.bad_download")
        except Exception as exc:  # Netz, Platte, kaputtes Archiv
            self.error = str(exc) or type(exc).__name__


class _PhoneHelperMixin:
    def _phone_is_game(self) -> bool:
        return getattr(self._current_plugin, "GameShortName", "") == phone_helper.GAME

    def _phone_wants_setup(self, entry) -> bool:
        return (entry is not None and self._phone_is_game() and phone_helper.has_phone(entry.install_path)
                and (not phone_setup.ready()
                     or (phone_helper.direct_possible() and not phone_helper.direct_active())))

    def _phone_runs_direct(self, entry) -> bool:
        return (entry is not None and self._phone_is_game() and phone_helper.has_phone(entry.install_path)
                and phone_helper.direct_allowed())

    def _phone_forbid(self) -> None:
        phone_setup.decline_direct()
        self._phone_say("phone.direct_off")

    def _phone_offer_later(self) -> None:
        """Nach jeder Änderung der Mod-Liste: ist das Mod-Handy neu an, einmal fragen."""
        if self._phone_is_game() and not getattr(self, "_phone_asked", False):
            QTimer.singleShot(0, self._phone_offer)

    def _phone_offer(self) -> None:
        if (getattr(self, "_phone_asked", False) or not self._phone_is_game()
                # mitten in einer Installation nicht dazwischenfragen, die Liste ändert sich danach nochmal
                or self._game_running or QApplication.activeModalWidget() is not None
                or not any(e.enabled and phone_helper.has_phone(e.install_path)
                           for e in self._current_mod_entries)):
            return
        if phone_setup.ask_direct() or not (phone_setup.ready() or phone_setup.declined()):
            self._phone_ask(by_itself=True)

    def _phone_ask(self, by_itself: bool = False) -> None:
        self._phone_asked = True      # von selbst höchstens einmal je Anvil-Start
        try:
            if (phone_setup.ask_direct() if by_itself
                    else phone_helper.direct_possible() and not phone_helper.direct_active()):
                answer = QMessageBox.question(
                    self, tr("phone.setup_title"), tr("phone.direct_text"),
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No)
                if answer == QMessageBox.StandardButton.Yes:
                    phone_setup.allow_direct()
                    self._phone_say("phone.setup_done")
                    return
                phone_setup.decline_direct()
            # sonst bleibt der Weg über Proton
            if phone_setup.downloaded() or (by_itself and phone_setup.declined()):
                return
            answer = QMessageBox.question(
                self, tr("phone.setup_title"), tr("phone.setup_text"),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes)
            if answer == QMessageBox.StandardButton.Yes:
                self._phone_install()
            else:
                phone_setup.decline()
        except OSError as exc:
            print(f"[PHONE] setup: {exc}", flush=True)

    def _phone_install(self) -> None:
        dialog = QProgressDialog(tr("phone.setup_progress"), tr("button.cancel"), 0, 100, self)
        dialog.setWindowTitle(tr("phone.setup_title"))
        dialog.setWindowModality(Qt.WindowModality.ApplicationModal)
        dialog.setMinimumDuration(0)
        dialog.setAutoClose(False)
        dialog.setAutoReset(False)
        worker = _PhoneSetup(self)
        worker.progress.connect(lambda done, total: dialog.setValue(done * 100 // total))
        dialog.canceled.connect(worker.requestInterruption)
        worker.finished.connect(dialog.accept)
        worker.start()
        dialog.exec()
        while not worker.wait(20):  # abgebrochen: weiterzeichnen, bis er wirklich aufhört
            QApplication.processEvents(QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents)
        error = worker.error
        worker.deleteLater()
        dialog.deleteLater()
        if error:
            print(f"[PHONE] setup failed: {error}", flush=True)
            QMessageBox.warning(self, tr("phone.setup_title"), tr("phone.setup_failed", reason=error))
        elif error == "":
            self._phone_say("phone.setup_done")

    def _phone_clean_up(self) -> None:
        """Vor dem Abhängen der Mods: ein liegengebliebenes Handy hielte den Spielordner fest."""
        if self._phone_is_game():
            phone_helper.clean_up(CLEAN_UP_S)

    def _phone_game_started(self) -> None:
        plugin = self._current_plugin
        if not self._phone_is_game() or self._current_game_path is None:
            return
        # REDmod und andere Werkzeuge sind nicht das Spiel
        if self._game_panel.launched_binary not in ("", plugin.GameBinary, plugin.GameLauncher):
            return
        if not phone_setup.ready():
            if phone_helper.has_phone(self._current_game_path) and not phone_setup.declined():
                self._phone_say("phone.not_set_up")
            return
        prefix = plugin.protonPrefix()
        if prefix is None:
            return
        compat = prefix.parent if prefix.name == "pfx" else prefix
        try:
            self._phone_run, self._phone_proc = phone_helper.start(self._current_game_path, compat)
        except OSError as exc:
            self._phone_say("toast.phone_failed", reason=str(exc))
            return
        self._phone_last = ""
        if getattr(self, "_phone_timer", None) is None:
            self._phone_timer = QTimer(self)
            self._phone_timer.setInterval(POLL_MS)
            self._phone_timer.timeout.connect(self._phone_poll)
        self._phone_timer.start()

    def _phone_poll(self) -> None:
        code = self._phone_proc.poll()  # vor dem Lesen, sonst fehlt der letzte Zustand
        now, reason = phone_helper.state(self._phone_run)
        if reason in REASONS:
            reason = tr(f"phone.reason_{reason}")
        if code is not None and now not in phone_helper.DONE:
            # 127 = Programm nicht gefunden
            now, reason = "fehler", tr("phone.reason_no_python" if code == 127 else "toast.phone_no_answer")
        if now == self._phone_last:
            return
        before, self._phone_last = self._phone_last, now
        if now == "laeuft":
            self._phone_say("toast.phone_running")
        elif now == "fehler":
            self._phone_say("toast.phone_lost" if before == "laeuft" else "toast.phone_failed", reason=reason)
        elif now == "ende" and before == "laeuft":
            self._phone_say("toast.phone_ended")
        if now in phone_helper.DONE:
            self._phone_timer.stop()

    def _phone_say(self, key: str, **values) -> None:
        print(f"[PHONE] {key} {values or ''}", flush=True)
        Toast(self, tr(key, **values), duration=TOAST_MS)
