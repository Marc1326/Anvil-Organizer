# PLAN: Nexus-Collections in Anvil installieren

Stand: 05.12.2026 – GO (alle 5 Empfehlungen übernommen) – im Bau

## Ziel (Marc, 05.12.)
Anvil soll Nexus-Collections installieren können. Heute zeigt Anvil bei einem Collection-Link nur
„Nexus-Collections werden noch nicht unterstützt“ (`anvil/_mainwindow/nexus.py:436`).

## Was ich gemessen habe (nicht geraten)
- **Dein Nexus-Konto hat Premium.** Damit kann Anvil Mods selbst herunterladen (wie bei „Alle Updates holen“).
- **Die Nexus-Schnittstelle liefert Collections** (GraphQL v2, `https://api.nexusmods.com/v2/graphql`,
  mit dem API-Schlüssel, den Anvil schon hat). Abfrage und Download haben im Test funktioniert.
- **Eine Collection ist nur eine Liste**, keine Mod-Dateien: ein kleines `.7z` mit `collection.json`.
  Getestet mit zwei Cyberpunk-Collections:

  | Collection | Mods | Größe der Mods | FOMOD-Auswahl | optional | Regeln |
  |---|---|---|---|---|---|
  | CET+Essentials | 11 | sehr klein | 0 | 0 | 0 |
  | Fem V NSFW mods Ver 2.5 | 692 | 42 GB | 31 | 45 | 10 (vorher/nachher) |

- **Was pro Mod in der Liste steht:** Nexus-Mod-Nummer, Datei-Nummer, Prüfsumme (md5), Größe,
  Pflicht/optional, eine „Phase“ (Reihenfolge beim Installieren), bei FOMOD-Mods die Auswahl des
  Autors **mit Namen** (z. B. „Which T-Bug body mod do you use?“ → „Curvy T-Bug“).
- **Zusätzlich:** Hinweise des Autors (Text), Regeln „Mod A vor Mod B“, und bei Cyberpunk eine
  Archiv-Reihenfolge von Vortex (`fbLoadOrders`).
- **Was Anvil schon kann und wiederverwendet wird:**
  Download-Verwaltung, Mods installieren, der FOMOD-Assistent mit Vorauswahl
  (`load_fomod_choices`), Profile + „Profile trennen“, die „Noch offen“-Liste von heute
  (`update_rest_dialog.py`).

## So soll es für dich aussehen
1. Auf Nexus bei einer Collection **„Mit Mod-Manager herunterladen“** klicken
   (oder in Anvil einen Collection-Link einfügen).
2. Anvil zeigt ein Fenster **„Collection installieren“**:
   - Name, Autor, Anzahl Mods, Gesamtgröße, **freier Platz auf der Platte**
   - die Hinweise des Autors
   - die Liste der Mods: Pflicht-Mods angehakt, optionale Mods zum An-/Abhaken
   - **schon vorhandene Mods** sind markiert („hast du schon, gleiche Datei“) und werden nicht doppelt geladen
   - Ziel: **neues Profil mit dem Namen der Collection** (Empfehlung) oder das aktuelle Profil
3. „Installieren“ → Anvil lädt und installiert alles nacheinander, mit Fortschritt und Stopp-Knopf
   (wie „Alle Updates holen“).
   - FOMOD-Mods bekommen automatisch die Auswahl des Autors. Passt sie nicht (Mod hat sich geändert),
     öffnet sich der FOMOD-Assistent mit dieser Auswahl vorausgefüllt.
4. Danach: Mods stehen unter einem **Trenner mit dem Namen der Collection**, sortiert nach Phase und
   den Regeln des Autors.
5. Was nicht geklappt hat, steht in der **„Noch offen“-Liste** mit Link zu Nexus.

## Fragen an dich
1. **Für wen?** Nur für dich oder für alle Nutzer (dann kommt es in ein Release)?
   **Empfehlung: für alle**, aber erst einmal nur auf `beta`.
2. **Welche Spiele zuerst?** **Empfehlung: Cyberpunk zuerst.** Bei Skyrim/Fallout kommen
   Plugin-Reihenfolge (plugins.txt) und Regeln für .esp-Dateien dazu, das ist ein eigener zweiter Schritt.
3. **Wohin?** Immer ein neues Profil pro Collection?
   **Empfehlung: ja, neues Profil.** Dein Vanilla-Profil bleibt dann unberührt.
4. **Mods, die du schon hast** (gleiche Datei-Nummer/Prüfsumme): wiederverwenden statt doppelt laden?
   **Empfehlung: ja.** Andere Version → neu laden, deine Mod bleibt, wie sie ist.
5. **Nutzer ohne Premium:** sollen sie auch etwas davon haben?
   **Empfehlung: ja**, aber einfach: Sie bekommen die „Noch offen“-Liste mit allen Links
   und klicken jede Mod auf Nexus selbst an. Automatisches Laden ohne Premium verbietet Nexus.

## Darauf muss ich dich hinweisen
- **Großer Aufwand.** Das ist die größte neue Funktion seit „Profile trennen“.
- **Speicherplatz:** Große Collections haben 40 GB und mehr. Anvil prüft vorher den freien Platz und
  entpackt im Anvil-Ordner (nicht im RAM-/tmp – das hatten wir heute).
- **Nexus-Grenzen:** Nexus erlaubt nur eine begrenzte Zahl Anfragen pro Stunde/Tag. Bei 700 Mods
  muss Anvil sparsam fragen. Ich messe die Grenze vorher an der Antwort von Nexus.
- **Schnittstelle kann sich ändern:** Die Collection-Abfrage ist bei Nexus nicht offiziell
  beschrieben. Ändert Nexus sie, muss Anvil nachgezogen werden.
