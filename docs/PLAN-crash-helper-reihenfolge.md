# Plan: Crash-Helper prüft die Reihenfolge der Mods (Cyberpunk)

Stand: 12.12.2026 — **GO erhalten, wird gebaut**

## Ziel (Marc, 12.12.)

Der Crash-Helper soll unter „Mods“ erkennen, welche Mods falsch geladen werden:
Kopf unsichtbar, Beine/Füße falsch und Ähnliches. Er erklärt kurz, **warum** es nicht
geht und **wie** es richtig wäre. Ist das Spiel zu, sortiert ein Knopf die Mods richtig.
Er soll auch die speziellen Regeln von AnruiMurasaki kennen.

Für wen: erst Marc, später alle Nutzer (Regeln kommen mit Anvil mit).

## Was ich vorher gemessen habe (echte Daten, 12.12.)

1. **Anvil kann in die Archive schauen.** Die Liste in jedem `.archive` enthält pro Datei
   eine Prüfsumme des Pfads (FNV1a64). Ich habe nachgerechnet: Die Prüfsumme von
   `base\characters\common\player_base_bodies\appearances\l0_000_fpp__full.app` steht
   wirklich im Archiv von „Vanilla - Togglable Feet FemV“. Damit erkennt Anvil wichtige
   Dateien (Kopf, Körper, Füße, Augen) **beim Namen**, ohne fremdes Programm.
2. **In Anvil entscheidet die Liste.** Anvil setzt beim Ausrollen eine Zahl vor jedes
   Archiv (`408_…`). Die oberste Mod bekommt die kleinste Zahl und gewinnt. Darum genügt
   zum Sortieren: Mods in Anvils Liste verschieben. Die Vorsilben der Modder (`0_`, `zz_`,
   `#`) zählen bei Anvil nicht. Ausnahme: Mods mit „Dateinamen nicht ändern“.
3. **Jedes Profil hat seine eigene Reihenfolge.** Sortieren ändert nur das offene Profil.
4. **Was bei dir wirklich los ist** (Streit um dieselben Dateien, aktive Mods):
   - Vanilla: 512 aktive Mods, 60 Paare im Streit. ebb: 467 Mods, 53 Paare.
   - Viele Paare sind **mehrere Varianten derselben Mod, alle gleichzeitig an**, obwohl
     nur eine an sein darf:
     - „Refit pack - BOOBA“, „BOOBABUTT“, „BUTT“ (AnruiMurasaki)
     - „Alkaline“ M Flat / M Bulge / F Flat / F Bulge
     - „Trophy Outfit“ + „VTK SMALL“ + „VTK SMALL_Angel“
     - „Silky Lace Bodysuit“ und „… Leg Slot“
   - In ebb liegen Mods doppelt unter zwei Namen
     (z. B. „ND_Pirate's_bride_lingerie_FemV“ und „ND Pirate's bride lingerie FemV“).
5. **Die Regeln:** Recherche mit 42 Regeln, jede mit Quelle:
   `docs/workflow/recherche-mod-reihenfolge-regeln.md`.
   Nexus selbst war gesperrt (403), darum kommen viele Angaben von Spiegelseiten.
   AnruiMurasaki macht keine Körper-Mods. Die neueren Mods sind CCXL-Mods, die keine
   Grunddateien ersetzen (Reihenfolge dort egal). Wichtig sind bei ihm die Refit-Packs
   (nur eins an) und der Wimpern-Kopf (muss vor „Unique Eyes – Core“ laden).

## Was gebaut wird

### 1. Neue Seite im Crash-Helper: „Reihenfolge“
Direkt unter „Mods“ in der Seitenleiste (Frage 1). Sie zeigt eine Liste von Funden.
Jeder Fund ist eine Karte:
- **Was du siehst:** z. B. „Füße fehlen oder sehen falsch aus“.
- **Warum:** in 1–2 Sätzen, mit den beiden Mod-Namen.
- **So ist es richtig:** z. B. „X muss über Y stehen“ oder „Nur eine Variante an“.
- **Knopf:** „Richtig sortieren“, „Diese Mod ausschalten“ oder „Zur Mod springen“.

