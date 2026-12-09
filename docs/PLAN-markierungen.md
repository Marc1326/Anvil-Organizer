# Plan: Eigene Markierungen für Mods

Stand: 09.12.2026 · Für: Marc und später alle Nutzer · Status: **wartet auf GO**

## Was Marc will
„es gibt aber eine Funktion für Makierungen. Was vielleicht besser aussehen würde wenn ein passendes Icon
genommen würde … wie setze ich eigentlich eine Makierung“, danach „ja schreib den Plan“.

## Wie es heute ist (gemessen)
- Die Spalte „Markierungen“ (`COL_MARKERS`) gibt es. Gefüllt wird sie nur automatisch: „≡“ bei
  „Dateinamen nicht ändern“ (Cyberpunk), siehe `anvil/models/_mod_list_model/rows.py:238`.
- Selbst setzen kann man nichts. Darum stehen meine 57 Übersetzungs-Pakete in Kategorie 18
  („DE-Kopie: nach Update neu bauen“).
- Bei einem zugeklappten Trenner zeigt die Spalte eine Fahne, wenn eine Mod darunter eine Markierung hat
  (Einstellung 8, `mod_list_model.py:373`). Das gilt dann auch für die neuen Markierungen.

## Wie es danach aussieht
```
Rechtsklick auf Mod(s)
 └ Markierung ▸   ┌──────────────────────┐
                  │ 文A  Übersetzung      │
                  │ ⚑   Fahne            │
                  │ ★   Stern            │
                  │ !   Achtung          │
                  │ ──────────────────── │
                  │ Markierung entfernen │
                  └──────────────────────┘
```
- Das Symbol erscheint in der Spalte „Markierungen“. Fährst du mit der Maus darüber, steht der Name dort
  („Übersetzung“ …).
- Das geht für eine Mod und für mehrere auf einmal. Trenner bekommen keine Markierung.
- Gespeichert wird sie in der `meta.ini` der Mod (`[General] marker = translation`). Sie gilt deshalb in
  allen Profilen, und eine Sicherung nimmt sie mit.
- Nach Markierung sortieren geht über die Spalte, wie bei den anderen Spalten auch.
- Die Symbole sind eigene SVG-Dateien in `anvil/styles/icons/markers/`, in festen Farben, die auf Dunkel,
  Hell und Cyberpunk lesbar sind (Übersetzung türkis, Fahne rot, Stern gelb, Achtung orange).
- „≡“ für „Dateinamen nicht ändern“ bleibt, wie es ist. Hat eine Mod beides, stehen Symbol und „≡“ nebeneinander.

## Entscheidungen (meine Vorschläge, Marc bestätigt mit GO)
1. **Eine Markierung pro Mod**, nicht mehrere. Wer eine neue wählt, ersetzt die alte. So bleibt die
   Spalte schmal und eindeutig.
2. **Vier feste Symbole** (Übersetzung, Fahne, Stern, Achtung). Eigene Bilder oder Texte gibt es nicht.
   Das kann später kommen, wenn jemand danach fragt.
3. **Meine 57 Übersetzungs-Pakete:** Sie bekommen „Übersetzung“. Kategorie 18 nehme ich bei ihnen wieder
   weg und lösche sie auch aus `categories.json`. Vorher lege ich eine Sicherung an, und Spiel und Anvil
   müssen aus sein.
4. **BG3 bleibt unberührt** (eigene Liste, Regel aus CLAUDE.md). Dort gibt es kein Markierungs-Menü.

## Schritte
1. Tests zuerst: Lesen und Schreiben von `marker` in `meta.ini`, Anzeige (Symbol und Tooltip), Sortieren,
   Menü für eine und mehrere Mods, Entfernen, Trenner ohne Menü, Fahne am zugeklappten Trenner.
2. `ModEntry` bekommt das Feld `marker` (aus `meta.ini`), `ModRow` reicht es durch.
3. Die Spalte zeigt das Symbol (`DecorationRole`) und den Tooltip, die Sortierung berücksichtigt es.
4. Rechtsklick-Menü „Markierung ▸“ schreibt über `write_meta_ini` (das liest vorher die Datei, andere
   Einträge bleiben also erhalten) und lädt die Liste neu.
5. Vier SVG-Symbole, neue Texte in **allen 7** Sprachen (de, en, es, fr, it, pt, ru).
6. Volle Tests, `./restart.sh` mit Blick ins Log, Prüfer bis 0 Befunde, CHANGELOG (englisch),
   ARCHITEKTUR.md im Wiki, Commit.
7. Danach meine Daten: Sicherung, Spiel und Anvil prüfen (das Skript **bricht ab**, wenn eins läuft),
   57 Pakete auf „Übersetzung“ setzen, Kategorie 18 entfernen.
8. Flatpak aus einer sauberen Kopie bauen (`git archive HEAD`). Das passiert nur, wenn du es willst.

## Hinweise für Marc
- **Veröffentlichung:** Niemand muss etwas zusätzlich installieren. Es läuft überall gleich. Die
  Markierung steht in der `meta.ini` der Mod, und dort bleibt sie auch bei älteren Anvil-Versionen
  stehen; die zeigen sie nur nicht an.
- **Risiko:** Gering. Angefasst wird nur der eine Eintrag in der `meta.ini`. Bei Schritt 7 gibt es eine
  Sicherung, und dort ist die Reihenfolge der Mods egal.
- **Dateigrößen:** `mod_list_model.py` hat 616 Zeilen, `mod_context_menu.py` 620. Das Menü kommt in eine
  eigene kleine Datei, damit beide unter 800 bleiben.
