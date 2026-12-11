# Plan: Crash-Helper – neues Aussehen + „Mod kommt im Spiel an?“

Stand: 11.12.2026 · Für: alle Nutzer (Teil der Absturz-Hilfe, nur Cyberpunk)
Status: **GO 11.12.** – gebaut, Prüfer laufen

---

## Teil 1 – Aussehen (Marcs Wahl „a“, Vorlage: 2 Bilder von CrashDoctor)

### Was sich ändert
1. **Name:** „Absturz-Hilfe“ heißt überall **„Crash-Helper“** – Menü, Fenstertitel, Glocke,
   Bericht, in allen 7 Sprachen. Sätze werden mit angepasst („der Crash-Helper … um ihn zu öffnen“).
   → *schon erledigt im Arbeitsordner (9 Texte × 7 Sprachen), noch nicht committet.*
2. **Seitenleiste – Schrift:** nicht mehr weiß, sondern **hellrot** (wie auf den Bildern).
3. **Seitenleiste – ausgewählter Eintrag:** **kräftig rote Fläche**, Schrift darauf dunkel,
   **rechte obere Ecke schräg abgeschnitten**. Heute: nur ein schwacher dunkler Streifen.
4. **Knopf „Schließen“:** oben rechts neben „Jetzt prüfen“. Unter niri gibt es keine
   Titelleiste mit X; bisher ging nur Esc oder Win+Q.
5. **Abgeschnittene Schrift:**
   - „Nur markierte“: eingeschaltete Knöpfe werden fett, ihre Breite wird aber mit normaler
     Schrift berechnet → Schrift passt nicht. Lösung: Filterknöpfe immer gleich dick.
   - Suchfeld „Nach Name oder …“: Feld so breit machen, dass der Text ganz passt.
   - Linker Rand („BSTURZ-HILFE“): gemessen passt das Fenster auf den Bildschirm
     (1320 von 2194 Punkten). Vermutlich war es nur der Ausschnitt des Bildschirmfotos.
     Ich prüfe es nach dem Umbau mit einem echten Fenster unter niri.

### Was NICHT geändert wird (Variante b, nicht gewählt)
Roter „Jetzt prüfen“-Knopf, Kästen mit schrägen Ecken, rötlicher Hintergrund.

### Warnungen
- **Helles Design:** Hellrote Schrift auf hellem Grund ist schlecht lesbar. Dort nehme ich
  das normale Rot des Designs. Dunkel und Cyberpunk bekommen das Hellrot.
- **Wiki:** Die Funktionsliste (7 Sprachen) und die Architektur nennen noch „Absturz-Hilfe“ →
  werden mit umbenannt.
- Die schräge Ecke geht nicht über das Design allein (QSS kann keine Schrägen). Der Eintrag
  zeichnet sie selbst, die Farbe kommt aber weiter aus dem Design (kein `setStyleSheet`).

---

## Teil 2 – „Mod ist in Anvil an, kommt aber im Spiel nicht an“ (NEU)

### Idee
Advanced Crash Reporter (ACR) schreibt bei jedem Spielstart `mod-inventory.txt`: eine Liste
aller Mod-Dateien und -Ordner, die das Spiel **wirklich sieht** (gemessen: 503 Archive,
284 .xl, 177 Skripte, 184 Tweaks, 24 RED4ext-Plugins, 46 CET-Mods, 11 REDmods).
Der Crash-Helper vergleicht diese Liste mit den Mods, die beim Spielstart in Anvil **an** waren
(steht schon in `launches.json`).

### Ergebnis für Marc
- Neuer Punkt auf der Seite **Gesundheit**: „{Mod} ist an, aber das Spiel hat ihre Dateien
  nicht gesehen“ – mit Liste, welche Dateien fehlen.
- Auf der Seite **Mods** eine Markierung „nicht angekommen“.
- Umgekehrt (nur als Hinweis): Ordner, die ACR als „no mod files“ meldet = Reste von
  entfernten Mods im Spielordner.

