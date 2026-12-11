# Plan: Absturz-Hilfe für Cyberpunk 2077

Stand: 11.12.2026 – gebaut, Tests grün, geprüft
Für: alle Nutzer (kommt in ein Release), zuerst getestet an Marcs Bibliothek
Vorbild: CrashDoctor 0.8.3 (Nexus 33934, MIT-Lizenz, Windows-Programm in C#)

## Ziel
Nach einem Absturz öffnet man in Anvil die Absturz-Hilfe. Sie zeigt in einfachen
Worten, was passiert ist, was ausscheidet und was man als Nächstes testen kann.
Man soll selbst nachsehen und selbst lösen können, statt jemanden fragen zu müssen.

Ein **eigenes Fenster**, aus Anvil geöffnet. Links eine Seitenleiste, rechts die Seiten.
Aussehen kommt aus dem Anvil-Theme (Cyberpunk, Dunkel, Hell), keine eigenen Farben.

## Was es schon gibt (gemessen 11.12.)
- **Sauberes Spielende ist erkennbar:** Das RED4ext-Log endet bei einem normalen
  Beenden mit „RED4ext has been shut down“. Bei allen 3 Abstürzen von heute fehlt
  die Zeile. Das ist das Merkmal für „abgestürzt“.
- **RED4ext hebt nur 5 Logs auf** (`max_files = 5`), ältere löscht es. Wer die Geschichte will, muss
  die Logs nach jedem Spiel sichern (macht CrashDoctor auch).
- **Absturzberichte des Spiels:** im Proton-Ordner
  `compatdata/1091500/pfx/.../AppData/Local/REDEngine/ReportQueue/` (bei Marc 26 Stück).
  Mit Minidump (.dmp). Ein Leser dafür existiert schon als Test-Skript.
- **Bei Abstürzen beim Neuladen schreibt das Spiel keinen Bericht** (11:58, 12:14).
- **Advanced Crash Reporter (ACR, Nexus 34403)** ist bei Marc seit 11.12. installiert.
  Schreibt Berichte mit Datei + Funktion + Mod-Logs nach
  `bin/x64/plugins/AdvancedCrashReporter/reports/` (bei Overlay in `.overwrite/`).
  Noch kein echter Bericht vorhanden → Aufbau erst lesen, dann bauen.
- **Logs liegen bei Anvil in `.overwrite/`** (Overlay-Betrieb), nicht im Spielordner.
- **Grafikspeicher:** Marcs AMD RX 7900 meldet ihn unter Linux in
  `/sys/class/drm/card1/device/mem_info_vram_used`. NVIDIA: über `nvidia-smi`.
- Anvil erkennt schon heute Spielstart und Spielende (`core/game_process.py`).
- Anvil liest schon Versionen aus Framework-Logs (`core/framework_logs.py`).
- Theme-Farben gibt es schon als Rollen (`theme_color("ok")`, `"warn"` …).

## Die Seiten
| Seite | Inhalt |
|---|---|
| **Diagnose** | Letzter Absturz: wann, wie lange gespielt, Urteil in einem Satz, Sicherheit (●●○), Beweise als „T-5 s … T-0“, Grafikspeicher-Balken, rechts „Was tun?“ |
| **Sitzungen** | Jeder Spielstart: Datum, Dauer, Ende (sauber / Absturz / unbekannt), Kurztext. Oben die Balken-Grafik aller Sitzungen |
| **Gesundheit** | Dauer-Probleme, die nicht erst beim Absturz auftauchen: Plugin lädt nicht, Mod meldet bei jedem Start denselben Fehler, Datei doppelt, fehlende Voraussetzung |
| **Mods** | Mod-Liste mit Markierungen: „in einem Absturz verdächtig“, „ausgeschlossen“, „Fehler-Flut“, „neu seit letzter sauberer Sitzung“. Filter + Suche |
| **Halbieren** | Geführte Suche: Anvil schaltet die Hälfte der verdächtigen Mods aus, du spielst, sagst „abgestürzt / nicht abgestürzt“, nächste Runde |
| **Voraussetzungen** | Frameworks passend zur Spielversion? Fehlen Mods, die andere brauchen? |
| **Einstellungen** | Logs nach jedem Spiel sichern (an/aus, Platzbedarf, Ordner öffnen), Grafikspeicher mitschreiben (an/aus) |
| **Bericht** | Alles als Textdatei speichern, um es einem Mod-Autor zu schicken |

Grafik-Profile (aus CrashDoctor) baue ich NICHT – gehört nicht zur Absturz-Suche.

### Beim Bau anders gelöst (gemessen an unseren echten Daten)
- **Gesundheit – „Datei doppelt“:** weggelassen. An unseren Daten war das fast nur Lärm
  (Sprachdateien wie `arabic.reds` liegen in vielen Mods). „Fehler-Flut“ zählt gleiche
  Meldungen in der letzten Sitzung (ab 30). Fehlende Voraussetzungen zeigen sich über die
  Meldungen von ArchiveXL („fehlende Dateien“) und die Erklärungen („Teil einer Mod fehlt“).
- **Voraussetzungen:** zeigt Spielversion, Framework-Versionen, abgelehnte RED4ext-Plugins,
  redscript-Fehler und ACR. Ob eine Framework-Version zur Spielversion passt, weiß Anvil
  ohne Internet nicht – deshalb steht dort „Info“, kein grünes „ok“.
- **Sitzungen – Ende „unbekannt“:** ist die Absturz-Art „ohne Bericht“ (das Spiel hörte auf,
  ohne etwas zu schreiben – z. B. beim Neuladen). Ein über Steam abgewürgtes Spiel sieht
  genauso aus.
- **Sicherung beim Halbieren:** eine normale Anvil-Sicherung beim Start (alle Profile,
  Frameworks, geteilter Stand), zurück über „Sicherung wiederherstellen“.
- **Welcher Bericht gehört zu welcher Sitzung:** nach dem Prozessstart, den die Berichte nennen
  (nicht „bis zum nächsten RED4ext-Log“); Spielberichte ohne `attch/` (6 von 27 bei uns) gehen nach
  dem Zeitfenster. RED4ext hält nur 5 Logs, im Overlay-Betrieb lagen die
  gelöschten Originale noch im Spielordner – eine Sitzung vom 13.08. hätte sonst Abstürze bis
  Dezember geschluckt. Gefunden in der Abschlussprüfung nach dem ersten Commit (11.12.).

## Wie es denkt (wie CrashDoctor, weil das der kluge Teil ist)
1. **Fakten sammeln:** Logs, ACR-Bericht, Absturzbericht, Mod-Liste, Zeitpunkte.
2. **Gleiche Abstürze zusammenfassen:** gleiche Absturz-Stelle = ein Problem, nicht zehn.
3. **Ausschließen:** Was auch in Sitzungen ohne Absturz im Log steht, ist nur Hintergrund-
   Rauschen und kann nicht die Ursache sein. Braucht mindestens 2 saubere Sitzungen.
4. **Was ist neu?** Mods, die seit der letzten sauberen Sitzung dazukamen.
5. **Ehrlich bleiben:** „Weiß ich noch nicht, das ist ausgeschlossen, das ist der nächste
   Test“ ist eine erlaubte Antwort. Kein Raten.

## Was Anvil besser kann als CrashDoctor
- Kennt die **Mod-Namen** zu jeder Datei (ACR kennt nur Pfade wie `r6\scripts\…`).
- Kennt **Profile, Installationsdatum, Updates** aus eigenen Daten.
- Kann beim Halbieren die Mods **selbst umschalten** (CrashDoctor sagt nur, was man tun soll).
- **Glocke:** „Neuer Absturz-Bericht“ nach einem Absturz (ACR-Fenster fehlt unter Linux).
- Läuft unter **Linux + Proton**, liest Logs aus `.overwrite/`.

## Schritte
1. **Warten auf den ersten echten ACR-Bericht** bei Marc, Aufbau messen.
2. **Kern** `anvil/core/crash/` (mehrere Dateien, jede unter 800 Zeilen):
   Sitzungen aus RED4ext-/CET-Logs, Absturzbericht-Leser (Minidump), ACR-Leser,
   Log-Sicherung nach Spielende, Ausschluss-Vergleich, „Was ist neu“, Datei → Mod.
3. **Grafikspeicher-Mitschreiber** während das Spiel läuft (AMD/NVIDIA, sonst aus).
4. **Fenster** `anvil/dialogs/_crash_help_window/` mit 8 Seiten, Balken-Grafik selbst gezeichnet,
   Farben über Theme-Rollen, kein `setStyleSheet`.
5. **Halbieren** mit einer normalen Anvil-Sicherung beim Start und „Alles zurück“-Knopf.
6. **Einstieg:** Menü-Eintrag + Glocke bei neuem Absturz. Nur sichtbar bei Cyberpunk.
7. **Texte in allen 7 Sprachen**, Tests, Wiki (ARCHITEKTUR.md + Funktionsliste).
8. Prüfer, App-Start, Commit.

## Warnungen
- **Groß:** etwa so viel wie „Profile trennen“ + „Framework-Updates“ zusammen.
- **Nur Cyberpunk.** Andere Spiele schreiben andere Logs. Später erweiterbar, aber nicht jetzt.
- **Funktions-Stopp seit 14.08.:** Das ist eine neue Funktion. Marc wünscht sie ausdrücklich.
- **Halbieren verändert Profile.** Darum: Sicherung beim Start, Rückweg mit einem
  Klick, nur bei geschlossenem Spiel. Ein Fehler hier kann eine Mod-Liste durcheinanderbringen.
- **Platz:** Logs nach jedem Spiel sichern kostet Platz (bei CrashDoctor 202 MB für
  30 Abstürze). Darum eine Grenze (z. B. die letzten 30 Abstürze + 5 saubere Sitzungen; gebaut mit 5, damit der Vergleich „normal beendet“ genug Stoff hat).
- **Lizenz:** CrashDoctor ist MIT. Übernehmen wir Code oder Texte, muss der
  Lizenzhinweis mit Namen in Anvil stehen. Schreiben wir alles selbst nach der Idee,
  braucht es keinen Hinweis.
- **ACR gehört nicht uns.** Anvil liest nur seine Berichte. Mitliefern nur mit Erlaubnis
  des Autors (Akiway). Ohne ACR funktioniert die Absturz-Hilfe auch, nur mit weniger Wissen.
- **Für Nutzer:** nichts zusätzlich installieren, nichts geht ins Internet, alles bleibt
  auf dem PC. Kommt erst mit einem Release. Flatpak: Zugriff auf den Proton-Ordner und
  `/sys` (Grafikspeicher) muss im Flatpak geprüft werden.
- **Grafikspeicher bei Intel-Karten:** unbekannt, dann einfach aus.
- **Der Absturz-Schreiber** (Marcs eigene CET-Mod) ist nicht Teil von Anvil und bekommt
  keine Sonderbehandlung: sein Log wird wie jedes CET-Mod-Log gelesen. Ort und Quest kommen
  aus dem Absturzbericht des Spiels (metadata.json).
- **Halbieren und Default:** Mods, die aus Default geteilt sind, lassen sich nur in Default
  umschalten. In einem anderen Profil bleiben sie beim Halbieren an (Hinweis im Fenster).
  In Default wirkt jedes Umschalten auch auf die Profile, die Default teilen.

## Offene Fragen an Marc
1. **Halbieren:** A) gleich mit bauen (empfohlen, es ist das stärkste Werkzeug, wenn die
   Logs nichts sagen) oder B) später.
