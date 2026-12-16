"""Hauptfenster: nach dem Spielstart die Logs lesen -- welche Mods liefen nicht?

RED4ext lehnt Plugins ab, die fuer eine andere Spielversion gebaut sind;
redscript bricht bei einem Skript ab, das etwas Unbekanntes aufruft. Solche
Mods bekommen eine Sanduhr in der Spalte „Version“ (``waitsForGame`` in der
meta.ini). Sie verschwindet, sobald die Mod mit dieser oder einer neueren
Spielversion sauber laeuft.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QTimer

from anvil.core import game_patch as gp
from anvil.core.translator import tr

_RS_LOG = "r6/logs/redscript_rCURRENT.log"
# So weit darf das redscript-Log nach seinem RED4ext-Log liegen
_GLEICHER_START = 300


def _zeit(pfad: Path) -> float:
    try:
        return pfad.stat().st_mtime if pfad.is_file() else 0.0
    except OSError:
        return 0.0


def _lesen(pfad: Path) -> str:
    try:
        return pfad.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""



def _vor_dem_start(e, start: float) -> bool:
    """Lief die jetzige Datei der Mod schon in diesem Spiellauf? (unbekannt: ja)"""
    from datetime import datetime
    if not start:
        return True
    try:
        installiert = datetime.fromisoformat(str(getattr(e, "install_date", "") or "")).timestamp()
    except (ValueError, OverflowError, OSError):
        return True
    return installiert <= start

class _GamePatchLogsMixin:

    def _game_patch_after_game(self) -> None:
        if not self._game_patch_active():
            return

        def spaeter():
            self._game_patch_scan_logs()
            self._game_patch_refresh()
        # Die Logs werden beim Beenden noch geschrieben
        QTimer.singleShot(1500, spaeter)

    def _game_patch_mods(self, nur=None) -> list[tuple[str, Path]]:
        """(Ordner, Pfad) aller echten Mods -- eingeschaltete zuerst.

        Bringen zwei Mods dieselbe Datei mit, war es die eingeschaltete.
        """
        mods = [e for e in self._current_mod_entries
                if not e.is_separator and not getattr(e, "is_foreign", False)
                and e.install_path is not None and (nur is None or nur(e))]
        mods.sort(key=lambda e: not e.enabled)
        return [(e.name, e.install_path) for e in mods]

    def _game_patch_scan_logs(self) -> None:
        """Neue Logs lesen und die Sanduhren setzen oder wegnehmen."""
        if not self._game_patch_active():
            return
        inst = self._current_instance_path
        # Zuerst: merkt sich ein neues Log samt buildid -- danach erst laden
        installiert = self._game_patch_versions()[0]
        daten = gp.load(inst)
        gesehen = daten.get("seen") if isinstance(daten.get("seen"), dict) else {}
        lief = daten.get("fw_ok") if isinstance(daten.get("fw_ok"), dict) else {}
        dateiversion = daten.get("file_versions") if isinstance(daten.get("file_versions"), dict) else {}
        roots = self._fw_log_roots()

        r4_logs: list[tuple[float, Path]] = []
        for root in roots:
            try:
                r4_logs.extend((_zeit(p), p) for p in (Path(root) / "red4ext" / "logs")
                               .glob("red4ext-*.log") if p.is_file())
            except OSError:
                continue
        r4_logs.sort()
        laeufe: list[tuple[float, str]] = []   # (Start, Spielversion) aller Logs
        neu_markiert: dict[str, str] = {}
        weg: list[str] = []
        noch_da: set[str] = set()

        for zeit, pfad in r4_logs:
            noch_da.add(str(pfad))
            lauf = gp.parse_red4ext(_lesen(pfad))
            if lauf.game_version:
                laeufe.append((lauf.started or zeit, lauf.game_version))
                if lauf.file_version:
                    dateiversion[lauf.file_version] = lauf.game_version
            if gesehen.get(str(pfad)) == zeit:
                continue
            gesehen[str(pfad)] = zeit
            g = lauf.game_version
            if not g or (installiert and gp.is_newer_game(installiert, g)):
                continue   # alt -- sagt nichts ueber das Spiel von heute
            self._game_patch_dll_run(lauf, neu_markiert, weg)
            self._game_patch_fw_ran(lauf, lief)
        laeufe.sort()

        for root in roots:
            pfad = Path(root) / _RS_LOG
            zeit = _zeit(pfad)
            if not zeit:
                continue
            noch_da.add(str(pfad))
            if gesehen.get(str(pfad)) == zeit:
                continue
            gesehen[str(pfad)] = zeit
            lauf = gp.parse_redscript(_lesen(pfad))
            # RED4ext schreibt sein Log bis zum Spielende -- es zaehlt sein Start
            start = lauf.started or zeit
            vorher = [v for t, v in laeufe if t <= start + _GLEICHER_START]
            g = vorher[-1] if vorher else installiert
            if not g or (installiert and gp.is_newer_game(installiert, g)):
                continue
            self._game_patch_script_run(lauf, g, neu_markiert, weg)
            if lauf.finished and not lauf.errors and \
                    not gp.is_newer_game(str(lief.get("redscript") or ""), g):
                lief["redscript"] = g

        self._game_patch_cet_ran(roots, dateiversion, lief)
        daten = gp.load(inst)          # _game_patch_versions kann inzwischen geschrieben haben
        daten["seen"] = {k: v for k, v in gesehen.items() if k in noch_da}
        daten["fw_ok"] = lief
        daten["file_versions"] = dateiversion
        gp.save(inst, daten)
        self._game_patch_report(neu_markiert, weg)

    def _game_patch_fw_ran(self, lauf: gp.Red4extRun, lief: dict) -> None:
        """Frameworks, die in diesem Lauf geladen wurden: laufen mit dieser Version."""
        g = lauf.game_version
        geladen = {p.lower() for p in lauf.loaded}
        for fw in self._current_plugin.all_framework_mods():
            schluessel = fw.name.lower()
            dateien = gp.framework_files(fw)
            ok = ((schluessel == "red4ext" and lauf.initialized) or schluessel in lauf.loaded_names
                  or any(d in geladen for d in dateien))
            if ok and not gp.is_newer_game(str(lief.get(schluessel) or ""), g):
                lief[schluessel] = g

    def _game_patch_cet_ran(self, roots: list, dateiversion: dict, lief: dict) -> None:
        """CET nennt die Spielversion als Dateiversion (3.0.88.46235)."""
        from anvil.core.framework_logs import cet_log
        pfad = cet_log(roots)
        if pfad is None:
            return
        try:
            with pfad.open("rb") as f:
                f.seek(0, 2)
                f.seek(max(0, f.tell() - 256 * 1024))
                text = f.read().decode("utf-8", errors="replace")
        except OSError:
            return
        g = str(dateiversion.get(gp.cet_game_version(text)) or "")
        if g and not gp.is_newer_game(str(lief.get("cyber engine tweaks") or ""), g):
            lief["cyber engine tweaks"] = g

    def _game_patch_dll_run(self, lauf: gp.Red4extRun, neu: dict, weg: list) -> None:
        g = lauf.game_version
        abgelehnt = gp.owners(self._game_patch_mods(), lauf.rejected)
        for ordner in set(abgelehnt.values()):
            self._game_patch_set_wait(ordner, g, gp.REASON_DLL, neu, weg, lauf.started)
        wartend = self._game_patch_mods(
            lambda e: getattr(e, "waits_reason", "") == gp.REASON_DLL
            and getattr(e, "waits_for_game", "")
            and not gp.is_newer_game(e.waits_for_game, g))
        if not wartend:
            return
        geladen = gp.owners(wartend, lauf.loaded)
        for ordner in set(geladen.values()) - set(abgelehnt.values()):
            self._game_patch_set_wait(ordner, "", "", neu, weg)

    def _game_patch_script_run(self, lauf: gp.RedscriptRun, g: str, neu: dict, weg: list) -> None:
        if lauf.errors:
            for ordner in set(gp.owners(self._game_patch_mods(), lauf.errors).values()):
                self._game_patch_set_wait(ordner, g, gp.REASON_SCRIPT, neu, weg, lauf.started)
            return
        if not lauf.finished:
            return
        for e in list(self._current_mod_entries):
            if (getattr(e, "waits_reason", "") == gp.REASON_SCRIPT and e.enabled
                    and getattr(e, "waits_for_game", "")
                    and not gp.is_newer_game(e.waits_for_game, g)):
                self._game_patch_set_wait(e.name, "", "", neu, weg)

    def _game_patch_set_wait(self, ordner: str, version: str, grund: str,
                             neu: dict, weg: list | None = None, start: float = 0.0) -> None:
        """Sanduhr setzen (version) oder wegnehmen (version leer).

        *start*: Beginn des Spiellaufs. Wurde die Mod erst danach installiert,
        lief in diesem Lauf noch ihre vorige Datei -- die jetzige ist nicht die kaputte.
        """
        from anvil.core.mod_metadata import write_meta_ini
        e = next((x for x in self._current_mod_entries
                  if x.name == ordner and not x.is_separator), None)
        if e is None or e.install_path is None:
            return
        if version and getattr(e, "waits_for_game", "") and \
                not gp.is_newer_game(version, e.waits_for_game) and e.waits_reason == grund:
            # Wartet schon -- lief aber eine andere Datei nicht, ist jetzt sie die kaputte
            datei = getattr(e, "file_id", 0) or 0
            if datei and datei != (getattr(e, "waits_file", 0) or 0) \
                    and _vor_dem_start(e, start):
                try:
                    write_meta_ini(e.install_path, {gp.META_FILE: str(datei)})
                except OSError:
                    return
                e.waits_file = datei
                self._game_patch_update_row(e)
            return
        if not version and not getattr(e, "waits_for_game", ""):
            return
        seit = 0
        if version:
            patch = gp.cached_patch(gp.load(self._current_instance_path))
            if patch.version and gp.same_game(patch.version, version):
                seit = patch.date
        datei = (getattr(e, "file_id", 0) or 0) if version and _vor_dem_start(e, start) else 0
        try:
            write_meta_ini(e.install_path, {gp.META_WAITS: version, gp.META_REASON: grund,
                                            gp.META_SINCE: str(seit or ""),
                                            gp.META_FILE: str(datei or "")})
        except OSError as exc:
            self._log_panel.add_log("warning", f"{tr('gamepatch.title')}: {ordner}: {exc}")
            return
        e.waits_for_game, e.waits_reason, e.waits_since = version, grund, seit
        e.waits_file = datei
        if version:
            neu[ordner] = version
            if weg is not None and ordner in weg:
                weg.remove(ordner)
        elif ordner in neu:
            neu.pop(ordner)      # im selben Durchgang markiert und wieder gelaufen
        elif weg is not None:
            weg.append(ordner)
        self._game_patch_update_row(e)

    def _game_patch_update_row(self, e) -> None:
        from anvil.models.mod_list_model import COL_VERSION, mod_entry_to_row
        neu = mod_entry_to_row(e)
        model = self._mod_list_view.source_model()
        for i, r in enumerate(model._rows):
            if r.folder_name == e.name:
                r.game_wait, r.game_wait_reason = neu.game_wait, neu.game_wait_reason
                r.game_wait_ready = neu.game_wait_ready
                index = model.index(i, COL_VERSION)
                model.dataChanged.emit(index, index, [
                    Qt.ItemDataRole.DecorationRole, Qt.ItemDataRole.ToolTipRole])

    def _game_patch_report(self, neu: dict, weg: list) -> None:
        if neu:
            namen = []
            for ordner in neu:
                e = next((x for x in self._current_mod_entries if x.name == ordner), None)
                namen.append((e.display_name or e.name) if e is not None else ordner)
            version = next(iter(neu.values()))
            text = tr("gamepatch.mods_failed", count=len(neu), version=version,
                      list=", ".join(sorted(namen, key=str.casefold)))
            self._notification_center.add("warning", tr("gamepatch.title"), text)
            self._log_panel.add_log("warning", text)
        if weg:
            self._log_panel.add_log("info", tr("gamepatch.mods_fixed", count=len(weg),
                                               list=", ".join(sorted(weg, key=str.casefold))))