### So wird verglichen
1. Je Sitzung wird `mod-inventory.txt` mitgesichert (wie die anderen Logs).
2. Für jede beim Start aktive Mod: Welche Dateien/Ordner legt sie in die sieben Spielordner
   (`archive/pc/mod`, `r6/scripts`, `r6/tweaks`, `red4ext/plugins`, `bin/x64/plugins`,
   `bin/x64/plugins/cyber_engine_tweaks/mods`, `mods`)? ACR listet nur die oberste Ebene –
   also vergleiche ich auch nur die oberste Ebene.
3. Anvil nummeriert Archive beim Spielstart (`NightShift.archive` → `267_NightShift.archive`).
   Der Vergleich nimmt dafür dieselbe Regel wie der Deploy, nicht eine eigene Schätzung.
4. Fehlt **keine einzige** Datei einer Mod → „angekommen“. Fehlen einige → „teilweise“.
   Fehlen alle → „nicht angekommen“.

### Warnungen
- **Geht nur mit ACR.** Ist ACR im gespielten Profil aus, gibt es keine Liste → der
  Crash-Helper sagt das deutlich, statt „alles gut“ zu melden. Marc: ACR muss in alle
  Profile, die gespielt werden (Marc wollte das ohnehin nachholen).
- **Was der Vergleich nicht sieht:** Verliert eine Mod einen Dateikonflikt gegen eine andere
  (gleicher Dateiname), liegt die Datei trotzdem im Spiel – nur mit fremdem Inhalt. Das zeigt
  Anvil schon bei den Konflikten, der Crash-Helper meldet es nicht doppelt.
- **Mods ohne Dateien in diesen Ordnern** (z. B. nur Spielordner-Wurzel, `engine/`) werden
  nicht geprüft und bekommen keine Markierung.
- **Veröffentlichung:** Nutzer müssen nichts extra installieren außer ACR (Nexus-Mod, schon
  heute empfohlen). Nur Linux, nur Cyberpunk – wie der Rest des Crash-Helpers.
- **ACR-Format:** Ändert der ACR-Autor das Format der Datei, findet der Vergleich nichts mehr.
  Dann meldet der Crash-Helper „Liste nicht lesbar“ statt falscher Treffer.

---

## Schritte (nach GO, am Stück)
1. Teil 1: Seitenleiste (Farbe, rote Fläche, Schräge), Schließen-Knopf, Filterknöpfe,
   Suchfeld, Name (Rest: Wiki). Tests für Schließen-Knopf, Namen in 7 Sprachen,
   Knopfbreite.
2. Teil 2: `mod-inventory.txt` lesen (neues Modul in `anvil/core/crash/`), mitsichern,
   Vergleich mit `launches.json`, Archiv-Nummern über die Deploy-Regel. Tests mit echten
   Ausschnitten aus Marcs Datei (nummerierte Archive, Ordner, „no mod files“, fehlende Mod).
3. Gesundheit + Mods-Seite zeigen das Ergebnis, Texte in 7 Sprachen.
4. Nachstellen mit unseren echten Daten (nur lesen): Wie viele Mods sind „nicht angekommen“?
   Stichproben von Hand prüfen.
5. Prüfer (Code + Architektur) bis null Befunde, `./restart.sh`, Commit, Wiki.
6. **Kein Flatpak** – Marc schaut es sich später an.

## Was ich von Marc brauche
- **GO** für Teil 1 und Teil 2 (oder nur Teil 1).
- Später: ACR in den gespielten Profilen einschalten, einmal spielen → dann gibt es die
  erste echte Liste zum Vergleichen.

## Beim Bau anders gelöst
- Hellrot und die rote Fläche: zuerst als zwei neue Farben in `anvil/styles/dark_theme.py` – Marc:
  „keine anderen Bereiche ändern“ → wieder herausgenommen. Die Seitenleiste zeichnet Schrift und Fläche
  jetzt selbst (`nav_colors()` im Crash-Helper-Fenster, gerechnet aus `bad`/`bg` des Designs).
