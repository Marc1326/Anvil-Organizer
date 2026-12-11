"""Ersatz-Fenster in Tests: Default ist mit keinem Profil gekoppelt."""

from __future__ import annotations


def ohne_kopplung(w):
    from anvil.mainwindow import MainWindow
    w._coupled_profile = lambda: ""
    w._stored_coupling = lambda: ""
    w._refresh_coupling_ui = lambda: None
    w._coupling_profile_renamed = lambda *_a: None
    w._coupling_profile_deleted = lambda *_a: None
    w._crash_help_profile_renamed = lambda *_a: None   # Absturz-Hilfe: kein Halbieren aktiv
    w._crash_help_profile_deleted = lambda *_a: None
    w._coupling_choices = lambda: []          # kein Profil zum Koppeln
    for name in ("_deploy_profile_name", "_deploy_profile_path", "_default_uncoupled"):
        setattr(w, name, getattr(MainWindow, name).__get__(w))
    return w