Die Prüfung läuft ohne Spielstart. Sie schaut die aktiven Mods des offenen Profils an.

### 2. Die Regeln (fest eingebaut, 7 Sprachen)
Gruppe A — Reihenfolge (Knopf „Richtig sortieren“):
- **Patch/Refit/Fix gewinnt über sein Original.** Eine Mod, die Dateien einer anderen
  ersetzt und laut Name oder Nexus-Eintrag ein Patch/Refit/Zusatz dafür ist, muss
  **über** dem Original stehen.
- **Bekannte Paare aus der Recherche,** zum Beispiel:
  - Wimpern-Basiskopf (AnruiMurasaki) vor „Unique Eyes – Core“
  - Körper-Zusatz (Big/Small) vor dem VTK-Körper
  - `#selentia-vtk` vor VTK
  - Mods wie „EVE – Skin Texture“ vor dem Körper, zu dem sie gehören
- **Wichtige Dateien:** Wer liefert gerade Kopf (`h0_000_pwa_c__basehead.mesh`), Augen
  (`he_000_pwa_c__basehead.mesh`), Körper (`t0_000_pwa_base__full.mesh`) und
  Beine/Füße (`l0_000_…`)? Gewinnt dort eine Mod, die das nicht sollte, dann gibt es einen
  Fund. Beispiel: Ein Gesichts-Preset schlägt „Unique Eyes“ — so war es bei dir mit
  „FemV – RE9 Grace“.

Gruppe B — Ausschalten (Knopf „Diese ausschalten“, mit Rückfrage):
- **Varianten doppelt an:** gleiche Nexus-Mod, mehrere Dateien an, die sich Dateien
  teilen. Das gilt auch für dieselbe Mod unter zwei Namen. Nur eine darf an bleiben,
  du wählst welche.
- **Nur ein Körper pro Geschlecht** (VTK, EBB, Hyst, Angel, Solo …).
- **„Togglable Feet“ zusammen mit einem VTK- oder Hyst-Körper:** Die Körper haben das
  schon eingebaut. Das ist dein Beine-Fall.
- **„Togglable Feet“ doppelt** (beide Nexus-Nummern 7049 und 36363).

Gruppe C — nur Hinweis (kein Knopf):
- **Kleidung für einen anderen Körper.** Ein Refit für EBB im Profil Vanilla (der Name
  verrät es: EBB, VTK, Hyst, Angel, Solo).
- **Übrig gebliebene `.xl` ohne Archiv.** Sie melden einen alten Körper weiter an.
- **„Eye Depth (Normals) Fix“** ist ab Spielversion 2.5 unnötig.

Jede Regel nur mit Quelle aus der Recherche. Unsichere Regeln (Angel-Archiv löschen,
Ceres) kommen **nicht** rein. Dateinamen prüfe ich vorher in deinen echten Archiven
(`cp77tools`). Kein Raten.

### 3. Knopf „Richtig sortieren“
- Nur aktiv, wenn das Spiel **zu** ist. Läuft es, ist der Knopf grau und zeigt den Hinweis
  „Erst das Spiel schließen“.
- Vorher eine normale Anvil-Sicherung.
- Er verschiebt **nur die betroffene Mod**: direkt über die Mod, die sie schlagen muss.
  Der Rest der Liste bleibt, wie er ist. Mods unter einem Trenner bleiben unter ihrem
  Trenner, wenn es geht. Sonst sagt der Fund das vorher.
- „Alle richtig sortieren“ oben auf der Seite macht alle Funde der Gruppe A auf einmal
  (Rückfrage mit Liste).
- Danach wird die Prüfung neu gemacht. Beim nächsten Spielstart rollt Anvil wie immer aus.

### 4. Glocke / Frühwarnung
Ein neuer starker Fund (Gruppe A oder B) erscheint auch in „Gesundheit“ und als Hinweis
in der Glocke, aber nur einmal pro Fund. So wie die Frühwarnung jetzt schon arbeitet.

## Warnungen (bitte lesen)

