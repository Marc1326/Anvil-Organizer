# Plan: Frameworks getrennt von der Mod-Liste

Stand: 11.12.2026 – **gebaut, Prüfer laufen**

## Auslöser

Marc hat am 11.12. das Schloss im Framework-Bereich geöffnet, um nach Updates zu sehen.
Dabei tauchten 10 Frameworks in der Mod-Liste von **ebb** auf, unter dem Trenner
„bekliedung- ebb - ebbp“. Nach 5 Minuten sperrte Anvil wieder, und sie waren weg.

Gemessen:
- Offenes Schloss = Frameworks erscheinen absichtlich in der Mod-Liste (`_mainwindow/instances.py:587`).
- Es gibt **zwei Sorten** Frameworks:
  - „Als Framework installiert“: liegt **nur** im Spielordner, dauerhaft (AudioXL, REDGraph).
  - Früher als Mod installiert: liegt in `.mods/` **und** dauerhaft im Spielordner, steht in jeder
    `modlist.txt` (ArchiveXL, TweakXL, Codeware, RED4ext, CET, redscript, RedData, RedFileSystem,
    Native Settings UI, mod_settings).
- Der Deployer findet Frameworks nur über die `modlist.txt` (`core/_mod_deployer/deploy.py:117`).
- Overlay legt Frameworks aus `.mods/` schon heute in die Schicht (`core/overlay_staging.py:357`).
- Spiel zu → trotzdem liegen RED4ext, CET, ArchiveXL … im Spielordner (Dateien vom 01.12./04.12.).
- Absturz bei „Frameworks bei Nexus abfragen“: `_batch_query_active` fehlt (`_mainwindow/nexus_query.py:375`).

## Entscheidungen (Marc, 11.12.)

1. Frameworks bekommen eine **eigene Liste**, getrennt von der `modlist.txt`.
2. **Eine** Framework-Liste für **alle Profile**. Abschalten im Framework-Bereich gilt für alle Profile.
3. Alle Frameworks, die heute als normale Mod liegen, werden **echte Frameworks**.
4. **JB TPP Original** und **JB TPP Fork**: aus der Framework-Liste raus **und löschen**.
5. Im Framework-Bereich ein Knopf/Menüpunkt **„Auf Nexus öffnen“**.
6. Gilt für **alle Spiele** (außer BG3, siehe unten).

Dazu von mir (mit Marc besprochen):
7. Frameworks kommen **nur beim Spielstart** ins Spiel und nach Spielende wieder raus.
   Ausnahme: Schalter „Mods nach Spielende liegen lassen“ ist an.
8. Frameworks erscheinen **nie** in der Mod-Liste. Offenes Schloss heißt nur noch:
   der Framework-Bereich ist bedienbar.
9. Rechtsklick aufs Glas: „Entsperren“ **und** „Jetzt auf Updates prüfen“ (ohne Entsperren).
10. Nexus-Absturz reparieren.

## Aufbau

- **Ablage:** `<Instanz>/.frameworks/<Framework-Name>/` – eigene Ordner, getrennt von `.mods/`.
  Pfad wird wie `.mods` aus der Instanz-Config gelesen, nie fest eingetragen.
- **Liste:** `<Instanz>/.profiles/frameworks.txt`, gleiches Format wie `modlist.txt`
  (`+Name` = an, `-Name` = aus). Reihenfolge = wer bei gleicher Datei gewinnt.
- `framework_state.json` behält Schloss, Version, `installed_at`. Das `active`-Feld wandert
  in `frameworks.txt` (eine Quelle für an/aus).
- **Spielstart:** Frameworks zuerst, danach die Mods. Bringt eine Mod dieselbe Datei mit,
  gewinnt die Mod.
  - Symlink-Betrieb: Frameworks werden **kopiert** (verlinkte DLLs lehnt Proton ab).
  - Overlay-Betrieb: Frameworks kommen in die Schicht wie bisher die aus `.mods/`.
- **Spielende:** Frameworks raus. Was ein Framework beim Spielen selbst anlegt oder ändert
  (CET: `config.json`, `bindings.json`, `persistent.json`, Logs) wird **gerettet**, nicht gelöscht.
  Wie das im Symlink-Betrieb heute mit Logs läuft, prüfe ich zuerst.
- **„Als Framework installieren“** und **Update** schreiben nach `.frameworks/`, nicht mehr in
  den Spielordner.

