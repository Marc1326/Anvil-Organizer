"""Hauptfenster: Crash-Helper meldet „kein Mod-Skript läuft“ (redscript gescheitert)."""

from __future__ import annotations

from anvil.core.crash import scripts
from anvil.core.crash.analysis import played_profile
from anvil.core.translator import tr
from anvil.widgets.toast import Toast

TOAST_MS = 8000


class _CrashScriptsMixin:
    def _crash_help_scripts_ring(self, fail, session) -> None:
        """Rot in der Glocke und kurz eingeblendet -- nach jedem solchen Spiel, auch wenn es
        davor schon so war: dann läuft ja immer noch kein Skript."""
        from anvil.dialogs.crash_help_window import t
        why = " ".join(t(r) for r in scripts.reasons(fail, played_profile(session)))
        body = tr("crash.notify.scripts_body", mods=scripts.names(fail.culprits))
        self._notification_center.add("error", tr("crash.notify.scripts_title"),
                                      f"{body} {why}" if why else body, action=self._on_crash_help)
        toast = Toast(self, tr("crash.notify.scripts_toast"), duration=TOAST_MS, clickable=True)
        toast.clicked.connect(self._on_crash_help)
