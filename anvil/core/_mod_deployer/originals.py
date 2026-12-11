"""Was ein Framework aus der Ablage beim Ausrollen im Spielordner anfasst.

Echte Dateien, die ein Framework überdeckt, werden als ``<Datei>.anvil_backup``
beiseitegelegt und beim Aufräumen zurückgelegt. Ein Merkzettel neben dem
Manifest hält jede davon fest, bevor sie verschoben wird, und jede
Framework-Kopie, bevor sie geschrieben wird -- so findet das Aufräumen beides
auch nach einem Abbruch, bei dem kein Manifest mehr geschrieben wurde.

Der Merkzettel hat eine Zeile je Eintrag (JSON), damit jeder Eintrag nur
angehängt wird: ``{"o": Ziel}`` beiseitegelegt, ``{"c": Ziel, "s": Quelle,
"m": mtime}`` kopiert.
"""

from __future__ import annotations

import filecmp
import json
import os
from pathlib import Path

JOURNAL_NAME = ".anvil_originals.json"
SUFFIX = ".anvil_backup"


def backup_of(target: Path) -> Path:
    return target.with_name(target.name + SUFFIX)


def pending(journal: Path) -> bool:
    return journal.is_file()


def _read(journal: Path) -> tuple[list[str], dict[str, dict]]:
    originale: list[str] = []
    kopien: dict[str, dict] = {}
    try:
        zeilen = journal.read_text(encoding="utf-8").splitlines()
    except OSError:
        return originale, kopien
    for zeile in zeilen:
        try:
            eintrag = json.loads(zeile)
        except ValueError:
            continue        # halb geschriebene letzte Zeile nach einem Absturz
        if not isinstance(eintrag, dict):
            continue
        if isinstance(eintrag.get("o"), str):
            if eintrag["o"] not in originale:
                originale.append(eintrag["o"])
        elif isinstance(eintrag.get("c"), str):
            kopien[eintrag["c"]] = eintrag
    return originale, kopien


def _append(journal: Path, eintrag: dict) -> None:
    with journal.open("a", encoding="utf-8") as datei:
        datei.write(json.dumps(eintrag, ensure_ascii=False) + "\n")


def set_aside(target: Path, journal: Path) -> Path:
    """*target* beiseitelegen, bevor ein Framework darüber kopiert wird.

    Liegt schon eine Sicherung, wird nichts angefasst (OSError): sie ist
    entweder das Original aus einem Lauf, den restore_all noch nicht
    zurücklegen konnte, oder eine fremde Datei -- beides darf nicht weg."""
    sicherung = backup_of(target)
    if sicherung.exists() or sicherung.is_symlink():
        raise FileExistsError(f"{sicherung.name} exists")
    _append(journal, {"o": str(target)})   # erst merken, dann verschieben
    os.replace(target, sicherung)
    return sicherung


def copies(journal: Path) -> dict[str, dict]:
    """Ziel -> Merkzettel-Eintrag jeder Kopie (die letzte gewinnt)."""
    return _read(journal)[1]


def note_copy(target: Path, source: Path, journal: Path) -> None:
    """Vor dem Kopieren: *target* wird eine Framework-Kopie von *source*."""
    _append(journal, {"c": str(target), "s": str(source), "m": source.stat().st_mtime})


def put_back(target: Path) -> None:
    """Sofort zurück (die Kopie darüber ist gescheitert)."""
    sicherung = backup_of(target)
    if sicherung.is_file():
        os.replace(sicherung, target)


def is_own_copy(target: Path, eintrag: dict, cut_short: bool = False) -> bool:
    """Liegt an *target* noch die Kopie aus dem Lauf? copy2 übernimmt die
    Zeit der Quelle -- ein Spiel-Update brächte eine neuere mit."""
    try:
        if abs(target.stat().st_mtime - float(eintrag.get("m", -1))) < 1:
            return True
        quelle = Path(str(eintrag.get("s", "")))
        if not quelle.is_file():
            return False
        if filecmp.cmp(target, quelle, shallow=False):
            return True
        # Abbruch mitten im Kopieren -- nur für Kopien, die nie fertig wurden;
        # eine fertige Kopie, die im Spiel gekürzt wurde, ist eine Änderung
        return cut_short and _anfang_von(target, quelle)
    except (OSError, TypeError, ValueError):
        return False


def _anfang_von(target: Path, quelle: Path) -> bool:
    """*target* ist ein vorderes Stück von *quelle* (Kopie abgebrochen)."""
    laenge = target.stat().st_size
    if laenge >= quelle.stat().st_size:
        return False
    with target.open("rb") as a, quelle.open("rb") as b:
        while laenge > 0:
            stueck = a.read(min(laenge, 1 << 20))
            if not stueck or stueck != b.read(len(stueck)):
                return False
            laenge -= len(stueck)
    return True


def restore_all(journal: Path, keep: set[str], errors: list[str]) -> bool:
    """Framework-Kopien entfernen und alle gemerkten Originale zurücklegen.

    Beim normalen Aufräumen hat das Manifest die Kopien schon entfernt, nach
    einem Abbruch liegen sie noch. In *keep*: die Datei im Spiel ist
    inzwischen neuer als die Kopie (z. B. ein Spiel-Update) -- sie bleibt,
    die alte Sicherung fällt weg. Dasselbe gilt ohne Manifest für jede echte
    Datei, die nach dem letzten Eintrag geschrieben wurde: der Lauf selbst
    schreibt nur Kopien mit der Zeit ihrer Quelle."""
    try:
        lauf_ende = journal.stat().st_mtime
    except OSError:
        return True
    originale, kopien = _read(journal)

    def spaeter(target: Path) -> bool:
        try:
            return (not target.is_symlink() and target.is_file()
                    and target.stat().st_mtime > lauf_ende + 1)
        except OSError:
            return False

    for ziel, eintrag in kopien.items():
        target = Path(ziel)
        if ziel in keep or target.is_symlink() or not target.is_file():
            continue
        # Was hier noch liegt, steht in keinem Manifest: nie fertig geworden
        if is_own_copy(target, eintrag, cut_short=True):
            try:
                target.unlink()
            except OSError as exc:
                errors.append(f"remove copy {target}: {exc}")
                return False
    for eintrag in originale:
        target = Path(eintrag)
        sicherung = backup_of(target)
        if not sicherung.is_file():
            continue
        try:
            if eintrag in keep or spaeter(target):
                sicherung.unlink()
                continue
            if target.is_symlink() or target.is_file():
                target.unlink()
            os.replace(sicherung, target)
        except OSError as exc:
            errors.append(f"restore {target}: {exc}")
            return False    # Merkzettel bleibt, nächster Versuch beim nächsten Aufräumen
    journal.unlink(missing_ok=True)
    return True
