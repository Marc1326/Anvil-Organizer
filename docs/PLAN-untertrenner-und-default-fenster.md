# Plan: Trennstriche in Menüs, Fenster „Default für neues Profil“, Unter-Trenner

Stand: 11.12.2026 — GO (Marc: „setze den Plan um“, „ok go“). Antworten = meine Empfehlungen.
Für: Marc und später alle Nutzer (alle Spiele außer BG3, siehe Warnung 3).

---

## Teil A: Trennstriche in allen Menüs (klein)

**Was Marc sieht (Bilder 11.12.):** Nur das Untermenü „Nach Default verschieben“ / „In Profil
verschieben → Profil → Trenner“ hat einen Strich zwischen jedem Eintrag (seit 8dd907a, dort per
`addSeparator()` in `move_menu.py`). Alle anderen Menüs und Untermenüs (z. B. „In Profil
verschieben“, „Nexus-Infos abrufen“, das Hauptmenü beim Rechtsklick) haben keine.

**Lösung:** Ein Strich unter jedem Eintrag kommt zentral aus dem Design (QSS: `QMenu::item` mit
unterer Linie), nicht aus hunderten `addSeparator()`-Aufrufen. Die Einzel-Striche aus
`move_menu.py` fallen dafür weg (sonst doppelt). Die bisherigen Gruppen-Striche bleiben und
werden etwas kräftiger, damit man Gruppen weiter erkennt.

**Entscheidung für Marc (A1):** Gilt das für alle drei Designs (Cyberpunk, Dunkel, Hell) oder nur
für Cyberpunk? Mein Vorschlag: alle drei.

---

## Teil B: Fenster „Default für neues Profil“

**Wann:** Genau einmal pro Profil — wenn ein Profil zum ersten Mal mit Default verbunden wird
(Rechtsklick an Default → „Mit … koppeln“). Danach nie wieder von allein.
Anvil merkt sich pro Profil „Fenster schon gezeigt“ (in `shared_mods.json`, neue Liste
`introduced`). Profile, die heute schon gekoppelt waren, gelten als erledigt.

**Was im Fenster steht:**
1. Oben: „Übernehmen von: [Vanilla ▾]“ — Auswahl aus den vorhandenen Profilen (ohne Default und
   ohne das neue Profil). Bedeutung: Das neue Profil bekommt **dieselben Default-Mods und
   Default-Trenner an/aus wie das gewählte Profil** (geteilte Trenner, einzeln geteilte Mods,
   Ausnahmen). Eigene Mods des Vorlage-Profils und seine Reihenfolge werden **nicht** kopiert.
   Dazu „Nichts übernehmen“ = alles aus.
2. Darunter ein Baum mit allen Trennern von Default, **alle zugeklappt**. Jeder Trenner hat einen
   Schalter (an / aus / teilweise). Aufklappen zeigt die Mods (und Unter-Trenner, Teil C) mit
   eigenem Schalter.
3. Wechselt man oben die Vorlage, setzt der Baum seine Schalter neu.
4. Knöpfe: „Übernehmen“ und „Abbrechen“. Abbrechen koppelt trotzdem, teilt aber nichts
   (wie heute) — das Fenster kommt dann nicht wieder.

**Wie es gespeichert wird:** Genau wie heute beim Rechtsklick „In Profilen aktivieren“:
ganzer Trenner an → Trenner geteilt; einzelne Mod aus unter geteiltem Trenner → Ausnahme;
einzelne Mod an unter nicht geteiltem Trenner → einzeln geteilt. Kein neues Datenformat.
Vorher macht Anvil eine Sicherung der Profile (wie beim Angleichen).

**Bausteine:** neues Fenster `anvil/dialogs/default_intro_dialog.py` (Baum wie in
`share_profiles_dialog.py`, Schalter-Spalte `CheckboxDelegate`), Aufruf in
`_mainwindow/coupling.py::_set_coupling`, Rechenteil in `core/shared_mods.py`
(Vorlage lesen, Auswahl schreiben). Texte in allen 7 Sprachen.

---

## Teil C: Unter-Trenner (groß)

**Aufbau (wie Ordner / Unterordner):**
```
▼ Trenner
    Mod
    Mod
  ▼ Unter-Trenner
      Mod
      Mod
  ▶ Unter-Trenner (zu)
▼ nächster Trenner
```
Nur eine Ebene: ein Unter-Trenner hat keine eigenen Unter-Trenner.

