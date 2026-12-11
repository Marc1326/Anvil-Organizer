"""Nexus-Collections: eine Mod ohne Rueckfragen installieren und einsortieren.

Wie die normale Installation, nur ohne Namensdialog: der Name kommt aus der
Collection, die FOMOD-Auswahl vom Autor. Nur wenn die Auswahl nicht mehr
passt, oeffnet sich der FOMOD-Assistent.
"""

from __future__ import annotations

import configparser
import shutil
from pathlib import Path

from PySide6.QtWidgets import QDialog

from anvil.core.collection_plan import fomod_prefill, fomod_selection
from anvil.core.fomod_parser import (
    assemble_fomod_files,
    collect_fomod_files,
    detect_fomod,
    detect_fomod_script,
    parse_fomod,
    save_fomod_choices,
)
from anvil.core.mod_installer import ModInstaller
from anvil.core.mod_list_io import read_active_mods, write_active_mods
from anvil.core.mod_metadata import write_meta_ini
from anvil.core.temp_space import remove_entries, temp_entries
from anvil.core.translator import tr
from anvil.core.ui_helpers import _center_on_parent
from anvil._mainwindow.helpers import _active_instance_paths, _read_order, _write_order


def _dl_meta(archive: Path) -> dict[str, str]:
    meta = Path(str(archive) + ".meta")
    if not meta.is_file():
        return {}
    cp = configparser.ConfigParser(interpolation=None)
    try:
        cp.read(str(meta), encoding="utf-8")
    except (configparser.Error, OSError):
        return {}
    return dict(cp["General"]) if cp.has_section("General") else {}


