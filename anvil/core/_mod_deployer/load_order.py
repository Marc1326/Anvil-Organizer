"""Gleichnamige Dateien aufraeumen und die Archiv-Ladeliste schreiben."""

from __future__ import annotations

import os
from pathlib import Path

from anvil.core._mod_deployer.result import DeployResult
from anvil.core.case_paths import CaseIndex


class _LoadOrderMixin:
    def _drop_superseded_numbered(
        self,
        symlinks: list[dict[str, str]],
        result: DeployResult,
    ) -> list[dict[str, str]]:
        """Raeumt gleichnamige Dateien weg, die der Zaehler nicht mehr trifft.

        Ohne Zaehler ueberschrieb die hoehere Mod die niedrigere im
        Spielordner -- es lag genau eine Datei da. Mit Zaehler heissen
        beide anders und lagen beide da, und die schwaechere brachte
        zusaetzlich ihre eigenen Inhalte mit. Hier gewinnt wieder die
        hoehere Mod, und zwar allein.
        """
        if not (self._pak_load_order_prefix or self._pak_load_order_dirs):
            return symlinks

        beste: dict[str, int] = {}
        nummer: dict[int, int] = {}
        for nr, eintrag in enumerate(symlinks):
            if eintrag.get("type") not in {"symlink", "copy", "shim_copy"}:
                continue
            # Der Originalname steht im Eintrag. Am Dateinamen liesse er
            # sich nicht sicher ablesen -- eine fremde Datei kann selbst
            # mit Ziffern und Unterstrich beginnen.
            schluessel = str(eintrag.get("unnumbered", "")).lower()
            if not schluessel:
                continue
            kopf = Path(str(eintrag.get("link", ""))).name.partition("_")[0]
            if not kopf.isdigit():
                continue
            zahl = int(kopf)
            nummer[nr] = zahl
            vorher = beste.get(schluessel)
            # Kleinste Zahl gewinnt, wenn die erste Datei gewinnt.
            if vorher is None or (
                zahl < nummer[vorher] if self._pak_load_order_first_wins
                else zahl > nummer[vorher]
            ):
                beste[schluessel] = nr

        behalten = set(beste.values())
        bleibt: list[dict[str, str]] = []
        for nr, eintrag in enumerate(symlinks):
            if nr in nummer and nr not in behalten:
                link = Path(str(eintrag.get("link", "")))
                basis = Path(eintrag.get("deploy_base") or self._game_path)
                ziel = basis / link
                try:
                    if ziel.is_symlink() or ziel.is_file():
                        ziel.unlink()
                except OSError as exc:
                    result.errors.append(f"remove {link}: {exc}")
                    bleibt.append(eintrag)
                    continue
                print(f"[DEPLOY]   superseded: {link}", flush=True)
                continue
            bleibt.append(eintrag)
        return bleibt

    def _write_archive_load_order(
        self,
        symlinks: list[dict[str, str]],
        result: DeployResult,
    ) -> list[dict[str, str]]:
        """Schreibt die Ladeliste fuer Archiv-Mods in den Spielordner.

        Ohne die Liste haengt das Spiel seine Archive alphabetisch nach
        Dateiname ein -- die Reihenfolge aus Anvil waere wirkungslos. Die
        Liste bildet sie ab: unterste Mod zuerst, oberste zuletzt, denn
        das zuletzt geladene Archiv gewinnt.

        Von Hand hineingelegte fremde Archive stehen mit in der Liste und
        zwar vorn, sonst wuerden sie mit der Datei stillschweigend nicht
        mehr geladen.

        Returns:
            Manifest-Eintraege fuer die geschriebenen Dateien.
        """
        if not self._archive_load_order_file:
            return []

        # Die Schreibweise des Archivordners steht nicht in der Plugin-
        # Konfiguration, sondern in dem, was die erste Mod angelegt hat --
        # sonst laege die Liste in einem zweiten Ordner daneben, oder sie
        # wuerde gar nicht geschrieben.
        rel_datei = CaseIndex(self._game_path).resolve(
            self._archive_load_order_file
        )
        ordner_rel = str(rel_datei.parent).replace("\\", "/").strip("/").lower()
        ordner = self._game_path / rel_datei.parent
        if not ordner.is_dir():
            return []

        # Reihenfolge steckt schon in den Manifest-Eintraegen: sie
        # entstehen von der niedrigsten zur hoechsten Prioritaet.
        verwaltet: list[str] = []
        for eintrag in symlinks:
            if eintrag.get("deploy_base"):
                continue
            if eintrag.get("type") not in {"symlink", "copy", "shim_copy"}:
                continue
            link = Path(str(eintrag.get("link", "")))
            if link.suffix.lower() != ".archive":
                continue
            if str(link.parent).replace("\\", "/").strip("/").lower() != ordner_rel:
                continue
            verwaltet.append(link.name)

        # Doppelte Namen: der spaetere Eintrag stammt von der hoeheren
        # Mod und liegt tatsaechlich im Ordner.
        gesehen: set[str] = set()
        eindeutig: list[str] = []
        for name in reversed(verwaltet):
            if name.lower() in gesehen:
                continue
            gesehen.add(name.lower())
            eindeutig.append(name)
        eindeutig.reverse()

        try:
            vorhanden = sorted(
                (p.name for p in ordner.iterdir()
                 if p.is_file() and p.suffix.lower() == ".archive"),
                key=str.lower,
            )
        except OSError as exc:
            result.errors.append(f"read {ordner}: {exc}")
            return []

        fremd = [n for n in vorhanden if n.lower() not in gesehen]
        zeilen = fremd + eindeutig
        if not zeilen:
            return []

        ziel = self._game_path / rel_datei
        sicherung = ziel.with_name(ziel.name + ".anvil_backup")
        eintraege: list[dict[str, str]] = []

        # Eine vorgefundene fremde Liste wird nie einfach ueberschrieben.
        # Liegt schon eine Sicherung, stammt sie aus einem frueheren Lauf
        # und bleibt unangetastet -- sonst ginge das Original verloren.
        if ziel.exists() and not sicherung.exists():
            try:
                os.replace(ziel, sicherung)
            except OSError as exc:
                result.errors.append(f"backup {rel_datei}: {exc}")
                return []

        try:
            ziel.write_text("\n".join(zeilen) + "\n", encoding="utf-8")
        except OSError as exc:
            result.errors.append(f"write {rel_datei}: {exc}")
            return []

        eintrag_liste: dict[str, str] = {
            "link": str(rel_datei),
            "target": "",
            "mod": "",
            "type": "archive_order",
        }
        if sicherung.is_file():
            eintrag_liste["backup"] = str(sicherung.relative_to(self._game_path))
            eintraege.append({
                "link": str(sicherung.relative_to(self._game_path)),
                "target": "",
                "mod": "",
                "type": "archive_order_backup",
            })
        eintraege.insert(0, eintrag_liste)

        print(
            f"[DEPLOY] Archiv-Ladeliste: {len(zeilen)} Eintrag/Eintraege "
            f"-> {ziel}",
            flush=True,
        )
        return eintraege