**Was ein Unter-Trenner kann (alles wie beim Trenner):**
1. Anlegen, umbenennen, löschen, Farbe wählen / zurücksetzen.
2. Schmaler als ein Trenner und leicht eingerückt; seine Mods noch etwas weiter eingerückt.
3. Auf- und zuklappen (merkt sich den Zustand wie die Trenner). Klappt man den Trenner zu,
   ist alles darunter weg, auch die Unter-Trenner.
4. Verschieben: per Ziehen und per Rechtsklick „In Trenner verschieben“ (in einen anderen
   Trenner oder Unter-Trenner) und „In Profil verschieben“ / „Nach Default verschieben“
   (mit seinen Mods, wie ein Trenner).
5. Mods per Rechtsklick in einen Unter-Trenner verschieben; im Verschieben-Menü stehen die
   Unter-Trenner eingerückt unter ihrem Trenner.

**Was am Trenner gleich bleibt (Marc: „nichts an den Trennern ändern“):** Ein Trenner gilt
weiter für alles unter ihm — **auch für die Mods in seinen Unter-Trennern**:
- Teilen aus Default: Teilt man einen Trenner, kommen auch seine Unter-Trenner mit.
- Eigener Zielordner eines Trenners: gilt auch für die Mods im Unter-Trenner.
- Konfliktzählung am Trenner, Profil-Besitz, „Profil verschieben mit Trenner-Auswahl“:
  der ganze Block bis zum nächsten Trenner.
- Ein Unter-Trenner kann auch einzeln geteilt werden (wie eine Mod).

**Wie er gespeichert wird:** Wie ein Trenner ein leerer Ordner in `.mods/`, aber mit eigener
Endung: `Name_subseparator`. In `modlist.txt` steht er wie jeder Eintrag an seinem Platz.
Alle Stellen, die heute „endet auf `_separator`“ prüfen, bekommen zwei zentrale Helfer
(`is_separator` / `is_subseparator` und „Block bis zum nächsten Trenner“).

**Umfang:** 49 Dateien prüfen heute auf Trenner. Wichtigste: `core/mod_list_io.py`,
`core/mod_entry.py`, `core/shared_mods.py`, `core/mod_owners.py`, `core/profile_move.py`,
`core/_mod_deployer/deploy.py`, `core/overlay_staging.py`, `models/mod_list_model.py` +
`_mod_list_model/` (Zeilen, Ziehen), `widgets/_mod_list/` (Zeichnen, Einrücken, Zuklappen,
Filter), `_mainwindow/separators.py`, `move_menu.py`, `mod_context_menu.py`, `shared.py`,
`owners.py`, `groups.py`, `view_state.py`, Sammlungen (`collection_io.py`,
`nexus_collections.py`), Export/Import. Dazu Tests für jeden Punkt oben.

---

## Warnungen

1. **Großer Umbau (Teil C).** Trenner hängen an Deploy, Teilen, Profil-Besitz, Ziehen,
   Konflikten und Sammlungen. Ein Fehler kann Mods in den falschen Trenner, ins falsche Profil
   oder mit falschem Zielordner ins Spiel bringen. Darum: viele Tests, Prüfer, und vor dem
   ersten Start mit Unter-Trennern eine Sicherung der Profile.
2. **Veröffentlichung / ältere Versionen:** Ein Unter-Trenner ist ein neuer Eintrag in
   `modlist.txt`. Öffnet jemand die Instanz später mit einer **älteren Anvil-Version**, sieht er
   Unter-Trenner als leere Mods; die Mods darunter gehören dann zum Trenner darüber. Nichts geht
   verloren, aber es sieht falsch aus. Andere Mod-Manager kennen Unter-Trenner nicht — beim
   Export werden sie dort zu normalen Trennern (oder fallen weg).
3. **BG3 bekommt keine Unter-Trenner.** BG3 speichert Trenner anders (`bg3_separators.json`,
   `_mainwindow/bg3.py`), und BG3-Code darf ich nicht anfassen. „Systemweit“ heißt also: alle
   Spiele außer BG3. Soll BG3 sie auch bekommen, brauche ich dafür ausdrücklich deine Erlaubnis.
4. **Teil B schreibt in unsere Profildaten** (`shared_mods.json`, `active_mods.json` des neuen
   Profils). Davor immer Sicherung.
