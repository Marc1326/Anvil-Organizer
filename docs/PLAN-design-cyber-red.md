# Plan: neues Design „Anvil Cyber-Red“ (nach dem Crash-Doctor-Bild)

Stand: 11.12.2026 — **fertig, committet, Flatpak gebaut, von Marc getestet (12.12.)**

## Ziel
Ein viertes Design neben Dunkel, Hell und Cyberpunk. Die Farben kommen aus Marcs Bild „CRASH DOCTOR“
(warmes Schwarz-Rot, Rot, Türkis, Gelb, Weiß). Darin sechs Farbverteilungen **A–F** zum Auswählen.
Für: alle Nutzer (kommt mit dem nächsten Update).

Vorlagen (echte Anvil-Bilder): `docs/vorlagen-theme/0-uebersicht-verteilung.png`, einzeln `verteilung-A.png` … `-F.png`.

## Entscheidungen (von Marc, 11.12.)
1. Alle sechs Vorlagen kommen rein.
2. B: alle Knöpfe türkis, keiner weiß; aktives Profil gelb (Rahmen + „AKTIV“).
3. Gelbe Trennlinien zwischen den Bereichen (oben/unten, Downloads/Frameworks, Profile/Leiste,
   Leiste/Mods, Mods/Details) — **nur bei B („Rot“)**. Korrektur 11.12. abends: „bei allen sechs“ war
   ein Missverständnis; Marc sah beim Vorlagen-Wechsel das Gelb stehen bleiben. Die anderen fünf
   trennen wie Cyberpunk (dunkle Lücken, meine Empfehlung a).

## Die sechs Verteilungen

| | Titel | Rahmen oben | Schalter | Knöpfe | Zweitknöpfe | Check-in | Zahl 465/465 | Auswahl |
|---|---|---|---|---|---|---|---|---|
| A wie das Bild | türkis | rot | türkis | weiß | grau | rot | gelb | rot |
| B | rot | rot | rot | türkis | türkis | rot | türkis | rot (Profil gelb) |
| C | türkis | türkis | türkis | türkis | rot | gelb | gelb | türkis |
| D ruhig | grau | grau | türkis | weiß | grau | rot | gelb | weiß |
| E | gelb | gelb | gelb | türkis | rot | gelb | türkis | gelb |
| F = A matt | | | | | | | | |

Gemeinsamer Grund (gemessen): Hintergrund `#09090b`, Kasten `#140c11`, Feld `#1a1016`, Kopfleiste `#060508`,
Linie `#2c2227`, Schrift `#f3eae8`, Nebentext `#b8a0a5`, blass `#70494d`, OK türkis `#60f5ff`,
Warnung gelb `#f2e600`, Fehler rot `#ff5c5c`. Matt: Rot `#ca626e`, Türkis `#4fa9b8`, Gelb `#c9a92a`.

## So baue ich es
- `cyber_red.py`: Grundfarben und Tabelle der sechs Varianten; `dark_theme.py`: Design `MODERN_THEME_RED`, `_red_palette()`.
  Jede Verteilung liefert eigene Farb-Namen pro Rolle (Titel, Rahmen, Schalter, Knopf, Zweitknopf,
  Start, Zahl, Auswahl, Menü, Profil); Trennlinien nur bei B (`LINES`).
- Es nimmt den **Kästen-Aufbau und die eckigen Ecken von Cyberpunk** mit (wie in den Vorlagen).
  Dazu kommen `anvil-cyber-red.qss` (Rollen-Farben), `anvil-cyber-red-layout.qss` (nur Kästen-Aufbau) und
  `anvil-cyber-red-lines.qss` (nur Kästen-Aufbau und B), die hinten angehängt werden. **Cyberpunk selbst bleibt unverändert.**
- Eigener Symbol-Ordner `anvil/styles/modern/cyber-red/` (Häkchen, Schalter, Pfeil in passenden Farben).
- Einstellungen → Design: vierter Knopf; darunter die sechs Verteilungen mit kleinem Farbbild
  (wie heute die Cyberpunk-Farbpaare). Gespeichert als eigene Einstellung (`style/red_variant`).
- `layout_mode.py`: auch das neue Design nutzt den Kästen-Aufbau.
- „Hell“-Knopf oben: aus dem neuen Design geht es nach Hell (wie bei Cyberpunk).
- „AKTIV“ bekommt eine eigene Rolle (wie in den Vorlagen: türkis, bei B gelb). Die hellblauen Striche am
  Rollbalken bleiben: das ist die Standardfarbe von Trennern ohne eigene Farbe, keine Design-Farbe.
