"""Hauptfenster: Default mit einem Profil koppeln.

Bei getrennten Profilen ist Default die Mod-Sammlung und kommt selbst nie
ins Spiel. Mit Kopplung startet ein Klick in Default das gekoppelte Profil:
dessen Mods, Reihenfolge und Spiel-Einstellungen gehen ins Spiel.
"""

from __future__ import annotations

import shutil
from datetime import date
from pathlib import Path

from PySide6.QtWidgets import QInputDialog, QMessageBox

from anvil.core import main_profile, subseparators
from anvil.core.mod_owners import DEFAULT_PROFILE
from anvil.core.translator import tr
from anvil.widgets.toast import Toast
from anvil._mainwindow.helpers import _main, _active_instance_paths

COUPLING_KEY = "default_coupling"


class _CouplingMixin:
    # ── Lesen ────────────────────────────────────────────────────────

    def _coupling_data(self) -> tuple[str, dict]:
        """Instanz, die gerade geladen ist -- beim Spielwechsel zeigt .current
        noch aufs alte Spiel, bis das neue fertig geladen ist."""
        if self._current_instance_path is None:
            return "", {}
        name = self._current_instance_path.name
        return name, (self.instance_manager.load_instance(name) or {})

    def _stored_coupling(self) -> str:
        """Gespeicherte Kopplung, solange das Profil noch da ist."""
        _name, data = self._coupling_data()
        ziel = str(data.get(COUPLING_KEY, "") or "").strip()
        if not ziel or ziel == DEFAULT_PROFILE:
            return ""
        if not (_active_instance_paths(self).profiles / ziel).is_dir():
            return ""
        return ziel

    def _coupled_profile(self) -> str:
        """Das Profil, mit dem Default startet -- nur bei getrennten Profilen.
        Mit Haupt-Profil gibt es keine Kopplung mehr."""
        if not self._separation_on() or _main(self, '_main_on', default=False):
            return ""
        return self._stored_coupling()

    def _deploy_profile_name(self, name: str) -> str:
        """Welches Profil ins Spiel geht, wenn *name* ausgewählt ist."""
        if _main(self, '_main_on', default=False):
            return main_profile.main_profile_name(_active_instance_paths(self).profiles)
        if name == DEFAULT_PROFILE:
            return self._coupled_profile() or name
        return name

    def _deploy_profile_path(self, path: Path | None) -> Path | None:
        if path is None:
            return None
        if _main(self, '_main_on', default=False):
            return main_profile.main_dir(path.parent)
        name = self._deploy_profile_name(path.name)
        return path if name == path.name else path.parent / name

    def _default_uncoupled(self) -> bool:
        """Default ist die Sammlung und mit keinem Profil gekoppelt."""
        return self._default_is_collection() and not self._coupled_profile()

    # ── Schreiben ────────────────────────────────────────────────────

    def _write_coupling(self, ziel: str) -> None:
        name, data = self._coupling_data()
        if not name or not data:
            return
        data[COUPLING_KEY] = ziel
        self.instance_manager.save_instance(name, data)

    def _set_coupling(self, ziel: str) -> bool:
        """Koppeln (*ziel*) oder lösen (leer) -- und gleich wirksam machen.
        False: nicht gekoppelt (Sicherung vor dem Fenster gescheitert)."""
        if ziel == self._coupled_profile():
            return True
        if ziel and self._default_intro(ziel) is False:
            return False
        vorher = self._deploy_profile_path(self._current_profile_path)
        self._write_coupling(ziel)
        print(f"[PROFILE] Default coupled with: {ziel or '-'}", flush=True)
        # Vor dem Ausrollen: ab jetzt gilt die Reihenfolge von Default
        if ziel and self._align_coupled(backup=True) and (
                self._current_profile_path is not None
                and self._current_profile_path.name == ziel):
            # Das Zielprofil ist offen: Liste und Spielordner nachziehen
            self._follow_order_on_disk()
            self._refresh_shared_view()
            self._schedule_redeploy()
        if (self._current_profile_path is not None
                and self._current_profile_path.name == DEFAULT_PROFILE):
            self._apply_deploy_profile(vorher)
        self._refresh_coupling_ui()
        return True

    def _default_intro(self, ziel: str) -> bool | None:
        """Beim ersten Koppeln: wählen, was *ziel* aus Default bekommt. Abbrechen
        koppelt trotzdem, teilt aber nichts -- das Fenster kommt nie wieder."""
        from anvil.core import default_intro, shared_mods
        from anvil.core.mod_list_io import separator_label
        from anvil.core.ui_helpers import _center_on_parent
        from anvil.dialogs.default_intro_dialog import DefaultIntroDialog

        if not self._shared_available():
            return
        profiles_dir = _active_instance_paths(self).profiles
        data = shared_mods.load_shared(profiles_dir)
        if not default_intro.needs_intro(data, ziel):
            return
        order, exclude = self._shared_order(), self._shared_exclude()
        # Fremde Trenner bleiben drin: ihre Mods gehoeren nicht zum Trenner darueber
        order = [n for n in order if n not in exclude or shared_mods.is_separator(n)]
        # Im Fenster keine leeren Trenner anderer Profile -- ein Haken dort taete nichts
        zeigen = [n for i, n in enumerate(order)
                  if not (n in exclude and (i + 1 == len(order)
                                            or shared_mods.is_separator(order[i + 1])))]
        # Der Trenner des Kleiderschranks wird nie geteilt
        kleiderschrank = self._wardrobe_separator()
        # Übersetzungen gehen mit ihrer Haupt-Mod (Abgleich), keine eigene Zeile
        uebersetzungen = set(self._translation_pairs())
        zeigen = [n for n in zeigen if n != kleiderschrank and n not in uebersetzungen]
        labels = {n: separator_label(n) for n in order if shared_mods.is_separator(n)
                  or n.endswith("_subseparator")}
        labels.update({e.name: e.display_name or separator_label(e.name)
                       for e in self._current_mod_entries})
        # Gleichnamige Haupt-Trenner unterscheidbar: „HUD (2)“
        from anvil.core.subseparators import number_duplicates
        haupt = [n for n in zeigen if shared_mods.is_separator(n)]
        labels.update(zip(haupt, number_duplicates([labels.get(n, n) for n in haupt])))
        # „So wie jetzt“ steht immer oben: Enter aendert nichts
        templates = [(tr("default_intro.current"), default_intro.template_on(data, ziel, order, exclude))]
        for profil in self._get_profile_list():
            if profil not in (shared_mods.DEFAULT_PROFILE, ziel):
                templates.append((profil, default_intro.template_on(data, profil, order, exclude)))
        templates.append((tr("default_intro.nothing"), set()))
        an = data.default_on
        aus = set() if an is None else {n for n in order if n not in an and not shared_mods.is_separator(n)
                                        and not subseparators.is_subseparator(n)}
        dlg = DefaultIntroDialog(self, ziel, zeigen, labels, templates, aus)
        _center_on_parent(dlg)
        # „So wie jetzt“ unverändert: nichts neu schreiben (die Hälfte-Regel
        # würde Einträge umbauen)
        if dlg.exec() and not dlg.unchanged():
            if not self._default_intro_backup(profiles_dir, ziel):
                Toast(self, tr("default_intro.backup_failed"))
                return False
            default_intro.apply_choice(data, ziel, order,
                                       default_intro.chosen_with_subseparators(
                                           order, set(self._with_translations(dlg.chosen()))),
                                       exclude, an)
        else:
            data.fresh = [p for p in data.fresh if p != ziel]
        if not shared_mods.save_shared(profiles_dir, data):
            Toast(self, tr("toast.shared_save_failed"))
            return
        # Ist das Profil offen, muss die Liste das neue An/Aus zeigen
        if self._sync_shared_mods():
            self._refresh_shared_view()

    @staticmethod
    def _default_intro_backup(profiles_dir: Path, ziel: str) -> bool:
        """Geteilter Stand und das Zielprofil, je Tag eine Kopie daneben."""
        stamp = date.today().isoformat()
        try:
            for quelle in (profiles_dir / DEFAULT_PROFILE / "shared_mods.json",
                           profiles_dir / ziel / "active_mods.json",
                           profiles_dir / ziel / "modlist.txt"):
                kopie = quelle.with_name(f"{quelle.name}.vor-default-fenster-{ziel}-{stamp}")
                if quelle.is_file() and not kopie.exists():
                    shutil.copy2(quelle, kopie)
        except OSError as exc:
            print(f"[PROFILE] default intro backup failed: {exc}", flush=True)
            return False
        return True

    def _apply_deploy_profile(self, vorher: Path | None) -> None:
        """Default zeigt jetzt auf ein anderes Profil: Spiel-Ordner nachziehen."""
        if self._game_running or self._game_panel.is_game_running():
            print("[PROFILE] game may run — coupling takes effect on next start",
                  flush=True)
        elif self._current_instance_path is not None:
            purge = None
            if self._game_panel.has_deployment():
                purge = self._game_panel.silent_purge()
            neu = self._deploy_profile_path(self._current_profile_path)
            if neu is not None:
                self._swap_profile_settings(vorher, neu, purge=purge)
        self._game_panel.set_instance_path(
            self._current_instance_path,
            profile_name=self._deploy_profile_name(DEFAULT_PROFILE))
        self._sync_separator_deploy_paths()
        self._sync_keep_file_name_mods()
        if (self.keeps_mods_deployed() and not self._default_uncoupled()
                and not (self._game_running or self._game_panel.is_game_running())):
            self._game_panel.silent_deploy()

    def _on_coupling_requested(self, ziel: str) -> None:
        """Rechtsklick an Default: koppeln oder lösen."""
        if ziel and ziel not in self._coupling_choices():
            return
        if self._refuse_while_game_runs(tr("profile.couple_title")):
            return
        self._set_coupling(ziel)

    def _coupling_after_separation(self, war_an: bool) -> None:
        """Trennung umgeschaltet: in Default geht jetzt ein anderes Profil ins Spiel."""
        in_default = (self._current_profile_path is not None
                      and self._current_profile_path.name == DEFAULT_PROFILE)
        if in_default:
            # Auch ohne Kopplung: eben noch draußen war die ganze Sammlung
            # (Trennung an) bzw. gar nichts (Trennung aus)
            ziel = self._stored_coupling()
            vorher = (self._current_profile_path.parent / ziel if war_an and ziel
                      else self._current_profile_path)
            self._apply_deploy_profile(vorher)
        self._refresh_coupling_ui()

    def _coupling_profile_renamed(self, alt: str, neu: str) -> None:
        if str(self._coupling_data()[1].get(COUPLING_KEY, "") or "") == alt:
            self._write_coupling(neu)

    def _coupling_profile_deleted(self, geloescht: str) -> None:
        """Auch für Profile, die außerhalb von Anvil verschwanden: ein neues
        Profil gleichen Namens erbt die Kopplung nicht."""
        if str(self._coupling_data()[1].get(COUPLING_KEY, "") or "") == geloescht:
            self._write_coupling("")

    # ── Oberfläche ───────────────────────────────────────────────────

    def _coupling_choices(self) -> list[str]:
        return [p for p in self._get_profile_list() if p != DEFAULT_PROFILE]

    def _refresh_coupling_ui(self) -> None:
        """Anzeige an Default, Rechtsklick-Menü und Start-Knopf."""
        ziel = self._coupled_profile()
        bar = getattr(self, "_profile_bar", None)
        if bar is not None and hasattr(bar, "set_default_coupling"):
            # Mit Haupt-Profil gibt es nichts zu koppeln
            bar.set_default_coupling(
                ziel, self._coupling_choices()
                if self._separation_on() and not _main(self, '_main_on', default=False) else None)
        if bar is not None and hasattr(bar, "set_default_normal"):
            bar.set_default_normal(bool(_main(self, "_default_normal", default=False)))
        _main(self, '_main_refresh_ui')
        in_default = (self._current_profile_path is not None
                      and self._current_profile_path.name == DEFAULT_PROFILE)
        panel = getattr(self, "_game_panel", None)
        if panel is not None:
            panel.set_start_target(ziel if in_default else "")
        knoepfe = getattr(self, "_body_buttons_schedule", None)
        if knoepfe is not None:
            knoepfe()

    def _choose_coupling(self) -> str:
        """Profil fürs Koppeln auswählen lassen; leer bei Abbruch."""
        wahl = self._coupling_choices()
        if not wahl:
            return ""
        ziel, ok = QInputDialog.getItem(
            self, tr("profile.couple_title"), tr("profile.couple_question"),
            wahl, 0, False)
        return ziel if ok and ziel in wahl else ""

    def _default_launch_blocked(self) -> bool:
        """Start aus der Sammlung: nur mit Kopplung -- sonst fragen."""
        if not self._default_is_collection() or self._coupled_profile():
            return False
        if not self._coupling_choices():
            print("[LAUNCH] Default is the collection, no profile to couple — "
                  "refused", flush=True)
            QMessageBox.information(
                self, tr("game_panel.default_blocked_title"),
                tr("game_panel.default_blocked_text"))
            return True
        antwort = QMessageBox.question(
            self, tr("game_panel.default_blocked_title"),
            tr("game_panel.default_uncoupled_text"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes)
        if antwort != QMessageBox.StandardButton.Yes:
            print("[LAUNCH] Default uncoupled — start cancelled", flush=True)
            return True
        ziel = self._choose_coupling()
        if not ziel:
            return True
        # Gescheitert: nicht als ganze Sammlung starten
        return not self._set_coupling(ziel)