## Neue Frameworks für Cyberpunk (vor dem Eintragen auf Nexus prüfen)

Sicher: **Input Loader**, **Redscript Config Framework**.
Wahrscheinlich: **RedFunctions**, **RedLogger**, **Mod Configuration Menu**, **Cosmopolitan Framework**.
Dazu suchen: reine Skript-Bibliotheken ohne DLL (z. B. Virtual Atelier) – über „wird benötigt“ auf Nexus.
Die endgültige Liste zeige ich Marc vor dem Eintragen.

## Umzug der vorhandenen Daten (einmal, automatisch, mit Sicherung)

Läuft beim ersten Start der neuen Version, pro Instanz, nur bei geschlossenem Spiel.

1. Sicherung nach `<Instanz>/.backups/frameworks-umzug-<Datum>/`
   (alle `modlist.txt`, `active_mods.json`, `framework_state.json`, betroffene Ordner).
2. Framework-Ordner aus `.mods/` → `.frameworks/` verschieben.
3. Ihre Einträge aus **allen** `modlist.txt` / `active_mods.json` entfernen.
4. Frameworks, die nur im Spielordner liegen und einen Eintrag in `framework_state.json` haben
   (z. B. AudioXL, REDGraph): Dateien nach `.frameworks/` kopieren.
5. Danach Framework-Dateien aus dem Spielordner löschen – **nur** Dateien, die gleich der
   Kopie in `.frameworks/` sind. Alles andere (z. B. CET-Einstellungen) wird mitgenommen, nicht gelöscht.
6. Frameworks ohne Eintrag (wirklich von Hand kopiert) bleiben unangetastet und werden als
   „von Hand“ angezeigt.
7. Geht ein Schritt schief: alles aus der Sicherung zurück, Meldung, alter Zustand bleibt.

## Schritte

1. Nexus-Absturz `_batch_query_active` reparieren (+ Test).
2. Ablage `.frameworks/` + `frameworks.txt` lesen/schreiben (`core/framework_list.py`, neu).
3. Deployer (Symlink) und Overlay: Frameworks aus `.frameworks/` zuerst, `GameDirectInstallMods`
   für `.mods/` abschaffen.
4. Aufräumen nach Spielende inkl. Retten der Framework-eigenen Dateien.
5. Installieren/Update/Deinstallieren nach `.frameworks/`.
6. Mod-Liste: Frameworks nie mehr anzeigen; Schloss nur für den Framework-Bereich.
7. Glas-Rechtsklick: „Entsperren“ + „Jetzt auf Updates prüfen“.
8. „Auf Nexus öffnen“ im Framework-Bereich.
9. Umzug (siehe oben) + JB TPP raus und löschen.
10. Neue Frameworks für Cyberpunk eintragen (nach Marcs OK zur Liste).
11. Andere Spiele: Skyrim SE (SKSE & Co.), RDR2, Fallout 4, Starfield, STALKER 2, Stellar Blade,
    Dawnwalker auf den neuen Weg.
12. Texte in allen Sprachdateien, Wiki, CHANGELOG (englisch).
13. Tests, 4 Prüfer, Fixen, Commit.

## ⚠️ Warnungen

- **Großer Umbau.** Er betrifft Installieren, Spielstart, Aufräumen und die Daten aller Profile.
  Schwer zurückzudrehen – deshalb Sicherung + automatischer Rückweg im Umzug.
- **Spielordner wird verändert:** Dauerhaft liegende Framework-Dateien werden gelöscht.
  Danach startet das Spiel über Steam **ohne** Mods und Frameworks (das ist so gewollt).
- **Andere Nutzer:** Der Umzug muss bei ihnen von selbst laufen. Sonst fehlen nach dem Update
  die Frameworks im Spiel. Das ist der heikelste Teil.
- **BG3 wird nicht angefasst** (Projektregel). BG3 behält seinen eigenen Weg.
- **Andere Spiele** kann ich nur mit Tests prüfen, nicht im echten Spiel. Marc hat Instanzen für
  Skyrim, RDR2, Fallout 4, Starfield, STALKER 2, Stellar Blade – ein kurzer Start pro Spiel wäre gut.
- Overlay: Dass alle DLLs aus der Schicht laden, ist für `.mods/`-Frameworks schon bewiesen;
  für `.frameworks/` teste ich es einmal mit Cyberpunk.

## Was ich von Marc brauche