- **Nur Cyberpunk.** Die Regeln gelten nur für dieses Spiel.
- **Regeln veralten.** Neue Mods und neue Körper kennt der Helfer erst mit einem
  Anvil-Update. Was er nicht kennt, meldet er nicht. „Keine Funde“ heißt also nicht
  „alles sicher richtig“. Das steht so auch auf der Seite.
- **Nicht alles ist Reihenfolge.** Unsichtbarer Kopf kommt manchmal von Mods, die nichts
  mit der Reihenfolge zu tun haben (z. B. Kamera- oder Ego-Sicht-Mods). Dafür gibt es nur
  einen Hinweis, keinen Knopf.
- **Ausschalten ändert, was du im Spiel siehst.** Darum immer mit Rückfrage und Sicherung,
  nie von allein.
- **Für Nutzer später:** nichts zusätzlich zu installieren, kein Server, keine Kosten.
  Läuft auf Linux wie der Rest von Anvil.
- **Aufwand:** groß (neue Seite, Regel-Kern, Sortier-Logik, viele Texte in 7 Sprachen).
  Ich baue es nach GO am Stück.

## Schritte nach GO
1. Dateinamen der wichtigen Dateien in deinen echten Archiven nachsehen (`cp77tools`) und
   als feste Liste ablegen.
2. Kern `anvil/core/crash/order_check.py` (ohne Qt): Funde aus aktiven Mods + Archiv-Inhalt.
3. Regel-Liste `anvil/core/crash/order_rules.py` mit Quelle je Regel.
4. Seite `anvil/dialogs/_crash_help_window/page_order.py` + Knöpfe + Sortier-Logik im Mixin.
5. Texte in 7 Sprachen.
6. Tests: jede Regel einzeln, Sortieren, Spiel läuft → Knopf gesperrt, Trenner bleiben.
7. Gegenprobe an deinen echten Profilen (Vanilla, ebb): Wie viele Funde, sind sie echt?
   Fehlalarme fixen.
8. Prüfer (Code + Architektur) bis 0 Befunde, ganze Testsammlung, Commit, Wiki, Flatpak.

## Fragen an Marc
1. Wo soll es hin? **A)** eigene Seite „Reihenfolge“ direkt unter „Mods“ (Empfehlung)
   **B)** als neuer Filter-Knopf auf der Seite „Mods“.
2. Sollen die Knöpfe zum **Ausschalten** (Varianten doppelt, Togglable Feet) mit rein?
   **A)** ja, mit Rückfrage und Sicherung (Empfehlung) **B)** nein, nur Hinweis.

## Antworten (12.12.)
1. A — eigene Seite „Reihenfolge“ direkt unter „Mods“.
2. A — Knöpfe zum Ausschalten mit Rückfrage und Sicherung.
3. Zusatz: Er soll auch **zu viele Mods** erkennen — Mods, die sich gegenseitig
   im Weg stehen, so dass das Zusammenspiel nicht mehr geht (dann liegt es nicht an der
   Reihenfolge). Dazu zählen: Varianten doppelt an, dieselbe Mod unter zwei Namen,
   zwei Körper, zwei Fuß-Mods, und Mods, die komplett von einer anderen verdeckt werden
   (sie wirken gar nicht).
4. Aussehen: genau wie der Rest des Crash-Helpers (gleiche Karten, Chips, Farben).

## Stand
- [x] Antworten + GO (12.12.)
- [x] Kern `order_rules.py` + `order_check.py`, Mixin `crash_order.py`, Seite `page_order.py`, Texte in 7 Sprachen,
      43 Tests (`tests/test_crash_help_order.py`).
- [x] Gegenprobe an echten Profilen (12.12.): Vanilla 15 Funde, ebb 17, Default 9. Dabei gefunden und behoben:
      Zähler war falsch herum gerechnet (oberste Mod = kleinste Zahl); Kopf+Körper derselben Nexus-Mod galten als
      Varianten (jetzt erst ab halber Überschneidung); „Mesh Replacer“/„Refit“ sind Ersatzteile; „Vanilla“-Stiefel
      im EBB-Profil waren Fehlalarm; ohne erkannten Körper kein Körper-Hinweis.
