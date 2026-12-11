# Plan: Crash-Helper – Frühwarnung („Risse“) und Vorschläge

**Stand:** 11.12.2026 – GO (Empfehlungen 1a, 2a, 3a). Gebaut, Prüfer laufen.
**Für wen:** Marc, später alle Nutzer (Cyberpunk 2077).
**Grundlage:** Crash-Helper bis `4bb56ff` (beta).

## Ziel

Der Crash-Helper soll Mods finden, die **Probleme machen, bevor** das Spiel abstürzt – wie ein Riss im Glas,
den man sehen kann, bevor es zerbricht. Zu jedem Riss macht er **Vorschläge mit Knöpfen**:
Mod ausschalten, Update suchen, Voraussetzung einschalten, Reihenfolge ändern, Halbieren.

Keine KI im Crash-Helper (Marc: „du bist auch nicht eingebaut“ – bei Fragen fragt Marc mich direkt).

## Was gemessen wurde (11.12., nur gelesen)

- **Der Absturz von 17:04:** „Hotscenes Add-on“ hat um 16:59 **18 Fehler** beim Umbau der Spielwelt
  gemeldet (ArchiveXL, `[WorldStreaming] … The target node #147 has type … but …`). Das ist der sichtbare
  Riss – 5 Minuten vor dem Absturz. Der Crash-Helper hatte die Zeilen, hat aber nicht gewarnt:
  - Beweise zählen heute nur 2 Minuten vor dem Absturz (`EVIDENCE_WINDOW = 120`).
  - „Fehler-Flut“ erst ab 30 gleichen Meldungen (`SPAM_COUNT = 30`) – 18 reichten nicht.
  - In den 4 sauberen Spielen davor gab es diesen Fehler **nicht** → er war neu.
- **Dauerrauschen:** TweakXL meldet in **jedem** Spiel ~200 Zeilen „Ambiguous definition“ (47 verschiedene).
  Das ist kein Riss, sonst gäbe es ständig Fehlalarm → wird als „immer schon da“ erkannt und leise gezeigt.
- **Fehlende Dateien:** ArchiveXL „Patch resource … doesn't exist“ (z. B. `zenitex_core`, `arman3_hangout_romances`)
  in jedem Spiel – heute keiner Mod zugeordnet („?“).
- **CET-Fehler:** „Dismemberment Settings“ meldet `attempt to index a nil value` in 3 sauberen Spielen → nicht absturzgefährlich.
- **Skript-Konflikt:** redscript meldet 2× „this method replacement overwrites a previous annotation“
  (`responsive_npcs` überschreibt eine fremde Änderung an `VehicleComponent` / `ReactionManagerComponent`).
  Der Log nennt nur **eine** der beiden Mods – die andere findet man, indem man die `.reds`-Dateien der Mods durchsucht.
- **Nur 5 von 33 gesicherten Sitzungen haben Logs.** Die Messung ist also klein. Die Regeln müssen vorsichtig sein.

## Wie es funktionieren soll

1. **Nach jedem Spiel** (auch ohne Absturz) liest der Crash-Helper die Logs wie heute.
2. **Riss-Regeln** – je Fehlerart eine Stärke:

   | Fehlerart | Beispiel | Stärke |
   |---|---|---|
   | Spielwelt-Umbau passt nicht (ArchiveXL WorldStreaming) | Hotscenes | **hoch** |
   | Plugin passt nicht zur Spielversion (RED4ext) | gibt es schon | **hoch** |
   | Skript lässt sich nicht übersetzen / Klasse fehlt (redscript) | – | **hoch** |
   | Zwei Mods ändern dieselbe Spielfunktion (redscript) | responsive_npcs | mittel |
   | Mod-Fehler in CET (Lua) | Dismemberment Settings | niedrig |
   | Fehlende Datei / Spieländerung schlägt fehl (ArchiveXL, TweakXL) | zenitex | niedrig |