- **Cyberpunk-Archiv-Reihenfolge:** Wir haben am 12.08. gemessen, dass bei Cyberpunk der
  **Dateiname** entscheidet, nicht eine Liste. Die Vortex-Reihenfolge (`fbLoadOrders`) übernimmt
  Anvil darum erst einmal **nicht**. ~~Ich zeige nur an, wenn sie anders wäre.~~
  **Entfällt (05.12.):** In beiden echten Listen (CET + Essentials und die große) ist die
  Reihenfolge leer – es gäbe nichts anzuzeigen, und das Format konnte ich nicht prüfen.
- **Nicht unterstützt (erster Schritt):** Mods von anderen Seiten als Nexus, Binär-Patches und
  „Datei-Überschreibungen“ aus Collections. Kommt so etwas vor, steht die Mod in der
  „Noch offen“-Liste mit Hinweis. (In beiden getesteten Collections kam es **nicht** vor.)
- **Keine Gefahr für deine Daten:** Neues Profil, vorhandene Mods werden nicht überschrieben.
- **Veröffentlichung:** Nichts zusätzlich zu installieren, läuft überall, wo Anvil läuft (Flatpak,
  AppImage, AUR). Keine Kosten. Datenschutz: Anvil spricht nur mit Nexus, mit dem eigenen Schlüssel
  des Nutzers. Neue Texte in alle 7 Sprachen.

## Schritte (nach GO, am Stück)
1. `anvil/core/nexus_collections.py`: Link lesen (`nxm://…/collections/<slug>/revisions/<n>`),
   Collection bei Nexus abfragen, `.7z` laden, `collection.json` prüfen und einlesen.
2. `anvil/core/collection_plan.py`: Abgleich mit vorhandenen Mods (Datei-Nummer, md5), Reihenfolge aus
   Phase + Regeln, FOMOD-Auswahl von Namen in Anvils Nummern umrechnen.
3. `anvil/dialogs/nexus_collection_dialog.py`: Fenster „Collection installieren“ (Theme wird vererbt,
   kein `setStyleSheet`).
4. `anvil/_mainwindow/collections.py`: eigener Ablauf zum Laden + Installieren. **Nutzt** Download-
   Verwaltung und Installation, baut „Alle Updates holen“ aber **nicht** um.
5. Profil anlegen, Trenner, Reihenfolge schreiben; danach „Noch offen“-Liste.
6. Tests mit beiden echten `collection.json` (als Testdaten), FOMOD-Vorauswahl, Abgleich, Reihenfolge,
   Platzprüfung, Abbruch mittendrin. Locales (7), CHANGELOG, Wiki.
7. 4 Prüfer bis 0 Befunde, volle Suite, Flatpak, Commit auf `beta`. Push nur auf Ansage.

## Was ich von dir brauche
- Antworten auf die 5 Fragen und **GO**.
- Am Ende einen **Praxistest**: die kleine Collection „CET+Essentials“ (11 Mods) in ein neues Profil.

## Stand
- [x] Messung: Premium, Nexus-Abfrage, zwei echte Collections gelesen (05.12.)
- [x] GO von Marc (05.12.): 1 alle Nutzer, erst `beta` · 2 Cyberpunk zuerst · 3 neues Profil · 4 vorhandene wiederverwenden · 5 ohne Premium Link-Liste
- [x] Bau (05.12.): core/nexus_collections.py, core/collection_plan.py, dialogs/nexus_collection_dialog.py,
      _mainwindow/collections.py + collection_install.py, Menü + nxm-Link, 7 Locales, CHANGELOG, Wiki ARCHITEKTUR;
      tests/test_collections.py (33, davon 2 mit echtem Hauptfenster), Gegenproben rot
- [x] Prüfer Runde 1 (05.12.): Code 1 HIGH/8 MEDIUM/11 LOW, Architektur 7 MEDIUM/6 LOW – alle behoben.
      Dabei umgesetzt: Skyrim/Fallout/Starfield (Plugin-Reihenfolge) werden abgewiesen (= Entscheidung 2
      „Cyberpunk zuerst“); FOMOD-Assistent vorbelegt mit dem, was noch passt; Script-FOMOD → Rest-Liste;
      „Nochmal versuchen“ nur im Zielprofil; Testdaten tests/data/ (CET+Essentials, Auszug neutralisiert)
- [x] Prüfer Runde 2 (Code 3 MEDIUM + 12 LOW, Architektur) – alles behoben, 68 Collection-Tests, Suite 2397 grün (05.12.)
- [x] Prüfer Runde 3 (Code 1 MEDIUM + 5 LOW, Architektur 1 MEDIUM + 9 LOW) – alles behoben, 77 Collection-Tests grün
  (Suite: 2405 grün, 1 fremder Test hing, weil Marc gerade Cyberpunk spielt – `_refuse_while_game_runs` sieht das echte Spiel)
- [x] Prüfer Runde 4 (Code 1 LOW, Architektur 3 LOW), Runde 5 (Architektur 0; Code 1 MEDIUM + 1 LOW),
  Nachprüfung Runde 6 (1 LOW) – alles behoben, je mit Test und Mutationsprobe; 82 Collection-Tests grün
- [x] Commit auf beta (nur Collection-Dateien; die parallele Arbeit „geteilte Reihenfolge“ bleibt ungestaged)
- [x] Nach dem Spiel: Kopplungs-/Hilfe-Tests grün (135), Flatpak gebaut aus dad0cca (ohne die halbfertige
  „geteilte Reihenfolge“)
- [ ] Praxistest durch Marc
