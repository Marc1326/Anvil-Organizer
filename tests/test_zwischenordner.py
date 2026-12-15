"""Entpacken auf der Platte statt im RAM-/tmp, Aufraeumen nach Fehlern,
Fortschritt grosser Downloads."""

from __future__ import annotations

import errno
import shutil
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest


@pytest.fixture
def basis(tmp_path, monkeypatch):
    from anvil.core import temp_space
    monkeypatch.setattr(temp_space, "resolve_base_dir", lambda: tmp_path / "anvil")
    (tmp_path / "anvil").mkdir()
    return tmp_path / "anvil"


def test_zwischenordner_liegt_im_anvil_ordner(basis):
    from anvil.core.temp_space import make_temp_dir
    d = make_temp_dir("anvil_install_")
    assert d.parent == basis / "cache" / "entpacken"
    assert d.name.startswith("anvil_install_") and d.is_dir()


def test_ohne_anvil_ordner_der_systemordner(tmp_path, monkeypatch):
    import tempfile
    from anvil.core import temp_space
    datei = tmp_path / "keinordner"
    datei.write_text("x")
    monkeypatch.setattr(temp_space, "resolve_base_dir", lambda: datei)
    d = temp_space.make_temp_dir("anvil_install_")
    try:
        assert d.parent == Path(tempfile.gettempdir())
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_entpacken_nutzt_den_zwischenordner(basis, tmp_path):
    import zipfile
    from anvil.core.mod_installer import ModInstaller
    archiv = tmp_path / "mod.zip"
    with zipfile.ZipFile(archiv, "w") as z:
        z.writestr("archive/pc/mod/a.archive", "x")
    inst = ModInstaller(tmp_path / "instanz")
    temp = inst.extract_to_temp(archiv)
    assert temp is not None and temp.parent == basis / "cache" / "entpacken"
    shutil.rmtree(temp)
    ziel = inst.install_from_archive(archiv)
    assert ziel is not None and (ziel / "archive/pc/mod/a.archive").is_file()
    assert list((basis / "cache" / "entpacken").iterdir()) == []


def test_fomod_zusammenbau_raeumt_bei_vollem_platz_auf(basis, tmp_path):
    from anvil.core.fomod_parser import FomodFile, assemble_fomod_files
    quelle = tmp_path / "quelle"
    (quelle / "4k").mkdir(parents=True)
    (quelle / "4k" / "a.archive").write_text("x")
    voll = OSError(errno.ENOSPC, "Auf dem Geraet ist kein Speicherplatz mehr verfuegbar")
    with mock.patch("anvil.core.fomod_parser.shutil.copy2", side_effect=voll):
        with pytest.raises(OSError):
            assemble_fomod_files(quelle, [FomodFile(source="4k", destination="", priority=0,
                                                    is_folder=True)])
    assert list((basis / "cache" / "entpacken").iterdir()) == []


def _fenster():
    from anvil._mainwindow.install import _InstallMixin
    w = SimpleNamespace(_updates_resume=mock.Mock())
    for name in ("_install_archives",):
        setattr(w, name, getattr(_InstallMixin, name).__get__(w))
    return w


def test_abbruch_beim_installieren_hinterlaesst_nichts(basis):
    from anvil.core.temp_space import make_temp_dir
    alt = make_temp_dir("anvil_merge_")          # gehoert nicht zu dieser Installation
    w = _fenster()

    def platzt(*_a, **_k):
        make_temp_dir("anvil_install_")
        make_temp_dir("anvil_fomod_")
        raise OSError(errno.ENOSPC, "voll")

    w._install_archives_now = platzt
    with pytest.raises(OSError):
        w._install_archives([Path("x.zip")])
    assert list((basis / "cache" / "entpacken").iterdir()) == [alt]
    w._updates_resume.assert_called_once()


def test_verschachtelt_wird_erst_am_ende_aufgeraeumt(basis):
    from anvil.core.temp_space import make_temp_dir
    w = _fenster()
    gesehen = []

    def innen(*_a, **_k):
        d = make_temp_dir("anvil_install_")
        w._install_archives_now = lambda *_a, **_k: gesehen.append(d.is_dir())
        w._install_archives([Path("y.zip")])
        gesehen.append(d.is_dir())

    w._install_archives_now = innen
    w._install_archives([Path("x.zip")])
    assert gesehen == [True, True]               # innen nichts weggeraeumt
    assert list((basis / "cache" / "entpacken").iterdir()) == []


def test_reste_vom_letzten_lauf_werden_beim_start_entfernt(basis):
    from anvil.core.temp_space import clean_temp_root, make_temp_dir
    rest = make_temp_dir("anvil_install_")
    (rest / "gross.archive").write_text("x")
    clean_temp_root()
    assert list((basis / "cache" / "entpacken").iterdir()) == []


def test_fremdes_im_ordner_bleibt(basis):
    """Der Basisordner ist frei waehlbar -- was nicht von Anvil ist, bleibt."""
    from anvil.core.temp_space import clean_temp_root, make_temp_dir, remove_entries
    root = basis / "cache" / "entpacken"
    root.mkdir(parents=True)
    (root / "lose.txt").write_text("x")
    (root / "eigener ordner").mkdir()
    (root / "anvil_datei").write_text("x")              # Datei, kein Zwischenordner
    ziel = basis / "wichtig"
    ziel.mkdir()
    (ziel / "a.txt").write_text("x")
    (root / "anvil_verweis").symlink_to(ziel, target_is_directory=True)
    make_temp_dir("anvil_install_")
    clean_temp_root()
    remove_entries([root / "eigener ordner", root / "lose.txt"])
    assert sorted(p.name for p in root.iterdir()) == [
        "anvil_datei", "anvil_verweis", "eigener ordner", "lose.txt"]
    assert (ziel / "a.txt").is_file()


