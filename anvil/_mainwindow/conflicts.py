"""Hauptfenster: Konflikt-Scan."""

from __future__ import annotations

from anvil.core.conflict_scanner import ConflictScanner
from anvil._mainwindow.helpers import _active_instance_paths, _main


class _ConflictsMixin:
    def _conflict_mod_list(self) -> list[dict]:
        """Aktive Mods so aufbereiten, wie der ConflictScanner sie erwartet.

        Der Scanner laesst den letzten Eintrag gewinnen, in der Mod-Liste
        steht die staerkste Mod aber oben — also umdrehen.
        BG3 behaelt seine bisherige Reihenfolge.
        """
        mods_root = _active_instance_paths(self).mods
        all_mods = [
            {"name": e.name, "path": str(mods_root / e.name)}
            for e in _main(self, "_bl_effective", self._current_mod_entries,
                           default=self._current_mod_entries)
            if e.enabled and not e.is_foreign
        ]
        if self._bg3_installer is None:
            all_mods.reverse()
        return all_mods

    def _run_conflict_scan(self) -> dict:
        """Gemeinsamer roher Konflikt-Scan (BG3 + normale Spiele).

        Liefert das rohe ConflictScanner-Ergebnis (``conflicts``/``ignored``)
        oder ``{}`` wenn nichts zu scannen ist.
        """
        if not self._current_mod_entries:
            return {}

        # BG3: use pak_file_lists instead of filesystem scan
        if self._bg3_installer is not None:
            pak_file_lists = self._build_bg3_file_lists()
            all_mods = [
                {"name": e.name, "path": ""}
                for e in self._current_mod_entries
                if e.enabled and not e.is_separator and not e.is_data_override
            ]
            if not all_mods:
                return {}
            return ConflictScanner().scan_conflicts(
                all_mods, self._current_plugin, pak_file_lists=pak_file_lists,
            )

        # Regular games: filesystem-based scan
        if not self._current_instance_path:
            return {}
        all_mods = self._conflict_mod_list()
        if not all_mods:
            return {}
        return ConflictScanner().scan_conflicts(
            all_mods, self._current_plugin, mod_index=self._mod_index,
            archive_hashes=self._archive_hashes(all_mods),
        )

    def _archive_hashes(self, mods: list[dict]) -> dict[str, dict]:
        """Pruefsummen der gepackten Archive, aus dem Index.

        Leer, wenn das Spiel keine liest -- dann kostet der Aufruf
        nichts.
        """
        if self._mod_index is None:
            return {}
        gefunden = {}
        for mod in mods:
            archive = self._mod_index.get_archives(mod["name"])
            if archive:
                gefunden[mod["name"]] = archive
        return gefunden

    def collect_diagnostics_conflicts(self) -> dict:
        """Für den Diagnose-Tab: Datei-Konflikte der aktiven Mods (read-only).

        Liefert {available: bool, conflicts: [{file, mods, winner}, ...]}.
        """
        if not self._current_mod_entries or self._current_plugin is None:
            return {"available": False, "conflicts": []}
        try:
            result = self._run_conflict_scan()
        except Exception:  # noqa: BLE001 — Diagnose darf nie crashen
            return {"available": False, "conflicts": []}
        return {"available": True, "conflicts": result.get("conflicts", []) if result else []}

    def _push_virtual_files(self, scan_result: dict) -> None:
        """Feed the Data tab what the mods would deploy.

        BG3 keeps its own installer view — it is left untouched.
        """
        if self._bg3_installer is not None:
            return
        setter = getattr(self._game_panel, "set_virtual_files", None)
        if callable(setter):
            setter((scan_result or {}).get("file_owners", {}))

    def _compute_conflict_data(self) -> dict:
        """Run ConflictScanner and return per-mod conflict info.

        Returns a dict mapping mod folder name to a conflict info dict:
        ``{"type": "win"|"lose"|"both", "wins": N, "losses": N,
           "win_mods": N, "lose_mods": N}``
        """
        result = self._run_conflict_scan()
        self._push_virtual_files(result)
        if not result:
            return {}

        # Build per-mod conflict counts
        per_mod: dict[str, dict] = {}
        for conflict in result["conflicts"]:
            winner = conflict["winner"]
            for mod_name in conflict["mods"]:
                if mod_name not in per_mod:
                    per_mod[mod_name] = {"wins": 0, "losses": 0, "win_mods": set(), "lose_mods": set()}
                if mod_name == winner:
                    per_mod[mod_name]["wins"] += 1
                    for other in conflict["mods"]:
                        if other != mod_name:
                            per_mod[mod_name]["win_mods"].add(other)
                else:
                    per_mod[mod_name]["losses"] += 1
                    per_mod[mod_name]["lose_mods"].add(winner)

        # Konflikte innerhalb gepackter Archive zaehlen mit. Ohne das
        # blieben die Symbole in der Liste blind, obwohl im Spiel eine
        # Datei die andere ueberschreibt.
        for treffer in result.get("archive_conflicts", []):
            gewinner = treffer["winner"]
            for mod_name in (treffer["mod_a"], treffer["mod_b"]):
                if mod_name not in per_mod:
                    per_mod[mod_name] = {
                        "wins": 0, "losses": 0,
                        "win_mods": set(), "lose_mods": set(),
                    }
                anderer = (
                    treffer["mod_b"] if mod_name == treffer["mod_a"]
                    else treffer["mod_a"]
                )
                if mod_name == gewinner:
                    per_mod[mod_name]["wins"] += treffer["count"]
                    per_mod[mod_name]["win_mods"].add(anderer)
                else:
                    per_mod[mod_name]["losses"] += treffer["count"]
                    per_mod[mod_name]["lose_mods"].add(gewinner)

        # Convert sets to counts and determine type
        result_data: dict[str, dict] = {}
        for mod_name, info in per_mod.items():
            wins = info["wins"]
            losses = info["losses"]
            if wins > 0 and losses > 0:
                ctype = "both"
            elif wins > 0:
                ctype = "win"
            else:
                ctype = "lose"
            result_data[mod_name] = {
                "type": ctype,
                "wins": wins,
                "losses": losses,
                "win_mods": len(info["win_mods"]),
                "lose_mods": len(info["lose_mods"]),
                "win_mods_list": list(info["win_mods"]),
                "lose_mods_list": list(info["lose_mods"]),
            }
        return result_data