1. GO für diesen Plan.
2. OK zur endgültigen Liste neuer Cyberpunk-Frameworks (zeige ich vor dem Eintragen).
3. Am Ende: Cyberpunk einmal starten (Overlay) und prüfen, ob alles lädt; danach Spiel zu und
   nachsehen, ob der Spielordner sauber ist.
4. Wenn möglich: jedes andere Spiel einmal kurz starten.

## Technischer Bauplan (nach GO, 11.12.)

- `InstancePaths.frameworks` (`path_frameworks_directory`, Standard `.frameworks`).
- `core/framework_store.py`: Ordnername je Framework, `frameworks.txt` lesen/schreiben
  (oben = höchste Priorität), an/aus, aktive Ordner für den Deploy (niedrigste zuerst).
- Deployer (Symlink + Overlay): `set_frameworks([(name, ordner)])` – kommen vor allen Mods,
  immer als Kopie/Schicht, ohne Zähler, ohne Trenner-Ziel, ohne LML/REDmod-Sonderweg.
- `GameDirectInstallMods` bleibt als **Erkennung für den Umzug** (welche `.mods`-Ordner
  Frameworks sind) und als Rückfall, falls ein Ordner nicht umziehen konnte.
- `install_framework(..., dest_root=…)` schreibt in die Ablage; BG3 bleibt beim alten Weg.
- Erkennung `get_installed_frameworks`: Ablage zählt als installiert.
- Umzug: `core/framework_migration.py`, läuft beim Laden der Instanz, wiederholbar
  (zieht nur, was noch in `.mods/` liegt), Spiel muss zu sein.
  - Game-Datei neuer als `.mods`-Kopie → die Game-Datei kommt in die Ablage (dort landeten Updates).
  - Danach Game-Dateien löschen, die gleich der Ablage sind.
  - Nur-im-Spielordner-Frameworks mit Zustandseintrag: Dateien über Muster-Ordner übernehmen.
- JB TPP: nur Marcs Daten, einmal von Hand mit Sicherung (kein Code für andere Nutzer).

## Stand

- 11.12.: Flatpak aus `fd70b15` neu gebaut (enthält tägliche Framework-Update-Prüfung).
- 11.12.: GO von Marc. Bau läuft.
- 11.12. (später): Alles gebaut – Ablage, Liste, Deploy (Symlink + Overlay), Installieren, Umzug mit
  Sicherung (inkl. Version aus meta.ini und Aufräumen alter Mod-Ordner neben der Ablage), Glas-Menü,
  „Auf Nexus öffnen“, Deinstallieren, Sicherung nimmt `frameworks.txt` mit, JB TPP aus der Liste,
  Ghost Recon behält den alten Weg. Texte in 7 Sprachen, CHANGELOG, ARCHITEKTUR.md (Wiki).
  Umzug-Probelauf (nur lesen) auf unseren Daten: 10 aus `.mods`, AudioXL + REDGraph aus dem Spiel.
- Offen: Prüfer; neue Cyberpunk-Frameworks warten auf Marcs OK
  (Liste: `docs/workflow/framework-kandidaten-cyberpunk.md`); JB-TPP-Ordner von Hand löschen
  (Marcs Daten, mit Sicherung, Anvil vorher beenden).
- 11.12. Prüfrunde 1: Code 15 + Architektur 15 Befunde → alle eingebaut (Frameworks nie ins BA2,
  überdeckte Spieldateien gesichert/zurückgelegt, Umzug nur von Anvil Installiertes + eigene Ordner,
  keine Links verfolgen, leere Frameworks überspringen, Profil-Reihenfolge, Hinweis bei „Mods liegen
  lassen“, Laufwerk fehlt → warten, Script Extender aus der Ablage, Ablage-Pfad in Speicherort-
  Verwaltung, mod_installer < 800 Zeilen, BG3 behält active, leere Ordner (lml/) beim Deploy,
  Doku/CHANGELOG). Tests: test_frameworks_getrennt.py 20 grün. Prüfrunde 2 steht aus.