- [x] Prüfer Runde 1 (Code 13, Architektur 8 Befunde) – alle behoben: kein Hin-und-her-Sortieren mehr bei
      „wirkt gar nicht“, Gruppen werden nicht zerrissen (Meldung statt Verschieben), Ketten in einem Klick,
      geteilte Mods sperren den Rest nicht, Hinweis wenn die Mod ihren Trenner verlässt, Körper mit „Replacer“
      im Namen zählt als Körper, Fuß-Mod nur mit gemeinsamer Fuß-Datei, Spawn0 ist keine Körper-Familie,
      männliche Form-Dateien ohne Beleg entfernt, „Recolor“ ergänzt.
- Bewusst **nicht** gebaut (Begründung):
  - „Übrig gebliebene `.xl` ohne Archiv“: Viele gewollte Mods sind nur eine `.xl` (Anpassungen für ArchiveXL).
    Ohne sichere Unterscheidung wären das lauter Fehlalarme.
  - „EVE – Skin Texture vor dem Körper“ (R41): Der Mod-Index kennt nur Prüfsummen, nicht die Ordner
    (`base\v_textures\…`). Welche Mod eine Haut-Textur ist, lässt sich so nicht sicher sagen. Verliert eine solche
    Mod ganz, meldet sie der Fund „wirkt gar nicht“.
  - „Füße-Gewinner ≠ Körper“ (R33): ist in der Recherche nur abgeleitet (keine Quelle). Der Fall Fuß-Mod +
    Körper ist über „Fuß-Mod zu viel“ abgedeckt.
- [x] Prüfer Runde 2 (Code 6, Architektur 7) – behoben: Probelauf vor jedem „nach oben“ bei „wirkt gar nicht“
      (kein Hin und Her mehr bei Augen, Form-Dateien, gleichnamigen Archiven), `_` zählt als Leerzeichen,
      FemV + MascV sind kein „zwei Fuß-Mods“, bei zwei Körpern bleibt der vollständige, Mods unter Trennern mit
      eigenem Zielordner zählen nicht, Russisch/Französisch siezen, Portugiesisch brasilianisch wie der Rest.
- [x] Prüfer Runde 3 (Code 4, Architektur 5) – behoben: Regeln widersprechen sich nicht mehr (Patch/bekanntes
      Paar schlägt „Modell und Form“ und „Unique Eyes verliert“), gleichnamige Archive bekommen keinen Sortier-Knopf
      (nur eins kommt ins Spiel), Probelauf erkennt auch „bleibt verdeckt“, Platz zählt wie beim Ausrollen (Trenner
      mit), „zwei Fuß-Mods“ nur 7049 + 36363 oder gemeinsame Dateien, Patches ausgenommen. Zufallsprobe des Prüfers:
      von 159 Kreisläufen je 200 Fälle auf 0–2 je 6000 (nur noch bei unsinnigen Daten).
- [x] Prüfer Runde 4 (Code 3, Architektur 2) – behoben: Züge, die wegen festem Archivnamen/REDmod nichts ändern,
      bekommen keinen Knopf (`_no_effect`), Presets zählen beim Platz mit, Probelauf nur noch auf das eine Paar,
      „schalte sie aus“.
- [x] Prüfer Runde 5 (Code 2, Architektur 2) – behoben: Fund bleibt, wenn die Mod schon oben steht und wegen festem
      Namen trotzdem verliert; eigener Rat bei REDmod; „deren“/„sie“ im Deutschen.
- [x] Prüfer Runde 6 (Code 1, Architektur 1, derselbe) – behoben: „Patch verliert gegen sein Original“ ohne Aussage
      zum Platz (7 Sprachen).
- [x] Prüfer Runde 7: Code 0, Architektur 0 Befunde.
- [x] Ganze Testsammlung 3215 grün (12.12.), Commit „Crash-Helper: Seite Reihenfolge …“ (beta), Wiki 1304a83, Flatpak.

Nebenbei gesehen (nicht Teil dieses Plans): „Peachu Casual Dress - Archive XL“ und „Peachu Crop Shirt AXL“
haben Unterordner je Körper (`Vanilla/`, `EBB/`, `Lush/` …) mit eigenem `archive/pc/mod` darin.