- „Aus Default geteilt“ bekommt eine eigene Rolle (Rot), damit es nie wie Konflikt, Fehler oder Text aussieht.
- Texte (Design-Name + 6 Verteilungs-Namen) in allen 7 Sprachen.
- Tests: jede Verteilung lädt ohne leere `{{…}}`, Einstellung wird gespeichert/geladen, Wechsel hin und zurück.
- Am Ende: Prüfer, Starttest, Commit, Flatpak bauen.

## Warnungen
- **Veröffentlichung:** nichts Neues zu installieren, läuft überall gleich (nur Qt-Farben). Kommt mit
  dem normalen Update.
- **Ältere Anvil-Version:** Wer das neue Design wählt und dann eine alte Version startet, landet
  automatisch bei „Anvil Dunkel“. Kein Datenverlust.
- **Mittlerer Aufwand:** etwa 8–10 Dateien. Unsere Mods und Profile werden **nicht** angefasst.

## Antworten von Marc (11.12.)
1. Name: **„Anvil Cyber-Red“** — auch im Deutschen so (in allen Sprachen gleich).
2. Varianten: A „Klassik“, B „Rot“, C „Türkis“, D „Ruhig“, E „Gelb“, F „Matt“ (werden übersetzt).

## Stand
- [x] Vorlagen gebaut und von Marc ausgewählt
- [x] Name + Varianten-Namen geklärt
- [x] GO (11.12.)
- [x] Gebaut: cyber_red.py, anvil-cyber-red.qss, Symbole cyber-red/, Einstellungen (4. Karte + 6 Varianten), Hell-Knopf, Neustart-Hinweis, 7 Sprachen, CHANGELOG, Wiki
- [x] Tests: 3048 grün (ganze Sammlung), neue Datei tests/test_theme_cyber_red.py
- [x] Prüfrunde 1: Code 6 + Architektur 10 Befunde, alle behoben (Berichte docs/workflow/review-cyber-red-*-r1.md)
- [x] Prüfrunde 2: Code 2 (Auswahl wie „geteilt“ → `row_select` neutral hell; Linie am offenen
  Filter-Panel fehlte) + Architektur 1 (Wiki) — behoben
- [x] Prüfrunde 3: Code 1 (zwei gelbe Linien bei zugeklapptem Filter-Panel) — behoben, Architektur 0
- [x] Prüfrunde 4: Code 2 + Architektur 2 (FilterPanel malt selbst kein QSS → Linie jetzt an
  `#filterPanelBody`, Test mit echtem Bild) — behoben
- [x] Prüfrunde 5: Code 1 (Test aufgeräumt) + Architektur 2 (Griff-Test strenger) — behoben
  (Berichte docs/workflow/review-cyber-red-*-r2…r5.md)
- [x] Prüfrunde 6: Code 0 + Architektur 1 (Wiki 8c/QSS-Kommentar → fester Filter-Splitter;
  Pixeltest legt das Panel vor dem Stylesheet an) — behoben
- [x] Ursache der 6 roten `test_default_kopplung`-Tests gefunden: Sie fragen „Spiel läuft?“, das
  echte Cyberpunk lief → Warnfenster wartet auf Klick → Abbruch nach 120 s. Nicht Cyber-Red.
- [x] Prüfrunde 7: Code 0 + Architektur 1 (Plan-Stand) — behoben; Prüfrunde 8: Architektur 0
- [x] Ganze Sammlung: 3053 grün, 3 übersprungen (ohne die 3×2 Kopplungs-Tests, die bei laufendem
  Spiel hängen — siehe oben; vorher ohne Spiel grün)
- [x] Commit
- [x] Flatpak gebaut (11.12.)
- [x] Gelb nur bei B: gebaut (`LINES`, `variant_lines()`, eigene Datei `anvil-cyber-red-lines.qss`),
  Test `test_gelbe_linien_nur_bei_b` (vorher 5 rot); Prüfer 3 Textbefunde → behoben, Commit, Flatpak neu
- [x] Marcs Meldungen 11.12. abends (gelbe Linien bleiben, Farbwechsel ~10 s): am 12.12. nach
  erneutem Test bei Marc weg — alles ok, Wechsel schneller, Farben wechseln. Vermutlich lief vorher
  noch das alte Flatpak. Kein weiterer Code nötig.
- [x] Praxistest durch Marc (12.12.): Designs und Varianten ok
- [ ] Vorschlag (eigener Bugfix, Marc fragen): Hauptfenster-Tests vom echten „Spiel läuft?“ trennen