class _CollectionInstallMixin:

    def _collection_installer(self) -> ModInstaller:
        plugin = self._current_plugin
        return ModInstaller(
            self._current_instance_path,
            flatten=getattr(plugin, "GameFlattenArchive", True) if plugin else True,
            script_extender_dir=getattr(plugin, "ScriptExtenderDir", "") if plugin else "",
            mods_path=_active_instance_paths(self).mods,
        )

    def _collection_install_archive(self, archive: Path, mod, collection_name: str
                                    ) -> tuple[str | None, str]:
        """Installiert *archive*. Rueckgabe: (Ordner, Grund).

        Ordner "" heisst: erledigt, aber ohne eigenen Ordner in der Liste
        (Framework, Preset). None: nicht installiert, Grund steht daneben.
        """
        vorher = temp_entries()
        try:
            return self._collection_install_now(archive, mod, collection_name)
        finally:
            remove_entries(temp_entries() - vorher)

    def _collection_install_now(self, archive: Path, mod, collection_name: str
                                ) -> tuple[str | None, str]:
        installer = self._collection_installer()
        temp_dir = installer.extract_to_temp(archive)
        if temp_dir is None:
            return None, tr("collections.reason_extract")
        try:
            # Wie die anderen neuen Mods einer Collection: bleibt aus
            if self._install_presets_from(temp_dir, archive, enable=False):
                return "", ""
            plugin = self._current_plugin
            if plugin is not None:
                dateien = [str(f.relative_to(temp_dir)) for f in temp_dir.rglob("*")
                           if f.is_file()]
                fw = plugin.is_framework_mod(dateien)
                if fw is not None:
                    spiel = self._current_game_path
                    if not spiel:
                        return None, tr("collections.reason_no_game")
                    if any(f.name == fw.name and da
                           for f, da in plugin.get_installed_frameworks()):
                        # Schon da (im Spiel oder als Mod-Ordner): deine Fassung bleibt
                        return "", ""
                    ergebnis = installer.install_framework(temp_dir, fw, spiel,
                                                           archive_path=archive,
                                                           store_root=self._fw_store_root())
                    if not ergebnis:
                        return None, tr("collections.reason_install")
                    self._after_framework_install(fw, ergebnis, False)
                    self._auto_install_companion_frameworks(ergebnis["name"], spiel, [])
                    return "", ""

            fomod_daten = None
            xml = detect_fomod(temp_dir)
            if xml is None and detect_fomod_script(temp_dir) is not None:
                # Installer mit Skript kann Anvil nicht ausfuehren
                return None, tr("collections.reason_script")
            if xml is not None:
                config = parse_fomod(xml)
                if config is not None and config.install_steps:
                    wahl = fomod_selection(config, mod.choices) if mod.choices else None
                    if wahl is None:
                        wahl = self._collection_ask_fomod(config, temp_dir, mod.choices)
                        if wahl is None:
                            return None, tr("collections.reason_fomod_cancel")
                    auswahl, plugins, flags = wahl
                    neu = assemble_fomod_files(temp_dir,
                                               collect_fomod_files(config, plugins, flags))
                    if neu is None:
                        return None, tr("collections.reason_install")
                    shutil.rmtree(temp_dir, ignore_errors=True)
                    temp_dir = neu
                    fomod_daten = (config, auswahl, flags)
                elif config is not None and config.required_files:
                    neu = assemble_fomod_files(temp_dir, config.required_files)
                    if neu is None:
                        return None, tr("collections.reason_install")
                    shutil.rmtree(temp_dir, ignore_errors=True)
                    temp_dir = neu

            name = ModInstaller._sanitize_name(mod.name)
            if name.casefold().endswith("_separator"):     # sonst waere die Mod ein Trenner
                name = name[:-len("_separator")] + " separator"
            elif name.casefold().endswith("_subseparator"):
                name = name[:-len("_subseparator")] + " subseparator"
            name = installer._unique_name(name)
            mod_path = installer.install_from_extracted(temp_dir, name)
            if not mod_path:
                return None, tr("collections.reason_install")
            if fomod_daten is not None:
                save_fomod_choices(mod_path, *fomod_daten)
            self._collection_write_meta(mod_path, archive, mod, collection_name)
            if archive.parent == _active_instance_paths(self).downloads:
                self._write_install_meta(archive, mod_path.name)
                self._collection_hide_download(archive)
            self._updates_mark_touched([mod_path.name])
            return mod_path.name, ""
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    def _collection_ask_fomod(self, config, temp_dir: Path, choices: list):
        """Die Auswahl des Autors passt nicht mehr: der Nutzer waehlt selbst.

        Was davon noch passt, ist vorausgewaehlt.
        """
        from anvil.dialogs.fomod_dialog import FomodDialog
        dlg = FomodDialog(config, temp_dir, parent=self,
                          previous_choices=fomod_prefill(config, choices or []) or None)
        _center_on_parent(dlg)
        try:
            if dlg.exec() != QDialog.DialogCode.Accepted:
                return None
            return dlg.step_selections(), dlg.selected_plugins(), dlg.flags()
        finally:
            dlg.deleteLater()

    def _collection_hide_download(self, archive: Path) -> None:
        """Wie bei der normalen Installation: auf Wunsch im Download-Reiter ausblenden."""
        if not self._settings().value("Interface/hide_downloads_after_install", False, type=bool):
            return
        meta = Path(str(archive) + ".meta")
        cp = configparser.ConfigParser(interpolation=None)
        cp.optionxform = str
        try:
            if meta.is_file():
                cp.read(str(meta), encoding="utf-8")
            if not cp.has_section("General"):
                cp.add_section("General")
            cp.set("General", "removed", "true")
            with open(meta, "w", encoding="utf-8") as f:
                cp.write(f)
        except (configparser.Error, OSError):
            pass

    def _collection_write_meta(self, mod_path: Path, archive: Path, mod,
                               collection_name: str) -> None:
        dl = _dl_meta(archive)
        spiel = dl.get("gamename") or self._updates_slug() or ""
        daten = {
            "modid": str(mod.mod_id),
            "fileid": str(mod.file_id),
            "newestFileId": str(mod.file_id),
            "installationFile": archive.name,
            # Der Download kennt nur die neueste Fassung der Seite -- die
            # Collection legt die Datei fest, also gilt ihre Version
            "version": mod.version or dl.get("version", ""),
            "newestVersion": mod.version or dl.get("version", ""),
            "repository": "Nexus",
            "collection": collection_name,
        }
        if spiel:
            daten["gameName"] = spiel
            daten["nexusURL"] = f"https://www.nexusmods.com/{spiel}/mods/{mod.mod_id}"
        if dl.get("name"):
            daten["nexusName"] = dl["name"]
        if dl.get("nexuspicture"):
            daten["nexusPicture"] = dl["nexuspicture"]
        write_meta_ini(mod_path, daten)

    # ── Einsortieren ─────────────────────────────────────────────────

    def _collection_place(self, separator: str, folders: list[str],
                          enable: list[str] | None = None, *, fresh: bool = False) -> None:
        """Der Trenner der Collection, darunter ihre Mods in Reihenfolge.

        *folders*: Ordner der Collection, oberste zuerst. Ein neuer Trenner
        kommt vor den ersten Trenner der Liste -- ganz oben stehen oft Mods
        ohne Trenner (z. B. aus anderen Profilen), die soll er nicht unter
        sich ziehen. Ein vorhandener, hier eingeschalteter Trenner behaelt seinen Platz (*fresh*:
        wie ein neuer behandeln -- neues Profil). *enable*: was dabei angeht
        (None: alle *folders*); der Trenner geht immer an.
        """
        if not folders:
            return
        mods_dir = _active_instance_paths(self).mods
        (mods_dir / separator).mkdir(parents=True, exist_ok=True)
        block = [separator] + [f for f in folders if f != separator]
        drin = set(block)
        order = _read_order(self)
        rest = [n for n in order if n not in drin]
        profil = self._current_profile_path
        # In anderen Profilen steht ein Trenner nach 7d aus und ganz unten --
        # nur einer, der hier an ist, hat seinen Platz vom Nutzer
        benutzt = profil is None or separator in read_active_mods(profil)
        if separator in order and benutzt and not fresh:
            pos = order.index(separator)
            pos -= sum(1 for n in order[:pos] if n in drin)
        else:
            pos = next((i for i, n in enumerate(rest) if n.endswith("_separator")), len(rest))
        _write_order(self, rest[:pos] + block + rest[pos:])
        if profil is not None:
            aktiv = read_active_mods(profil)
            aktiv.update([separator, *(folders if enable is None else enable)])
            write_active_mods(profil, aktiv)
