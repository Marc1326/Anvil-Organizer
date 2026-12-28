"""Hauptfenster: Charakter-Presets."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QMessageBox, QMenu
from PySide6.QtCore import QTimer
from anvil.core.subprocess_env import host_open_path
from anvil.core.ui_helpers import get_text_input
from anvil.core.mod_list_io import (
    read_active_mods,
    write_active_mods,
)
from anvil.core.translator import tr
from anvil._mainwindow.helpers import (
    _PRESET_SEP_COLOR,
    _has_installable_content,
    _active_instance_paths,
    _main,
    _read_order,
    _write_order,
)


class _PresetsMixin:
    # ── Charakter-Presets ────────────────────────────────────────────

    _PRESET_SEP_KEY = "preset_separator"

    def _preset_separator(self) -> str:
        """Der vom Benutzer benannte Trenner, oder leer.

        Wurde er inzwischen geloescht oder umbenannt, gilt er als nicht
        vorhanden -- dann wird beim naechsten Preset neu gefragt.
        """
        inst = self.instance_manager.current_instance()
        if not inst:
            return ""
        data = self.instance_manager.load_instance(inst) or {}
        name = str(data.get(self._PRESET_SEP_KEY, ""))
        if not name:
            return ""
        vorhanden = any(
            e.name == name for e in self._current_mod_entries if e.is_separator
        )
        return name if vorhanden else ""

    def _ask_preset_separator(self) -> str:
        """Fragt einmalig nach dem Namen und legt den Trenner ganz unten an.

        Ganz unten, weil Presets in der Ladereihenfolge nichts zu suchen
        haben -- sie werden nur als Datei gelesen.
        """
        name, ok = get_text_input(
            self,
            tr("preset.separator_title"),
            tr("preset.separator_prompt"),
            text=tr("preset.separator_default"),
        )
        if not ok or not name.strip():
            return ""

        name = name.strip()
        if not (self._separator_name_ok(name, "preset.separator_title")
                and self._separator_number_ok(name, "preset.separator_title")):
            return ""
        mods_dir = _active_instance_paths(self).mods
        # Gleicher Name wie ein vorhandener Trenner: eigener Ordner mit stiller Nummer
        from anvil.core.subseparators import SEP_SUFFIX, free_folder
        folder = free_folder(mods_dir, name, SEP_SUFFIX)

        (mods_dir / folder).mkdir(parents=True, exist_ok=True)

        # Gelb, damit der Trenner sich von den uebrigen abhebt. Der
        # Benutzer kann die Farbe hinterher wie bei jedem anderen aendern.
        from anvil.core.mod_metadata import write_meta_ini
        write_meta_ini(mods_dir / folder, {"color": _PRESET_SEP_COLOR})

        order = _read_order(self)
        if folder not in order:
            order.append(folder)
            _write_order(self, order)

        if self._current_profile_path:
            aktiv = read_active_mods(self._current_profile_path)
            aktiv.add(folder)
            write_active_mods(self._current_profile_path, aktiv)

        inst = self.instance_manager.current_instance()
        if inst:
            data = self.instance_manager.load_instance(inst) or {}
            data[self._PRESET_SEP_KEY] = folder
            self.instance_manager.save_instance(inst, data)

        return folder

    def _ask_preset_variant(self, dateiname: str, kind) -> str:
        """Fragt, fuer welche Figur das Preset ist. Leer = abgebrochen."""
        from anvil.core.character_presets import FEMALE

        box = QMessageBox(self)
        box.setWindowTitle(tr("preset.variant_title"))
        box.setText(tr("preset.variant_prompt", name=dateiname))
        knoepfe = {}
        for variante in kind.variants:
            schl = tr(f"preset.variant_{variante}")
            knoepfe[box.addButton(schl, QMessageBox.ButtonRole.AcceptRole)] = variante
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.exec()
        return knoepfe.get(box.clickedButton(), "" if kind.variants else FEMALE)

    def _preset_kinds(self, plugin) -> list:
        """Preset-Arten des Spiels, leer wenn es keine kennt."""
        if plugin is None:
            return []
        return plugin.get_preset_kinds() or []

    def _preset_mod_names(self, plugin, entries) -> set[str]:
        """Namen der Mods, die ausschliesslich Presets enthalten.

        Gefragt wird der Dateiindex, nicht die Platte -- der ist beim
        Aufbau der Liste ohnehin schon eingelesen.
        """
        from anvil.core.character_presets import is_preset_mod

        arten = self._preset_kinds(plugin)
        if not arten or self._mod_index is None:
            return set()

        namen = set()
        for eintrag in entries:
            if getattr(eintrag, "is_separator", False) or getattr(eintrag, "is_foreign", False):
                continue
            # Generator: bei einer gewoehnlichen Mod steigt die Pruefung
            # nach der ersten Datei aus, statt erst alle einzusammeln.
            pfade = (d["rel"] for d in self._mod_index.get_file_list(eintrag.name))
            if is_preset_mod(pfade, arten):
                namen.add(eintrag.name)
        return namen

    # ── Verirrte Presets ─────────────────────────────────────────────

    def _stray_preset_mods(self, plugin, entries) -> dict[str, list[str]]:
        """Mods mit einer Preset-Datei am falschen Ort.

        Laeuft im selben Durchgang wie ``_preset_mod_names`` ueber den
        Dateiindex -- kein zusaetzlicher Plattenzugriff.

        Returns:
            Mod-Name -> die verirrten Pfade.
        """
        from anvil.core.character_presets import stray_presets

        arten = self._preset_kinds(plugin)
        if not arten or self._mod_index is None:
            return {}

        gefunden: dict[str, list[str]] = {}
        for eintrag in entries:
            if getattr(eintrag, "is_separator", False) or getattr(eintrag, "is_foreign", False):
                continue
            pfade = (d["rel"] for d in self._mod_index.get_file_list(eintrag.name))
            verirrt = stray_presets(pfade, arten)
            if verirrt:
                gefunden[eintrag.name] = verirrt
        return gefunden

    def _report_stray_presets(self, fundstellen: dict[str, list[str]]) -> None:
        """Meldet verirrte Presets ueber die Glocke -- einmal je Menge.

        Die Liste wird bei jedem Umsortieren neu gezeichnet. Ohne diese
        Bremse haengte nach ein paar Klicks ein Dutzend gleicher
        Meldungen an der Glocke.
        """
        # Nach Instanz getrennt merken: die Glocke behaelt ihre
        # Eintraege ueber den Wechsel hinweg. Ein gemeinsamer Merker
        # haengte beim Zurueckwechseln dieselbe Warnung ein zweites Mal
        # an.
        inst = self.instance_manager.current_instance() or ""
        namen = {(mod, tuple(pfade)) for mod, pfade in fundstellen.items()}
        if namen == self._stray_preset_namen.get(inst):
            return

        glocke = getattr(self, "_notification_center", None)
        if glocke is None:
            # Noch nicht aufgebaut -- nichts merken, sonst faellt die
            # Meldung fuer immer unter den Tisch.
            return

        self._stray_preset_namen[inst] = namen
        if not namen:
            return

        text = "\n".join(
            f"{mod}: {', '.join(pfade)}"
            for mod, pfade in sorted(fundstellen.items())
        )
        titel = tr("notifications.stray_presets", count=len(fundstellen))
        glocke.add("warning", titel, text)
        protokoll = getattr(self, "_log_panel", None)
        if protokoll is not None:
            protokoll.add_log("warning", titel)

    def _fix_stray_preset(self, mod_name: str) -> None:
        """Schiebt verirrte Presets an ihren Platz -- nach Rueckfrage.

        Alle auf einmal: bliebe eines liegen, waere die Mod danach immer
        noch markiert und Marc muesste raten, was noch offen ist.
        """
        from anvil.core import character_presets as cp

        pfade = self._stray_presets_of.get(mod_name) or []
        if not pfade:
            return
        arten = self._preset_kinds(self._current_plugin)
        mod_dir = _active_instance_paths(self).mods / mod_name

        # Erst alles klaeren, dann fragen, dann verschieben.
        vorhaben: list[tuple[str, object, str, Path]] = []
        for rel in pfade:
            kind = cp.kind_for(rel, arten)
            if kind is None:
                continue
            quelle = mod_dir / rel
            variante = cp.detect_variant(quelle, kind)
            if kind.variants and not variante:
                variante = self._ask_preset_variant(quelle.name, kind)
                if not variante:
                    return
            vorhaben.append(
                (rel, kind, variante,
                 mod_dir / cp.target_path(kind, variante, quelle.name)),
            )
        if not vorhaben:
            return

        erste = vorhaben[0]
        antwort = QMessageBox.question(
            self,
            tr("preset.stray_title"),
            tr(
                "preset.stray_prompt",
                file=", ".join(Path(v[0]).name for v in vorhaben),
                mod=mod_name, kind=erste[1].label,
                von="\n      ".join(v[0] for v in vorhaben),
                nach="\n      ".join(
                    str(v[3].relative_to(mod_dir)) for v in vorhaben),
            ),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if antwort != QMessageBox.StandardButton.Yes:
            return

        for rel, kind, variante, ziel in vorhaben:
            try:
                cp.fix_stray_path(mod_dir, rel, kind, variante)
            except FileExistsError:
                QMessageBox.warning(
                    self, tr("preset.stray_title"),
                    tr("preset.stray_exists", name=ziel.name),
                )
                return
            except (OSError, FileNotFoundError) as exc:
                QMessageBox.warning(
                    self, tr("preset.stray_title"),
                    tr("preset.stray_failed", error=str(exc)),
                )
                return

        if self._mod_index is not None:
            self._mod_index.invalidate_and_rescan(mod_name)
        self._reload_mod_list()
        self._do_redeploy()
        self.statusBar().showMessage(
            tr("preset.stray_moved", name=mod_name), 5000,
        )

    def _preset_variant(self, mod_name: str, arten: list) -> str:
        """Geschlechts-Unterordner eines Presets, leer wenn ohne.

        Vergleicht ohne Ruecksicht auf Gross- und Kleinschreibung, sonst
        faellt ein von Hand angelegtes ``Female/`` durchs Raster, waehrend
        die Erkennung es laengst als Preset zaehlt.
        """
        if self._mod_index is None:
            return ""
        for eintrag in self._mod_index.get_file_list(mod_name):
            pfad = str(eintrag["rel"]).replace("\\", "/").lstrip("/")
            for art in arten:
                ziel = art.target.replace("\\", "/").strip("/")
                if not pfad.lower().startswith(f"{ziel.lower()}/"):
                    continue
                rest = pfad[len(ziel) + 1:].split("/")
                if len(rest) < 2:
                    continue
                for variante in art.variants:
                    if rest[0].lower() == variante.lower():
                        return variante
        return ""

    def _separator_insert_pos(self, global_list: list[str]) -> int:
        """Wohin ein neuer Trenner in der modlist.txt gehoert.

        Vor die Auswahl. Ueber den Ordnernamen und nicht ueber die
        Zeilennummer: die Liste blendet gesperrte Frameworks und Presets aus,
        dadurch zeigen beide Zaehlungen auf verschiedene Stellen. Steht die
        gewaehlte Zeile selbst nicht in der Liste -- fremde Mods tun das nie
        --, zaehlt der naechste Eintrag darueber.
        """
        gewaehlte = self._mod_list_view._tree.selectionModel().selectedRows()
        if not gewaehlte:
            return 0
        quelle = self._mod_list_view._proxy_model.mapToSource(gewaehlte[0])
        zeilen = self._mod_list_view.source_model()._rows
        if quelle.row() < _main(self, "_bl_first_row", default=0):
            return 0        # im Körper-Bereich: oben in Default
        for nr in range(min(quelle.row(), len(zeilen) - 1), -1, -1):
            name = zeilen[nr].folder_name
            if name in global_list:
                return global_list.index(name)
        return 0

    def _split_presets(self, plugin, visible_entries: list) -> list:
        """Presets aus der Anzeige nehmen und in ihren Bereich stellen.

        Die Eintraege selbst bleiben in ``_current_mod_entries`` -- nur so
        stehen sie weiter in der modlist.txt und werden ausgerollt.

        Returns:
            Die Eintraege, die in der Mod-Liste bleiben.
        """
        namen = self._preset_mod_names(plugin, visible_entries)
        self._load_preset_section(plugin, namen)

        # Verirrte Presets: was hier haengenbleibt, wirkt im Spiel nicht.
        uebrig = [e for e in visible_entries if e.name not in namen]
        self._stray_presets_of = self._stray_preset_mods(plugin, uebrig)
        for e in uebrig:
            e.has_stray_preset = e.name in self._stray_presets_of
        self._report_stray_presets(self._stray_presets_of)

        return uebrig

    def _load_preset_section(self, plugin, namen: set[str]) -> None:
        """Fuellt den Presets-Bereich unter der Mod-Liste."""
        from anvil.core import character_presets as cp

        arten = self._preset_kinds(plugin)
        self._preset_namen = set(namen)
        # Haupt-Profil: die Presets-Leiste bekommt später einen anderen Platz
        if not arten or not namen or _main(self, "_wp_on", default=False):
            self._mod_list_view.load_presets([])
            return

        beschriftung = {
            cp.FEMALE: tr("label.variant_female"),
            cp.MALE: tr("label.variant_male"),
        }
        eintraege = []
        for e in self._current_mod_entries:
            if e.name not in namen:
                continue
            variante = self._preset_variant(e.name, arten)
            eintraege.append({
                "folder": e.name,
                "name": cp.display_name(
                    e.display_name or e.name, arten, variante),
                "variant": beschriftung.get(variante, variante),
                "enabled": bool(e.enabled),
            })
        eintraege.sort(key=lambda d: d["name"].lower())
        titel = (tr("label.presets_of_kind", kind=arten[0].label)
                 if len(arten) == 1 else tr("label.presets"))
        self._mod_list_view.load_presets(eintraege, titel)

    def _on_preset_toggled(self, folder: str, enabled: bool) -> None:
        """Preset im eigenen Bereich an- oder abgeschaltet."""
        if folder in getattr(self, "_shared_forced", set()):
            # Aus Default geteilt: aus nimmt es nur aus diesem Profil heraus --
            # erst nach dem Signal, das Herausnehmen baut die Listen neu
            def danach():
                if not enabled:
                    self._take_out_here([folder])
                self._load_preset_section(self._current_plugin, self._preset_namen)
            QTimer.singleShot(0, danach)
            return
        for e in self._current_mod_entries:
            if e.name == folder:
                e.enabled = enabled
                break
        else:
            self._log_panel.add_log(
                "warning", f"Preset nicht gefunden: {folder}")
            return
        self._write_current_modlist()
        self._after_own_toggle([folder], enabled)
        self._update_active_count()
        # Wie bei den Mods: liegt das Deployment dauerhaft im Spiel, muss
        # der Schalter dort auch ankommen.
        self._schedule_redeploy()
        # Der Baum wird gerade abgearbeitet -- erst danach neu aufbauen,
        # sonst faellt das Element unter dem laufenden Signal weg.
        QTimer.singleShot(
            0, lambda: self._load_preset_section(
                self._current_plugin, self._preset_namen))

    def _preset_wanted(self, temp_dir: Path, archive: Path, arten: list,
                       enable: bool) -> bool | None:
        """Presets herauslösen? Reine Preset-Pakete: ja. Liegt anderes dabei
        (z. B. ein Gesicht als .archive), wird gefragt. Über „Als Preset
        installieren“ (Downloads) ohne Frage. None: nichts installieren."""
        from anvil.core import character_presets as cp
        gefunden = {d for k in arten for d in cp.find_presets(temp_dir, k)}
        erzwungen = getattr(self, "_preset_force", False)
        if not gefunden:
            if erzwungen:
                # „Als Preset installieren“, aber keins drin: nichts installieren
                self.statusBar().showMessage(
                    tr("preset.none_found", kind=arten[0].label, name=archive.name), 8000)
                return None
            return False
        # Vorschaubilder machen aus einem Preset-Paket kein gemischtes
        bilder = {d for d in temp_dir.rglob("*")
                  if d.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp"}}
        if erzwungen or not enable or not _has_installable_content(temp_dir, gefunden | bilder) \
                or not _main(self, "_wp_on", default=False):
            return True
        antwort = QMessageBox.question(
            self, tr("preset.ask_title", kind=arten[0].label),
            tr("preset.ask_text", kind=arten[0].label, name=archive.name, count=len(gefunden)),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes)
        return antwort == QMessageBox.StandardButton.Yes

    def _install_presets_as_preset(self, paths: list) -> None:
        """Downloads, Rechtsklick „Als …-Preset installieren“."""
        self._preset_force = True
        try:
            self._on_downloads_install(paths)
        finally:
            self._preset_force = False

    def _install_presets_from(self, temp_dir: Path, archive: Path,
                              enable: bool = True) -> bool:
        """Legt gefundene Presets als eigene Mods an.

        Gesichts-Presets bringen fast immer ein ``.archive`` mit -- das
        Gesicht selbst. Deshalb wird der Rest des Pakets nicht
        weggeworfen, sondern ganz gewoehnlich weiterinstalliert. Die
        uebernommenen ``.preset``-Dateien verschwinden vorher aus dem
        Temp-Ordner, sonst laege dieselbe Datei zweimal auf der Platte
        und Anvil meldete einen Konflikt mit sich selbst.

        Returns:
            True, wenn das Archiv **nur** Presets enthielt. Dann laeuft
            der gewoehnliche Installationsweg nicht mehr an.
        """
        from anvil.core import character_presets as cp

        plugin = self._current_plugin
        if plugin is None or self._current_instance_path is None:
            return False

        arten = plugin.get_preset_kinds()
        if not arten:
            return False
        gewollt = self._preset_wanted(temp_dir, archive, arten, enable)
        if gewollt is None:
            return True         # nichts installieren
        if not gewollt:
            return False

        mods_dir = _active_instance_paths(self).mods
        angelegt: list[str] = []
        uebernommen: list[Path] = []
        doppelt: list[tuple[str, str]] = []
        separator = ""
        abgebrochen = False

        for kind in arten:
            # Einmal je Art einlesen und nicht je Datei: sonst laeuft der
            # Ordner bei jedem Preset des Pakets neu durch.
            bekannt = cp.installed_presets(mods_dir, kind)
            for datei in cp.find_presets(temp_dir, kind):
                # Ueber den Inhalt vergleichen. Dasselbe Preset wandert
                # unter verschiedenen Dateinamen durch die Pakete, und
                # bei Namensgleichheit hing Anvil bisher stumpf die
                # Dateigroesse an -- daraus wurde ein zweiter Mod-Ordner
                # mit identischem Inhalt.
                abdruck = cp.preset_fingerprint(datei)
                schon = bekannt.get(abdruck)
                # Liegt es nur in einer anderen Profil-Gruppe: hier eintragen
                fremd = bool(schon) and _main(self, "_pg_foreign_folder", schon, default=False)
                if schon and not fremd:
                    doppelt.append((datei.name, schon))
                    uebernommen.append(datei)
                    continue

                variante = "" if fremd else cp.detect_variant(datei, kind)
                if not fremd and not variante and kind.variants:
                    variante = self._ask_preset_variant(datei.name, kind)
                    if not variante:
                        continue  # abgebrochen, dieses Preset ueberspringen

                if not separator:
                    separator = self._preset_separator() or self._ask_preset_separator()
                    if not separator:
                        abgebrochen = True
                        break

                if fremd:
                    name = schon
                    self._pg_take([name])
                else:
                    name = cp.suggest_mod_name(datei, variante, kind)
                    if (mods_dir / name).exists():
                        name = f"{name} ({datei.stat().st_size})"
                    try:
                        cp.build_mod(datei, mods_dir, name, kind, variante)
                    except (OSError, FileExistsError) as exc:
                        self._log_panel.add_log("warning", f"{datei.name}: {exc}")
                        continue
                    self._write_preset_origin(mods_dir / name, archive)

                # Direkt hinter den Trenner, damit alle Presets beisammen
                # bleiben statt ans Listenende zu rutschen.
                order = _read_order(self)
                if fremd and name in order:
                    order.remove(name)      # _pg_take hat sie lose eingetragen
                if name not in order:
                    pos = order.index(separator) + 1 if separator in order else len(order)
                    order.insert(pos, name)
                    _write_order(self, order)
                if self._current_profile_path and enable:
                    aktiv = read_active_mods(self._current_profile_path)
                    aktiv.add(name)
                    write_active_mods(self._current_profile_path, aktiv)
                angelegt.append(name)
                uebernommen.append(datei)
                if abdruck:
                    bekannt[abdruck] = name
            if abgebrochen:
                break

        if not angelegt and not doppelt:
            return False

        # Uebernommene Presets aus dem Temp-Ordner nehmen, sonst wandern
        # sie gleich nochmal als Teil der gewoehnlichen Mod mit. Das gilt
        # auch fuer die schon vorhandenen: sie sollen ja gerade nicht ein
        # zweites Mal auf der Platte landen.
        for datei in uebernommen:
            datei.unlink(missing_ok=True)

        for dateiname, vorhandene_mod in doppelt:
            self._log_panel.add_log(
                "info",
                tr("preset.already_installed",
                   file=dateiname, mod=vorhandene_mod),
            )

        self._reload_mod_list()
        if angelegt:
            self.statusBar().showMessage(
                tr("preset.installed", count=len(angelegt), name=archive.name),
                6000,
            )
        else:
            self.statusBar().showMessage(
                tr("preset.all_already_installed", count=len(doppelt)), 6000,
            )
        return not _has_installable_content(temp_dir)

    def _write_preset_origin(self, mod_dir: Path, archive: Path) -> None:
        """Vermerkt, aus welchem Nexus-Paket das Preset stammt.

        Ohne diesen Vermerk hat die selbstgebaute Preset-Mod keinerlei
        Herkunft -- und damit auch keine Liste der Mods, die der Autor
        verwendet hat.
        """
        from anvil.core.mod_metadata import write_meta_ini
        from anvil.core.nexus_filename_parser import extract_nexus_mod_id

        mod_id = extract_nexus_mod_id(archive.name)
        if not mod_id:
            return

        slug = ""
        if self._current_plugin is not None:
            slug = (
                getattr(self._current_plugin, "GameNexusName", "")
                or getattr(self._current_plugin, "GameShortName", "")
            )

        daten = {
            "modid": str(mod_id),
            "installationFile": archive.name,
            "repository": "Nexus",
        }
        if slug:
            daten["gameName"] = slug
            daten["nexusURL"] = f"https://www.nexusmods.com/{slug}/mods/{mod_id}"
        try:
            write_meta_ini(mod_dir, daten)
        except OSError as exc:
            self._log_panel.add_log("warning", f"{mod_dir.name}: {exc}")

    def _on_preset_context_menu(self, pos, folder: str) -> None:
        """Rechtsklick im Presets-Bereich."""
        from anvil.core import character_presets as cp

        menu = QMenu(self)
        act_rename = menu.addAction(tr("context.rename_preset"))
        menu.addSeparator()
        act_open = menu.addAction(tr("context.open_explorer"))
        act_remove = menu.addAction(tr("context.remove_preset"))
        chosen = menu.exec(pos)
        if chosen == act_rename:
            arten = self._preset_kinds(self._current_plugin)
            variante = self._preset_variant(folder, arten)
            self._rename_mod_folder(
                folder, cp.display_name(folder, arten, variante))
        elif chosen == act_open:
            pfad = _active_instance_paths(self).mods / folder
            if pfad.is_dir():
                host_open_path(str(pfad))
        elif chosen == act_remove:
            self._remove_preset(folder)

    def _remove_preset(self, folder: str) -> None:
        """Ein Preset loeschen -- Ordner und Listeneintrag."""
        if self._refuse_while_game_runs(tr("dialog.remove_preset_title")):
            return
        reply = QMessageBox.question(
            self, tr("dialog.remove_preset_title"),
            tr("dialog.remove_preset_single", name=folder),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        self._delete_mod_folders([folder])
