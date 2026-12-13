# Plan: Mods schnell nach oben (13.12.)

## Marcs Wunsch
Neue EBB-Körper-Mods landen immer unten. Nach oben ziehen dauert ewig, weil die Liste beim Ziehen
sehr langsam scrollt. GO von Marc 13.12. für 1, 2 und 3a.

## Gebaut
1. Rechtsklick → „Ganz nach oben“ / „Ganz nach unten“ (auch mehrere; ein Trenner nimmt seine Mods
   mit). Intern wie Hinziehen (`dropMimeData` an Zeile 0 bzw. vor die fremden Zeilen). Gesperrt,
   wenn die Liste nach einer Spalte sortiert ist.
2. Ziehen: am Rand scrollt die Liste schneller, je näher die Maus am Rand ist (bis zu einer
   Viertel-Seite alle 25 ms, `auto_scroll_speed`). Vorher waren es höchstens 5 Pixel alle 50 ms.
3. Einstellung „Neue Mods oben einfügen“ (Einstellungen → Mod-Liste, `ModList/new_mods_top`):
   ohne Auswahl kommen neue Mods direkt UNTER den Auffang-Trenner statt an sein Ende, mehrere in
   ihrer Reihenfolge. Ein neu angelegter Auffang-Trenner kommt dann oben hin.
   **Marc:** einmal den Auffang-Trenner per Rechtsklick „Ganz nach oben“ schieben.

## Stand
- [x] Code, Tests (tests/test_mods_nach_oben.py), 7 Sprachen
- [x] Prüfer (2 Runden, 0 Befunde), Commit, Flatpak

## Bewusst so (Prüfer Runde 1)
- BG3: kein „Ganz nach oben/unten“.
- Ein Update landet nie oben (bleibt bei der alten Regel).
- Collections und unbekannte Ordner beim Einlesen bleiben am Ende (eigene Reihenfolge).
- Auswahl aus Trenner + Mods: nur die Mods wandern – wie beim Ziehen.