def test_nur_anvil_praefixe():
    from anvil.core.temp_space import make_temp_dir
    with pytest.raises(ValueError):
        make_temp_dir("bg3_mod_")


def test_start_raeumt_erst_nach_der_einzelinstanz_sperre_auf():
    """Sonst loescht ein zweiter Start die Dateien der laufenden Instanz."""
    quelle = Path(__file__).parent.parent / "anvil" / "main.py"
    text = quelle.read_text(encoding="utf-8")
    assert "clean_temp_root()" in text
    assert text.index("single.try_lock()") < text.index("clean_temp_root()")


def test_fortschritt_ueber_zwei_gigabyte(qapp):
    from anvil.core.download_manager import _DownloadWorker
    w = _DownloadWorker("https://example.invalid/x", Path("/nonexistent/x"))
    erhalten = []
    w.progress.connect(lambda r, t: erhalten.append((r, t)))
    w.progress.emit(4_064_067_878, 4_064_067_878)
    assert erhalten == [(4_064_067_878, 4_064_067_878)]
    w.deleteLater()


@pytest.fixture
def qapp():
    # QApplication, nicht QCoreApplication: spaetere Widget-Tests brauchen sie
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def test_weggefallener_basisordner_wird_nicht_angelegt(tmp_path, monkeypatch):
    from anvil.core import temp_space
    weg = tmp_path / "usb" / "anvil"
    monkeypatch.setattr(temp_space, "resolve_base_dir", lambda: weg)
    assert temp_space.temp_root() is None
    assert not weg.exists()


def test_verknuepfter_zwischenordner_wird_nicht_benutzt(basis, tmp_path):
    from anvil.core import temp_space
    fremd = tmp_path / "fremd"
    fremd.mkdir()
    (fremd / "anvil_wichtig").mkdir()
    (basis / "cache").mkdir()
    (basis / "cache" / "entpacken").symlink_to(fremd, target_is_directory=True)
    assert temp_space.temp_root() is None
    temp_space.clean_temp_root()
    assert (fremd / "anvil_wichtig").is_dir()


def test_entpacken_raeumt_bei_fehler_selbst_auf(basis, tmp_path):
    """Auch ausserhalb von _install_archives (Framework-Pruefung) bleibt nichts liegen."""
    import zipfile
    from anvil.core.mod_installer import ModInstaller
    archiv = tmp_path / "mod.zip"
    with zipfile.ZipFile(archiv, "w") as z:
        z.writestr("archive/pc/mod/a.archive", "x")
    inst = ModInstaller(tmp_path / "instanz")
    voll = OSError(errno.ENOSPC, "voll")
    with mock.patch.object(ModInstaller, "_fix_se_plugins_dir", side_effect=voll):
        with pytest.raises(OSError):
            inst.extract_to_temp(archiv)
        assert list((basis / "cache" / "entpacken").iterdir()) == []
        assert inst.install_from_archive(archiv) is None      # meldet selbst
    assert list((basis / "cache" / "entpacken").iterdir()) == []


def test_aufraeumen_bei_fehler_nur_das_eigene(basis):
    from anvil.core.temp_space import cleans_up_on_error, make_temp_dir
    alt = make_temp_dir("anvil_install_")
    behalten = []

    @cleans_up_on_error
    def klappt():
        behalten.append(make_temp_dir("anvil_install_"))

    @cleans_up_on_error
    def platzt():
        make_temp_dir("anvil_install_")
        raise OSError(errno.ENOSPC, "voll")

    klappt()
    with pytest.raises(OSError):
        platzt()
    assert sorted((basis / "cache" / "entpacken").iterdir()) == sorted([alt, *behalten])


@pytest.mark.parametrize("name", ["_try_install_as_framework", "_on_fw_archives_dropped"])
def test_framework_vorfilter_raeumt_bei_fehler_auf(basis, tmp_path, name):
    """Laeuft vor _install_archives -- dessen Aufraeumen greift dort nicht."""
    import zipfile
    from anvil._mainwindow.frameworks import _FrameworksMixin
    archiv = tmp_path / "gross.zip"
    with zipfile.ZipFile(archiv, "w") as z:
        z.writestr("archive/pc/mod/a.archive", "x")
    plugin = mock.Mock(GameFlattenArchive=True, ScriptExtenderDir="")
    plugin.is_framework_mod.side_effect = OSError(errno.ENOSPC, "voll")
    w = SimpleNamespace(_current_plugin=plugin, _current_game_path=tmp_path / "spiel",
                        _current_instance_path=tmp_path / "instanz",
                        _storage_blocked_notice=lambda: False)
    with mock.patch("anvil._mainwindow.frameworks._active_instance_paths",
                    return_value=SimpleNamespace(mods=tmp_path / "instanz" / ".mods")):
        with pytest.raises(OSError):
            arg = archiv if name == "_try_install_as_framework" else [str(archiv)]
            getattr(_FrameworksMixin, name)(w, arg)
    assert plugin.is_framework_mod.called
    assert list((basis / "cache" / "entpacken").iterdir()) == []