3. **Neu oder schon immer?** Ein Riss gilt als **neu**, wenn er im letzten sauberen Spiel nicht da war.
   Neue Risse werden laut gezeigt, alte („immer schon da, kein Absturz“) leise unter „Dauerrauschen“.
4. **Welche Mod?** Zuordnung wie heute über Dateinamen (`.xl`, `.archive`), Skript-Ordner, CET-Ordner.
   Neu: Pfade in Fehlermeldungen (z. B. `zenitex_core`) mit den Dateien der Mods vergleichen.
   Klappt das nicht, steht „Mod unbekannt“ mit der Logzeile da – **nicht raten**.
5. **Beim Absturz:** Ein **neuer hoher Riss im selben Spiel** zählt als Beweis, auch wenn er länger als
   2 Minuten her ist. Hotscenes wäre am 11.12. so der Verdächtige gewesen („5 Min vor dem Absturz: 18 Fehler beim Spielwelt-Umbau“).

## Vorschläge (je nach Riss)

| Vorschlag | Wann | Knopf |
|---|---|---|
| **Mod ausschalten** | hoher Riss, Mod bekannt | „Mod ausschalten“ – mit Rückfrage und Sicherung |
| **Update suchen** | Mod älter als die Spielversion oder Update bekannt | „Nexus-Seite öffnen“ / Anvils Update-Knopf |
| **Voraussetzung fehlt** | Skript-/Klassenfehler, Voraussetzung laut Nexus aus oder nicht installiert | „Voraussetzung einschalten“ bzw. „Auf Nexus öffnen“ |
| **Andere Reihenfolge / eine aus** | zwei Mods ändern dieselbe Spielfunktion | „Zur Mod springen“ (beide) – Hinweis, welche gewinnt |
| **Halbieren** | Absturz ohne sichtbaren Riss | gibt es schon |

„Reihenfolge“ nur, wenn der Log **beide** Mods belegt – sonst kein Vorschlag (bei Cyberpunk entscheidet
oft der Dateiname, nicht die Liste – siehe Augen-Mods 12.08.).

## Entscheidungen für Marc

1. **Wo stehen die Risse?**
   - a) In „Gesundheit“ als eigener Block „Frühwarnung“, dazu die Markierung „Riss“ auf der Mods-Seite. **← Empfehlung** (kein neuer Menüpunkt)
   - b) Eigene Seite „Frühwarnung“ in der Seitenleiste.
2. **Glocke nach einem Spiel ohne Absturz?**
   - a) Ja, aber nur bei einem **neuen hohen** Riss. **← Empfehlung** (sonst nervt es)
   - b) Nein, nur im Crash-Helper anzeigen.
3. **Knöpfe, die etwas ändern** („Mod ausschalten“, „Voraussetzung einschalten“)?
   - a) Ja, mit Rückfrage und vorher Sicherung (wie beim Halbieren). **← Empfehlung**
   - b) Nein, nur Tipps – du schaltest selbst.

## Warnungen (bitte lesen)

- **Veröffentlichung:** Nichts zusätzlich zu installieren, läuft ohne Internet, schickt nichts weg.
  Funktioniert nur mit den Log-Mods, die du sowieso hast (ArchiveXL, TweakXL, redscript, CET, RED4ext).
- **„Ändert nichts“ stimmt dann nicht mehr:** Unten links steht heute „Ändert nichts an Spiel oder Mods – außer beim
  Halbieren“. Mit 3a ändern die Knöpfe auch etwas → der Satz wird angepasst (7 Sprachen).
- **Fehlalarme:** Ein Riss heißt „kann Probleme machen“, nicht „ist schuld“. Darum die Texte vorsichtig, und
  Dauerrauschen leise. Mit nur 5 Sitzungen mit Logs ist die Messung klein – nach dem Bau nachmessen, sobald mehr Spiele da sind.
- **Tests ohne echte Mod-Namen:** Die Tests kommen auf GitHub. Ich nehme erfundene Mod-Namen, nicht „Hotscenes“ & Co.
- **Aufwand:** mittel (neuer Kern-Baustein, Fenster-Anpassung, Texte in 7 Sprachen, Wiki). Kein Umbau anderer Bereiche von Anvil.

