"""Einstellungen einer Instanz kommen beim Speichern wirklich an."""

from anvil.core.instance_manager import InstanceManager


def _manager(tmp_path):
    (tmp_path / "X").mkdir()
    (tmp_path / "X" / ".anvil.ini").write_text("[General]\ngame_path=/x\n")
    im = InstanceManager.__new__(InstanceManager)
    im._base = tmp_path
    return im


def test_mods_im_spielordner_lassen_wird_gespeichert(tmp_path):
    """Der Haken „Mods im Spielordner lassen“ ging beim Speichern verloren."""
    im = _manager(tmp_path)
    daten = im.load_instance("X")
    daten["keep_mods_deployed"] = True
    im.save_instance("X", daten)
    assert str(im.load_instance("X").get("keep_mods_deployed")).lower() in ("true", "1")
    daten = im.load_instance("X")
    daten["keep_mods_deployed"] = False
    im.save_instance("X", daten)
    assert str(im.load_instance("X").get("keep_mods_deployed")).lower() in ("false", "0")
