# Plan: Alle Mods im Trenner aktivieren

Stand: 12.12.2026 – GO erhalten, gebaut (Code, 7 Sprachen, 3 Tests, Wiki). Prüfer Runde 1: 8 Befunde, alle behoben (Trenner-Kinder bis zum nächsten Trenner statt child_count, geteilte Mods zählen nicht, nur Geschaltetes an _after_own_toggle, Frage nennt nur Mods, die noch aus sind, und kommt nicht, wenn alles an ist, Italienisch „tutte“). 7 Tests.

## Warum
Marc wollte nur die Mods im Trenner „Gang-Rache“ anschalten. Er nahm „Alle Mods → Aktiviere alle“.
Das schaltet aber alle Mods im ganzen Profil an. 23 Mods waren aus Versehen an, das Spiel konnte
die Skripte nicht mehr übersetzen. Ein Knopf nur für den Trenner fehlt.

## Was gebaut wird
1. Rechtsklick auf einen Trenner oder Unter-Trenner zeigt zwei neue Einträge:
   - „Aktiviere alle im Trenner“
   - „Deaktiviere alle im Trenner“
   (passt zu den vorhandenen „Aktiviere Ausgewählte“ / „Deaktiviere Ausgewählte“)
2. Beim Trenner zählen alle seine Mods, auch die in seinen Unter-Trennern.
   Beim Unter-Trenner nur dessen eigene Mods.
3. Sind mehrere Trenner gewählt, gilt es für alle gewählten.
4. Es gelten dieselben Regeln wie bei „Aktiviere Ausgewählte“:
   - Mods, die aus Default geteilt sind, bleiben unberührt (die schaltet man nur in Default).
   - Fremde Mods (liegen direkt im Spielordner) werden richtig über ihren Dateinamen geschaltet.
   - Danach: modlist speichern, Teilen an andere Profile weitergeben, neu deployen.
5. Auch Mods, die gerade durch einen Filter versteckt sind, zählen mit (es heißt ja „alle im Trenner“).
6. Unten in der Statusleiste steht kurz, wie viele Mods geschaltet wurden.
7. Neue Texte in allen 7 Sprachen (de, en, es, fr, it, pt, ru).

## Technik
- Kinder eines Trenners liefert schon `ModListModel._get_separator_children()`.
- Schalten über die vorhandene `_ctx_enable_selected()` – keine zweite Schalt-Logik.
- Dateien: `anvil/_mainwindow/mod_context_menu.py` (606 Zeilen), `anvil/_mainwindow/mod_actions.py`
  (563 Zeilen), `anvil/locales/*.json`. Beide bleiben unter 800 Zeilen.
- Gilt in beiden Aufbauten (Klassik und Cyberpunk), weil beide dasselbe Rechtsklick-Menü nutzen.
- Keine BG3-Änderung: BG3 nutzt die normale Liste, die vorhandene BG3-Behandlung in
  `_ctx_enable_selected()` bleibt wie sie ist.

## Tests
- Trenner mit 3 Mods: nur diese 3 gehen an, Mods im nächsten Trenner bleiben aus.
- Trenner mit Unter-Trenner: dessen Mods gehen mit an.
- Unter-Trenner allein: nur seine Mods.
- Geteilte Mod im Trenner bleibt unverändert.
- Deaktivieren genauso.
- Menü: Einträge nur bei Trennern, nicht bei normalen Mods.

## Danach
- Volle Testsammlung, Prüfer, Wiki-Eintrag, Commit auf beta, Flatpak bauen. Nicht pushen.

## Warnungen
- Keine für eine Veröffentlichung: nichts zusätzlich zu installieren, läuft überall gleich.

## Entscheidung Marc (GO)
- „Aktiviere alle“ (ganzes Profil) fragt vorher „Wirklich alle Mods … aktivieren? N Mods sind noch aus …“, Standard-Knopf Nein.
- „Deaktiviere alle“ fragt nicht (nicht verlangt).
