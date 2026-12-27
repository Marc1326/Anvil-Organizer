"""Reiter „Voraussetzungen“: installierte Frameworks sind vorhanden, auch ohne Zeile in der Liste."""

from types import SimpleNamespace

from anvil._mainwindow.mod_context_menu import _ModContextMenuMixin
from anvil.core.mod_entry import ModEntry


def _ids(tmp_path, eintraege, plugin):
    fenster = SimpleNamespace(
        _current_instance_path=tmp_path, _current_mod_entries=eintraege, _current_plugin=plugin,
        _category_manager=None, _mod_index=None,
        _conflict_mod_list=lambda: [], _archive_hashes=lambda mods: {},
        instance_manager=SimpleNamespace(load_instance=lambda *_a: {}))
    return _ModContextMenuMixin._mod_detail_args(fenster, "Mod")["installed_nexus_ids"]


def test_installierte_frameworks_zaehlen_als_vorhanden(tmp_path, monkeypatch):
    import anvil._mainwindow.mod_context_menu as mm
    monkeypatch.setattr(mm, "_active_instance_paths", lambda _w: SimpleNamespace(mods=tmp_path))
    fw = lambda name, nr: SimpleNamespace(name=name, nexus_id=nr)  # noqa: E731
    plugin = SimpleNamespace(get_installed_frameworks=lambda: [
        (fw("ArchiveXL", 4198), True), (fw("Codeware", 7780), False), (fw("Eigenes", 0), True)])
    mods = [ModEntry(name="Equipment-EX", nexus_id=6945)]
    assert _ids(tmp_path, mods, plugin) == {6945: "Equipment-EX", 4198: "ArchiveXL"}
    assert _ids(tmp_path, mods, None) == {6945: "Equipment-EX"}
