"""Hauptfenster: Reihenfolge-Check des Crash-Helpers.

Sammelt die eingeschalteten Mods des offenen Profils mit dem Inhalt ihrer Archive,
verschiebt Mods auf Wunsch („Richtig sortieren“) und meldet neue Funde in der Glocke --
auch Mods, die sich stören, und beim Installieren eine neue Mod, die sich mit einer eingeschalteten stört.
"""

from __future__ import annotations

import json

from anvil.core.crash import archive, bisect
from anvil.core.crash.order_check import OrderMod
from anvil.core.translator import tr

_SEEN_FILE = "order_seen.json"


class _CrashOrderMixin:
    # ── Daten ─────────────────────────────────────────────────────────

    def _crash_help_order_mods(self) -> list[OrderMod]:
        """Eingeschaltete Mods in Listenreihenfolge (oben = gewinnt), mit Archiv-Inhalt.
        Nexus-Nummer und Dateiart liest die Auswertung im Hintergrund nach."""
        index = getattr(self, "_mod_index", None)
        model = self._mod_list_view.source_model()
        shared = getattr(self, "_shared_forced", set())
        # Platz wie beim Ausrollen: jeder eingeschaltete Eintrag der Liste zählt, auch Trenner
        # und Presets (die stehen nicht in der Anzeige, aber in der modlist.txt)
        slots: dict[str, int] = {}
        for e in getattr(self, "_current_mod_entries", None) or []:
            if e.is_foreign or e.is_direct_install or not (e.enabled or e.name in shared):
                continue
            slots.setdefault(e.name, len(slots))
        out: list[OrderMod] = []
        own_target = False
        slot = 0
        for r in model._rows:
            sub = getattr(r, "is_subseparator", False)
            on = bool(r.enabled or r.folder_name in shared) and not r.is_framework and bool(r.folder_name)
            if r.is_separator or sub:
                if not sub:
                    # Trenner mit eigenem Zielordner: seine Mods landen nicht im Archiv-Ordner
                    # des Spiels (Unter-Trenner gehören zum Block ihres Trenners)
                    own_target = bool(getattr(r, "deploy_path", ""))
                slot += on
                continue
            if not on:
                continue
            pos, slot = slots.get(r.folder_name, slot), slot + 1
            if own_target:
                continue
            archives = index.get_archives(r.folder_name) if index is not None else {}
            out.append(OrderMod(name=r.folder_name, pos=pos, archives=dict(archives or {}),
                                label=r.name or r.folder_name,
                                keeps_names=bool(getattr(r, "keep_file_names", False))))
        return out

    # ── Richtig sortieren ─────────────────────────────────────────────

    def _crash_help_move(self, moves: list[tuple[str, str]]) -> str:
        """Jede Mod direkt über die, gegen die sie gewinnen muss. Vorher eine Sicherung.
        Gibt einen Fehlertext oder "" zurück."""
        if self._current_profile_path is None or self._current_instance_path is None:
            return tr("crash.bisect.err_no_profile")
        played = self._crash_help_played_profile()
        # Gespielt wird das gekoppelte Profil -- hier zu sortieren, käme im Spiel nicht an
        if played is not None and played != self._current_profile_path:
            return tr("crash.switch.err_coupled", profile=played.name)
        if self._crash_help_game_up():
            return tr("crash.bisect.err_running")
        if bisect.load(archive.base_dir(self._current_instance_path)) is not None:
            return tr("crash.switch.err_bisect")
        if not self._mod_list_view.is_priority_order():
            return tr("status.modlist_sort_locked")
        model = self._mod_list_view.source_model()
        rows = {r.folder_name: r for r in model._rows if not r.is_separator and r.folder_name}
        shared = getattr(self, "_shared_forced", set())
        in_default = self._in_default_profile()
        todo, skipped = [], []
        for mod, above in moves:
            if mod not in rows or above not in rows:
                return tr("crash.switch.err_missing", mod=mod if mod not in rows else above)
            if mod in shared and not in_default:
                # geteilte Mods folgen der Reihenfolge in Default -- dort verschieben
                skipped.append(tr("crash.order.err_shared", mod=rows[mod].name or mod))
            elif rows[mod].group_name or (rows[above].group_name and not rows[above].is_group_head):
                # Gruppen zieht man als Block -- einzeln verschoben würde die Gruppe zerfallen
                who = rows[mod] if rows[mod].group_name else rows[above]
                skipped.append(tr("crash.order.err_group", mod=who.name or who.folder_name,
                                  group=who.group_name))
            else:
                todo.append((mod, above))
        if any(self._crash_help_below(model, m, a) for m, a in todo):
            if (err := self._crash_help_backup()):
                return err
            # Ketten (A über B, B über C) brauchen mehrere Durchgänge
            for _round in range(len(todo) + 1):
                late = [(m, a) for m, a in todo if self._crash_help_below(model, m, a)]
                if not late:
                    break
                for mod, above in late:
                    self._crash_help_move_one(model, mod, above)
        return "\n".join(skipped)

    @staticmethod
    def _crash_help_below(model, mod: str, above: str) -> bool:
        rows = {r.folder_name: i for i, r in enumerate(model._rows) if not r.is_separator and r.folder_name}
        return mod in rows and above in rows and rows[mod] > rows[above]

    def _crash_help_move_one(self, model, mod: str, above: str) -> None:
        rows = {r.folder_name: i for i, r in enumerate(model._rows) if not r.is_separator and r.folder_name}
        src, target = rows.get(mod), rows.get(above)
        if src is None or target is None or src < target:
            return
        # wie ein Zug mit der Maus: die Mod wandert unter den Trenner ihres neuen Nachbarn
        source_sep = model._find_parent_separator(src)
        before = model._rows
        if model._move_single_row(src, target) and model._rows is before:
            target_sep = model._find_parent_separator(target)
            if source_sep != target_sep:
                if source_sep:
                    model._adjust_child_count(source_sep, -1)
                if target_sep:
                    model._adjust_child_count(target_sep, +1)

    def _crash_help_separator_of(self, name: str) -> str:
        """Anzeigename des Trenners, unter dem eine Mod steht ("" = keiner)."""
        model = self._mod_list_view.source_model()
        for i, r in enumerate(model._rows):
            if r.folder_name == name and not r.is_separator:
                sep = model._find_parent_separator(i)
                if not sep:
                    return ""
                row = next((x for x in model._rows if x.folder_name == sep), None)
                return (row.name if row is not None and row.name else sep).removesuffix("_separator")
        return ""

    # ── Glocke ────────────────────────────────────────────────────────

    def _crash_help_order_ring(self, result) -> None:
        """Neue Funde (Reihenfolge, zu viel, stören sich) einmal in der Glocke -- nur ohne offenes Fenster.
        Was das Fenster gezeigt hat, gilt als gesehen."""
        if result is None or self._current_instance_path is None:
            return
        strong = [f for f in result.order if f.group in ("order", "too_many", "same_job")]
        path = archive.base_dir(self._current_instance_path) / _SEEN_FILE
        try:
            seen = set(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError, TypeError):
            seen = set()
        new = [f for f in strong if f.key not in seen]
        if not new:
            return
        win = getattr(self, "_crash_help_window", None)
        if win is None or not win.isVisible():
            self._notification_center.add(
                "warning", tr("crash.notify.order_title"),
                tr("crash.notify.order_body", count=len(new)), action=self._crash_help_open_order)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(sorted(seen | {f.key for f in strong})), encoding="utf-8")
        except OSError:
            pass

    # ── Beim Installieren: stört sich die neue Mod mit einer eingeschalteten? ─

    def _crash_help_open_order(self, *_a) -> None:
        """Glocke: Crash-Helper öffnen und gleich die Seite „Reihenfolge“ zeigen."""
        self._on_crash_help()
        win = getattr(self, "_crash_help_window", None)
        if win is not None:
            win.go("order")

    def _crash_overlap_after_install(self, names: list[str]) -> None:
        """Vergleicht neue Mods mit den eingeschalteten (Inhalt aus dem Zwischenspeicher des
        Crash-Helpers) und meldet Treffer in der Glocke. Ohne Zwischenspeicher: nichts.
        Ohne Klick-Ziel: die neue Mod ist noch aus, die Seite „Reihenfolge“ zeigt sie erst, wenn sie an ist."""
        if not names or not self._crash_help_supported():
            return
        try:
            from anvil._mainwindow.helpers import _active_instance_paths
            from anvil.core.crash import overlap, overlap_scan, superseded
            base = archive.base_dir(self._current_instance_path)
            mods_dir = _active_instance_paths(self).mods
            active = [m for m in self._crash_help_order_mods() if m.name not in names]
            touch = overlap_scan.cached(base / overlap_scan.CACHE_FILE, [m.name for m in active])
            if not touch:
                return
            accepted = overlap.load_accepted(base)
            nexus = superseded.load_cache(base / superseded.CACHE_FILE)
            plugin = getattr(self, "_current_plugin", None)
            domain = getattr(plugin, "GameNexusName", "") or getattr(plugin, "GameShortName", "")
            req_file = self._current_instance_path / "nexus_requirements.json"
            # Nexus-Nummer, Übersetzung und Voraussetzungen wie auf der Seite -- sonst wären
            # Zusatz-Dateien derselben Nexus-Mod hier eine Störung und dort nicht
            others = overlap.with_requirements(overlap.with_nexus(
                [overlap.mod_info(mods_dir, m.name, m.pos, m.label) for m in active if m.name in touch], nexus),
                req_file, domain)
            for name in names:
                new = overlap.with_requirements(overlap.with_nexus(
                    [overlap.mod_info(mods_dir, name)], nexus), req_file, domain)[0]
                hits = overlap.against(new, overlap_scan.scan_mod(mods_dir / name), others, touch, accepted)
                if hits:
                    self._notification_center.add(
                        "warning", tr("crash.notify.overlap_title"),
                        tr("crash.notify.overlap_body", mod=name, mods=", ".join(h.shown for h in hits[:5])
                           + (f" … (+{len(hits) - 5})" if len(hits) > 5 else "")))
        except Exception as exc:  # noqa: BLE001 -- die Installation selbst ist fertig
            print(f"[crash-help] Prüfung „Stören sich“ fehlgeschlagen: {exc}", flush=True)