2. **Erklärtexte bekannter Fehler** (CrashDoctor hat eine Sammlung): A) selbst auf Deutsch
   schreiben, nichts übernehmen (empfohlen, kein Lizenzhinweis nötig) oder
   B) übernehmen mit Lizenzhinweis „CrashDoctor, MIT“.
3. **Einstieg:** A) Menü-Eintrag + Glocke bei neuem Absturz (empfohlen) oder
   B) eigener Knopf oben in der Werkzeugleiste.
4. **Name:** „Absturz-Hilfe“ (mein Vorschlag) oder ein anderer?

## Was ich von Marc brauche
- Antworten auf die 4 Fragen + GO.
- Einmal spielen, bis ACR einen Bericht schreibt (Absturz oder Einfrieren).
- Am Ende: das Fenster ausprobieren.

## Stand
- [x] CrashDoctor angesehen (Quelle, Aufbau, Denkweise)
- [x] ACR installiert (11.12. 12:38, Vanilla)
- [x] Merkmal „sauber beendet“ gefunden (RED4ext „has been shut down“)
- [x] Antworten + GO: 1A Halbieren gleich mit, 2A eigene Erklärtexte, 3A Menü + Glocke, Name „Absturz-Hilfe“
- [x] ACR-Aufbau gemessen an echter Momentaufnahme (watch-NN.txt, gleicher Aufbau wie Bericht)
- [x] Bau: Kern `anvil/core/crash/`, Hauptfenster `anvil/_mainwindow/crash_help.py`,
      Fenster `anvil/dialogs/crash_help_window.py` + `anvil/dialogs/_crash_help_window/`,
      Sicherungen in `<Instanz>/.crash_help/` (sessions/, settings.json, launches.json, seen.json, bisect.json)
- [x] Tests: tests/test_crash_help_core.py, _mixin.py, _window.py
- [x] Prüfer: Code + Architektur, mehrere Runden bis null Befunde (11.12.)
- [x] Start-Test mit unseren echten Daten: lädt ohne Fehler (11.12.)
- [x] Commit (nur Absturz-Hilfe; parallel lief die Sitzung „Framework-Sperre“ im selben Ordner)
- [x] Nachtrag: Berichte nach Prozessstart zuordnen, Overlay-Lösch-Marker beachten (geprüft, 11.12.)
- [ ] Offen: im Flatpak prüfen, ob Proton-Ordner (Absturzberichte) und `/sys` (Grafikspeicher)
      erreichbar sind – geht erst mit einem neuen Flatpak-Bau
