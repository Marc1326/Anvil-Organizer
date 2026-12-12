# Plan: Jede Farbwahl in „leuchtend“ und „matt“ (Cyberpunk + Cyber-Red)

Stand: 12.12.2026 — **fertig, committet, Flatpak gebaut**

## Ziel (Marc, 12.12.)
Bisher gibt es kaum matte Farben, und matt ist für Marc angenehmer.
- Jede leuchtende Farbwahl bekommt eine matte Schwester, jede matte eine leuchtende.
- In den Einstellungen sind sie getrennt: eine Reihe **Leuchtend**, eine Reihe **Matt**.
- Gilt für die Designs **Anvil Cyberpunk** und **Anvil Cyber-Red**.

## Vorschlag

### Cyberpunk (Farbpaare)
Heute: 5 leuchtende (Neon, Klassisch, Matrix, Blutrot, Violett) + 3 matte (Nacht, Glut, Tiefsee).
„Nacht“ ist schon die matte Form von „Neon“ (Türkis + Pink, gedämpft).

| Leuchtend | Matt |
|---|---|
| Neon | Nacht (gibt es schon) |
| Klassisch (Gelb) | Klassisch matt **neu** |
| Matrix (Grün) | Matrix matt **neu** |
| Blutrot | Blutrot matt **neu** |
| Violett | Violett matt **neu** |
| Glut leuchtend **neu** | Glut (gibt es schon) |
| Tiefsee leuchtend **neu** | Tiefsee (gibt es schon) |

→ 7 leuchtend, 7 matt. Matte Farben gedämpft wie Nacht/Glut/Tiefsee: weniger Sättigung, nie heller als
die leuchtende Schwester; dunkler nur so weit, wie die Lesbarkeit (Kontrast ≥ 4,5) es erlaubt.

### Cyber-Red (Varianten)
Heute: Klassik, Rot, Türkis, Ruhig, Gelb (leuchtend) + Matt (= Klassik in matten Farben).

| Leuchtend | Matt |
|---|---|
| Klassik | Klassik (= heutiges „Matt“) |
| Rot (B, mit gelben Linien) | Rot **neu** (ganz ohne Gelb: keine Linien, aktives Profil türkis — Marc 12.12.) |
| Türkis | Türkis **neu** |
| Ruhig | Ruhig **neu** |
| Gelb | Gelb **neu** |

→ 5 leuchtend, 5 matt. Eine eigene leuchtende „Matt“-Variante wäre fast gleich wie Klassik, deshalb entfällt sie.

### Einstellungen
- Eine Überschrift (Farbpaar/Variante), darunter zwei Reihen, links beschriftet mit „Leuchtend“
  und „Matt“, bei beiden Designs gleich aufgebaut. Die matten Knöpfe heißen wie ihre leuchtenden
  Schwestern (die Reihe sagt „Matt“); in den Tabellen oben steht „matt“ nur zur Erklärung.
- Gespeicherte Wahl bleibt erhalten: wer heute „Matt“ (Cyber-Red) hat, bekommt „Klassik matt“.
- Neue Namen in allen 7 Sprachen.

## Warnungen
- Keine neuen Programme oder Abhängigkeiten, nichts für die Veröffentlichung zu beachten.
- Das Einstellungs-Fenster wird etwas höher (eine Reihe mehr bei Cyber-Red).

## Schritte
1. Vorschau-Bild aller Farben (leuchtend + matt) für Marc — erst wenn er es sehen will.
2. Farben + Umstellung der gespeicherten Wahl, Einstellungs-Reihen, 7 Sprachen.
3. Tests, Prüfer, Doku (Wiki, CHANGELOG), Commit, Flatpak.

## Fragen an Marc (beantwortet 12.12.)
1. Aufteilung passt — ja.
2. Vorschau-Bild — nein, gleich bauen.

## Stand
- [x] GO von Marc (12.12.), ohne Vorschau-Bild
- [x] Cyberpunk: 7 + 7 Paare (`MODERN_CYBER_BRIGHT_PAIRS`/`MODERN_CYBER_DARK_PAIRS`, `pair_label_key()`).
  Neue matte Farben: Klassisch `#a38c28`, Matrix `#3ea357`, Blutrot `#da5c5c`, Violett `#9e78d8`
  (Zweitfarbe Petrol `#1a9aa6`); neue leuchtende: Glut `#ff8a1f`, Tiefsee `#4d8dff` (+ Türkis).
  Matte erfüllen die Lesbarkeit von Nacht/Glut/Tiefsee (Helligkeit < 0,3, Kontrast ≥ 4,5).
- [x] Cyber-Red: 5 + 5 Varianten, matte aus der leuchtenden abgeleitet (`_matt()`, „AKTIV“ bleibt
  leuchtend); `matte` → `classic_m` beim Lesen; Rot matt ist ganz ohne Gelb (Nachtrag 12.12., Marc).
- [x] Einstellungen: zwei Reihen „Leuchtend“/„Matt“ im Raster, Schwester genau darunter; Knöpfe
  schmaler (`#accentCard[twin="true"]`), passt in allen 7 Sprachen (Russisch 969 px ≤ 1000).
- [x] Sprachen: `settings.row_bright`, `settings.row_matte` neu, `settings.red_matte` entfernt.
- [x] Tests: 208 grün in den Design-Dateien (neu: Schwestern, Raster, Umstellung, Breite je Sprache)
- [x] Prüfrunde 1: Code 4 + Architektur 5 → behoben (Blutrot matt war nach `_is_pink` pink und wie
  Violett matt heller als die Schwester → neue Farben + Tests „keine Hauptfarbe pink“, „matt
  gedämpfter“; Kommentare/Plan/Testname). **Bewusst nicht geändert:** Cyber-Red `red_m` (#ca626e)
  hat auf der eigenen 14-%-Fläche (Hover, Menüauswahl) Kontrast 4,35 statt 4,5 — das ist Marcs
  bisherige „Matt“-Farbe, er sagte „lasse alles wie es ist“.
- [x] Prüfrunde 2: Code 0 + Architektur 0
- [x] Ganze Testsammlung: 3118 grün, 3 übersprungen
- [x] Commit, Flatpak
- [ ] Praxistest durch Marc