5. Nutzer müssen nichts zusätzlich installieren; läuft überall, wo Anvil läuft (Linux);
   Updates wie immer über das Flatpak / Release.

---

## Schritte (nach GO, am Stück)

1. Teil A: QSS in den Designs, Einzel-Striche aus `move_menu.py` raus, Test.
2. Teil C Kern: Helfer, Speichern/Lesen, Liste (Zeichnen, Einrücken, Zuklappen), Anlegen/
   Umbenennen/Löschen/Farbe, Ziehen, Verschieben-Menüs, Teilen/Besitz/Deploy/Sammlungen.
3. Teil B: Fenster + Aufruf beim ersten Koppeln (mit Unter-Trennern im Baum).
4. Texte in 7 Sprachen, CHANGELOG (englisch), Wiki (ARCHITEKTUR.md + Nutzer-Wiki).
5. Ganze Test-Sammlung, Starttest, 4 Prüfer bis 0 Befunde, Commit, Flatpak bauen.

## Was ich von Marc brauche

1. **A1:** Striche in allen drei Designs oder nur Cyberpunk?
2. **B — „Übernehmen von“:** Stimmt meine Bedeutung? Das neue Profil bekommt dieselben
   Default-Mods an/aus wie das gewählte Profil (nicht dessen eigene Mods, nicht dessen
   Reihenfolge).
3. **B — Auslöser:** „Zum ersten Mal mit Default verbinden“ = „Mit … koppeln“ (Rechtsklick an
   Default). Richtig?
4. **C — BG3:** ohne Unter-Trenner lassen (Vorschlag), oder darf ich BG3-Code dafür anfassen?
5. **GO** für alles, oder erst ein Teil (Vorschlag: A + C + B in einem Rutsch).

## Stand
- [x] Plan geschrieben (11.12.)
- [x] Antworten: A1 alle drei Designs; B-Bedeutung ja; B-Auslöser „Mit … koppeln“; BG3 ohne Unter-Trenner
- [x] GO 11.12.
- [x] Teil A
- [x] Teil C
- [x] Teil B
- [x] Texte, Wiki, CHANGELOG
- [x] Prüfer (Code 6 Runden, Architektur 5 Runden, beide 0 Befunde), Tests, Commit

---

## Teil C – Arbeitsliste (Bau, 11.12.)

Grundsatz: Ordner `Name_subseparator`; endet NICHT auf `_separator` → alle Block-Regeln (Teilen,
Zielordner, Besitz-Blöcke, Konflikte, Deploy) behandeln ihn wie eine leere Mod = gewollt.
Eigene Entscheidungen zu offenen Stellen:
- Einfügen „in Trenner X“ (In Trenner verschieben, Profil verschieben mit Trenner-Auswahl, Auffang):
  vor den ersten Unter-Trenner des Blocks (direkt unter den Trenner). Ziel Unter-Trenner: ans Ende
  seines Unterblocks.
- Gruppen dürfen Unter-Trenner-Grenzen nicht überschreiten (wie Trenner).
- Einen Unter-Trenner teilen/verschieben = mit seinem Unterblock.

Phasen:
1. [x] Erkennen: mod_entry, ModRow, Rolle, Anzeigename, Farbe, separator_label
2. [x] Modell/Zeichnen: kein Schalter, Schrift, Hintergrund, Einrückung (Unter-Trenner + seine Mods), Dreieck
3. [x] Zuklappen: tree._apply_separator_filter zweite Ebene, Klick, „alle zu/auf“
4. [x] Sortieren/Filter: proxy._build_ranks, filterAcceptsRow
5. [x] Aktionen: anlegen (Kontextmenü + Mehr-Menü), umbenennen (Endung), Farbe, löschen; nicht schalten,
       kein Detailfenster, aus Zählungen/Listen raus (aktiv-Zahl, Profilzahl, CSV, Crash-Helper, Markierung,
       Auch-in-Profilen, Nexus-Abfrage, keep_file_names, Gruppen)
6. [x] Verschieben: Ziehen (Unterblock), apply_visible_move, In Trenner verschieben (Ziele eingerückt),
       Profil verschieben (Block mit), visible_names/auto_sort bei getrennten Profilen
7. [x] Teilen: shared_names (Unter-Trenner zählt nicht als Mod), neu in anderen Profilen unten,
       Unter-Trenner teilen = mit Unterblock
8. [x] Sammlungen: build_manifest/analyze/apply, clean_name, collection_install