## Schritte (nach GO, alles am Stück)

1. Kern (ohne Qt): neues Modul `anvil/core/crash/cracks.py` – Riss-Regeln (baut auf `knowledge.py` auf),
   „neu oder schon immer“ gegen das letzte saubere Spiel, Stärke, Zuordnung zur Mod.
2. Zuordnung verbessern: Pfade aus Fehlermeldungen gegen die Dateien der Mods; redscript-Konflikt: die zweite Mod über ihre `.reds`-Dateien finden.
3. Diagnose: neuer hoher Riss im selben Spiel zählt als Beweis.
4. Vorschläge als Aktionen mit Knöpfen (je nach Antwort 3: Mod aus / Voraussetzung an über Anvils normalen Weg, mit Sicherung).
5. Fenster: Block „Frühwarnung“ (bzw. eigene Seite), Markierung „Riss“, Glocke (je nach Antwort 1 und 2).
6. Texte in 7 Sprachen (ru „Вы“), Wiki Abschnitt 6f.
7. Tests (erfundene Namen, nachgebaut nach den echten Logzeilen), Fehlerproben, echte Daten nachmessen (nur lesen).
8. Prüfer (Code + Architektur) bis null Befunde, alle Tests, Start-Test, Commit. Kein Push, kein Flatpak ohne Marc.

## Was ich von Marc brauche

- Antworten auf die Fragen 1–3 und ein **GO**.
- Später: ein paar Spiele mit Absturz **und** ohne, damit mehr Logs zum Nachmessen da sind.

## Stand

- [x] Gemessen (11.12.), Plan geschrieben
- [x] GO 11.12. – Marc hat ohne Antworten „go“ gesagt → meine Empfehlungen 1a, 2a, 3a
- [x] Kern `anvil/core/crash/cracks.py`, Regel `script_conflict`, redscript-Folgezeilen in `logs.problem_lines`
- [x] Zweite Mod beim Skript-Konflikt (echte Daten: responsive npcs ↔ Enhanced Vehicle System / NIGHT CITY ALIVE)
- [x] Urteil + Verdächtiger auch vor 120 s (echte Daten: 17:04-Absturz → Hotscenes Add-on, Riss 5 Min. vorher)
- [x] Gesundheit (Frühwarnung + Dauerrauschen), Markierung „Riss“, Knöpfe mit Rückfrage + Sicherung, Glocke
- [x] Texte 7 Sprachen, Seitenleisten-Hinweis neu, Wiki (Nutzerseiten + ARCHITEKTUR 6f)
- [x] Tests `tests/test_crash_help_cracks.py` (29), Gegenproben 17/17 gefangen
- [x] Prüfer Runde 1: Code 12, Architektur 6 Befunde – alle behoben (Gegenproben 27/27)
- [ ] Prüfer bis null Befunde, ganze Testsuite, Commit

## Abweichungen vom Plan (bewusst)

- **Pfad-Abgleich (Schritt 2):** Meldungen wie „zenitex_core … doesn't exist“ nennen eine Datei, die
  es nicht gibt – sie gehört also zu keiner Mod. Zugeordnet wird weiter über `ModLocator` (Dateinamen,
  Ordner, Log-Quelle); was dort nicht passt, bleibt „Mod unbekannt“ (nie raten).
- **Skript-Konflikt:** statt „Zur Mod springen (beide)“ mit Hinweis, wer gewinnt: zwei Knöpfe
  „… ausschalten“ (je Mod) plus „In Anvil zeigen“. Wer gewinnt, steht nicht verlässlich im Log.
- **Ohne sauberes Spiel davor** gilt nichts als neu (kein Verdacht, keine Glocke), eigener Text.
- **Voraussetzung einschalten** nur, wenn genau eine Fassung der Nexus-Mod installiert ist.
  Als nötig gilt jede Notiz mit „requir…“ ohne „optional“ (Autoren schreiben „Hard Requirement“);
  leere Notizen zählen nicht.