- Mods unter einem Trenner mit eigenem Zielordner werden nicht verglichen (sonst falscher Alarm). Welche
  das sind, merkt sich Anvil beim Spielstart aus dem **gespielten** Profil (`launches.json`).
- Verglichen werden die Dateien aller Mods im Mod-Ordner, nicht nur die des gerade offenen Profils.
- Mods, die nach dem Spielstart installiert/aktualisiert wurden, werden übersprungen.
- Den Zähler vor Archivnamen gibt es nur dort, wo das Spiel-Plugin nummeriert (Cyberpunk: `.archive` in
  `archive/pc/mod`) – keine eigene Schätzung.
- Zwei Markierungen: „nicht angekommen“ und „teilweise angekommen“.
- „Liste nicht lesbar“ hat einen eigenen Hinweis; Sitzungen von vor dieser Prüfung lösen keinen Hinweis aus.
- Probe an echten Daten (nur gelesen): ACR-Liste von 14:09 gegen Profil Default (damit lief das Spiel):
  zuerst 1 Treffer – „Redscript Config Framework“, erst um 15:54 installiert. Seit dem Überspringen
  später installierter Mods: 0 Treffer, 2 Mods übersprungen (RedFunctions, Redscript Config Framework),
  6 echte Reste (z. B. `mods/NCPDPPE`, `cyber_engine_tweaks/mods/jb_third_person_mod`).
  Gegen ebb verglichen wären es 54 falsche Treffer (vor dem Überspringen 55) → darum zählt nur, was laut Spielstart an war.

## Stand
- [x] Name „Crash-Helper“ in 7 Sprachen
- [x] Teil 1: Seitenleiste, Schließen, Filterknöpfe, Suchfeld (Bild offscreen geprüft: Cyberpunk + Hell)
- [x] Teil 2: `inventory.py`, Sichern, Auswertung, Markierung, Texte in 7 Sprachen
- [x] Tests (31 neue: 23 Liste/Vergleich, 5 Fenster, 3 Hauptfenster; Fehlerproben: jeder eingebaute Fehler wird bemerkt), Wiki (noch nicht committet)
- [x] Architektur-Prüfer Runde 1: 9 Befunde → alle behoben
- [x] Code-Prüfer Runde 1: 11 Befunde → alle behoben (u. a. geänderter ACR-Aufbau = „nicht lesbar“
      statt Fehlalarm; Reste-Ordner eingeschalteter Mods sind keine Reste)
- [x] Architektur-Prüfer Runde 2: 4 kleine Befunde → behoben (Installationszeit aller Mods aus meta.ini)
- [x] Code-Prüfer Runde 2: 2 kleine Befunde → behoben (überschriebene Liste = „unbekannt“, Titel ohne Mehrzahl-Fehler)
- [x] Runde 3: Architektur 2 Doku-Zahlen, Code 5 kleine Befunde → behoben (Kopierfehler = „unbekannt“,
      Sammelpunkt-Stufe/Text, kein Mods-Seiten-Knopf für Mods außerhalb der Liste, Titel ohne Zahl-Grammatik)
- [x] Runde 4: Architektur 0, Code 2 kleine Befunde → behoben (halbe Kopie wird gelöscht, Sammelpunkt
      zeigt die Mods-Seite nur mit Mods aus der Liste); alter Name in den Kommentaren des Crash-Helpers
      umbenannt (dark_theme.py und anvil-cyberpunk.qss bewusst nicht angefasst)
- [x] Prüfer bis null Befunde (Code Runde 5, Architektur Runde 6)
- [x] Alle Tests: 2921 grün; committeter Stand allein geprüft (910 Tests)
- [x] Fenster echt unter niri geöffnet (Testdaten, 1073 breit): linker Rand, Chips, Suchfeld, Schließen ok
- [x] Commit 4bb56ff (beta), Wiki fa61ecf – nicht gepusht, kein Flatpak (Marc schaut später)
- [ ] Marc: im echten Anvil ansehen; nach dem nächsten Spiel Gesundheit → „nicht angekommen“ prüfen
