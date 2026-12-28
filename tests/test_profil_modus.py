"""Profil-Modus (core/profile_mode.py)."""

from types import SimpleNamespace

import pytest

from anvil.core import profile_mode as PM


def test_profil_modus_aus_den_schluesseln():
    assert PM.profile_mode({}) == PM.MODE_NORMAL
    assert PM.profile_mode({"separate_profiles": "true"}) == PM.MODE_MULTI
    assert PM.profile_mode({"separate_profiles": "true", "use_main_profile": "false"}) == PM.MODE_SEPARATE
    assert PM.profile_mode({"separate_profiles": "false", "use_main_profile": "true"}) == PM.MODE_NORMAL


def test_profil_modus_schreiben_und_zuruecklesen():
    for mode in PM.MODES:
        assert PM.profile_mode(PM.apply_mode({}, mode)) == mode
    with pytest.raises(ValueError):
        PM.apply_mode({}, "quatsch")


def test_mehrere_profile_nur_ohne_plugins_txt():
    cp = SimpleNamespace(GameModsInSeveralProfiles=True, has_plugins_txt=lambda: False)
    sky = SimpleNamespace(GameModsInSeveralProfiles=True, has_plugins_txt=lambda: True)
    w3 = SimpleNamespace(GameModsInSeveralProfiles=False)
    assert PM.multi_profiles_supported(cp)
    assert not PM.multi_profiles_supported(sky)
    assert not PM.multi_profiles_supported(w3)
    assert not PM.multi_profiles_supported(None)


def test_sicherung_der_profile(tmp_path):
    prof = tmp_path / "p"
    (prof / "Default").mkdir(parents=True)
    (prof / "Default" / "active_mods.json").write_text("[]", encoding="utf-8")
    ziel = PM.backup_profiles(prof, tmp_path / "b", "20261223-100000")
    assert (ziel / "profiles" / "Default" / "active_mods.json").is_file()