- 11.12. Prüfrunde 2: Code 12 + Architektur 7 Befunde → eingebaut (Speicherort-Umzug kannte
  „Frameworks“ nicht, Laufwerk fehlt wirklich → warten, SFSE in der Programmliste, Deinstallieren
  nur echte Framework-Ordner + aus allen Profilen, Merkzettel `.anvil_originals.json` für
  beiseitegelegte Spieldateien (Abbruch, Spiel-Update), strengeres „von Anvil installiert“,
  keine leeren Pläne/Sicherungen, Muster nur mit Ordner, leere Ordner mit Fehlerbehandlung,
  Misch-Reihenfolge, deutscher Text `no_matching_archive`, Doku). Bewusst NICHT geändert:
  Abschalten wirkt weiter auf alle passenden Ordner (F4SE als normale Mod). Tests: 26 grün.
  Prüfrunde 3 läuft.
- 11.12. Prüfrunde 3: Code 3 + Architektur 4 → eingebaut (Merkzettel: Sicherung nie überschreiben,
  Reste vor Deploy/beim Start/beim Overlay-Wechsel zurücklegen, Fehler → success falsch; Start ohne
  Steam findet Loader in der Ablage; Framework-Update gleicht weiter ausgerollte Mod-Ordner aus der
  Ablage ab; `no_matching_archive` mit `{path}` in 7 Sprachen; Doku). Tests: 27 + 83 grün.
  Ganze Suite davor: 2782 grün, 2 rot (1 Test-Schnitt, behoben; 1 Fenster-Test nur unter Last
  zu langsam, allein grün). Prüfrunde 4 läuft.
- 11.12. Prüfrunde 4: Code 2 + Architektur 1 (alle LOW) → eingebaut (Merkzettel hält auch jede
  Framework-Kopie fest, Aufräumen nach Abbruch nimmt sie mit; Doku). Tests: 29 grün.
  Prüfrunde 5 läuft.
- 11.12. Prüfrunde 5: Code 1 + Architektur 1 (LOW) → eingebaut (halb geschriebene Kopien weg,
  Spiel-Updates über Framework-Kopie/Mod-Link bleiben beim Aufräumen). Tests: 32 grün, Gegenprobe
  ohne Fix: 2 rot. Prüfrunde 6 läuft.
- 11.12. Prüfrunde 6: Architektur 0, Code 2 → eingebaut (Purge erkennt Anvils unveränderte Kopie
  am Merkzettel statt an der heutigen Quellzeit; Mod-Kopie über einem Original auf dem Merkzettel).
  Tests: 33 grün. Prüfrunde 7 läuft.
- Offen (später, Marc 11.12.): EBB-Frage (Default gekoppelt mit EBB, Mods aus Default dort nicht
  sichtbar). Marc ist wieder auf Vanilla.
- 11.12. Prüfrunde 7: Code 3 + Architektur 1 (LOW) → eingebaut (im Spiel gekürzte Framework-Datei
  kommt per Reverse-Sync in die Ablage; Spiel-Update bleibt auch bei Quelle mit Zukunftszeit; halbe
  Mod-Kopie über Original sofort weg; Test für Mod-Kopie mit Zukunftszeit). Tests: 36 grün, jede
  Gegenprobe rot. Prüfrunde 8 läuft.
- 11.12. Prüfrunde 8: Code 2 + Architektur 2 → eingebaut (Merkzettel-Eintrag zählt nur bei gleicher
  Quelle – sonst überschrieb das Aufräumen bei „Mods liegen lassen“ ein Mod-Update; halbe Kopie über
  einer Framework-Kopie aus demselben Lauf sofort weg). Tests: 40 grün, jede Gegenprobe rot.
  Prüfrunde 9 läuft.
- 11.12. Prüfrunde 9: Code 0, Architektur 1 (LOW, Altbestand: halbe Mod-Kopie überschrieb per
  Reverse-Sync die schwächere Mod) → eingebaut (`written_targets` statt `fw_ziele`). Tests: 41 grün,
  Gegenprobe rot. Prüfrunde 10 läuft.
- 11.12. Prüfrunde 10: Code 0 + Architektur 0. Ganze Suite: 2801 grün (zwei frühere Läufe hatten
  einen Fenster-Test, der unter Last nach 120 s abbrach; allein und im ruhigen Lauf grün).
  Committet: 561034e (Hauptrepo, ohne die fremden „Was ist neu 2.0.2“-Änderungen), Wiki 3feba35.
  Offen: Flatpak bauen + Praxistest (Umzug beim ersten Start, Cyberpunk starten, Spielordner danach
  sauber?), JB-TPP-Ordner löschen, neue Cyberpunk-Frameworks (Marc), EBB-Frage (später),
  Absturz beim manuellen Neuladen im Flatpak (11.12., Ursache noch nicht gesucht).
