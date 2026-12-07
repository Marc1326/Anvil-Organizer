# Plan: Neue Versionen auf GitLab veröffentlichen

Stand: 05.12.2026 · **ÜBERHOLT (07.12.):** Marc lehnt die GitLab-Kontobestätigung ab. Anvil 2.0 erscheint auf
GitHub, GitLab bleibt nur Sicherungskopie → `docs/PLAN-release-github-2.0.md`. · Zweig `beta`

## Antworten (Marc, 05.12.)

- **1 → A:** Gebaut wird automatisch auf GitLab.
- **2 → B, aber nur für Anvil 2.0:** GitHub bleibt bei 1.9 stehen (letzter Release v1.9.1, `main` = `4561dc2`).
  Anvil 2.0 und alles danach gibt es nur noch auf GitLab. Ab jetzt wird **nichts mehr nach GitHub
  gepusht** (auch `beta` nicht).
- **3 → A:** Fehler melden, Wiki, CHANGELOG und „Neu in Anvil“ zeigen auf GitLab.
- **Version:** Der Umbau seit letzter Woche ist so groß, dass der erste GitLab-Release **v2.0.0** wird
  (heute steht überall 1.9.0).
- **4 → A:** Webseite bleibt auf GitHub; Download-Knöpfe zeigen erst ab dem 2.0-Release auf GitLab.
- **v1.9.1 → A:** letzte 1.x auf GitHub (v1.9.0 + 2 Fixes + AppImage-Module), mit Hinweis auf GitLab. **GO am 05.12.**

### Wo 1.x aufhört und 2.0 anfängt (gemessen 05.12.)

- **v1.9.0** (04.10., letzter Release) enthält **nichts** vom neuen Stand.
- Danach kamen **28 Commits vor dem Cyberpunk-Design**, alle vom 28.11. und noch nicht veröffentlicht:
  Aufräumen, große Dateien aufgeteilt, klassische Themes entfernt, Sicherung, AudioXL/REDGraph.
  Der letzte davon ist `b60b675`.
- **Ab `d9d05bc` (Neues Design Cyberpunk, 28.11.)** kommen 51 Commits bis `beta` → das ist Anvil 2.0.
- **Achtung:** `main` auf GitHub steht auf `f7cfc3c` (29.11.) + README-Hinweis `4561dc2` und enthält damit das Cyberpunk-Design.
  Wer Anvil per Git von GitHub benutzt und auf „Update“ geklickt hat, hat es schon. Zurückdrehen ginge
  nur mit einem Force-Push auf ein öffentliches Projekt – das empfehle ich nicht.
- **Korrektur Marc (05.12.):** Auch das Entfernen der alten Theme-Funktionen (`71b6a03`, selbst
  erstellte Themes wie in der Referenz) gehört zu 2.0, nicht zu 1.x.
- Damit bleiben vor der Grenze nur **2 Fixes** (linear direkt nach v1.9.0, Tag ohne Umbau möglich):
  `869cc29` Frameworks und Presets gehen beim Aufklappen wieder sichtbar auf,
  `3aaec7b` Sicherung nimmt die Ladereihenfolge wieder mit.
- Weitere Fixes aus dem Aufräum-Tag auf 1.x übertragen (geprobt in einem Wegwerf-Worktree):
  `7ffbac7` (AppImage-Module für Cyberpunk/Ghost Recon) passt sauber; `c9bb710` (Absturz Gruppenfarbe),
  `e9c2a1f` (Sicherung erweitert), `b60b675` (AudioXL/REDGraph) haben Konflikte – die Dateien wurden
  danach aufgeteilt.
- Entschieden (Marc, 05.12.): **v1.9.1** = v1.9.0 + diese 2 Fixes + AppImage-Module, letzte 1.x auf GitHub.


## Stand (05.12., abends)

- **v1.9.1:** Zweig `v1` (ab `3aaec7b` + `7ffbac7`), auf GitHub gepusht, Tag + Release-Entwurf, 4 Builds
  – **veröffentlicht** (alle 7 Dateien, gilt als „Latest“). README auf GitHub `main` mit Hinweis (`4561dc2`),
  Release-Text mit `git remote set-url`-Hinweis für Git-Nutzer.
- **GitLab:** `.gitlab-ci.yml` (scripts, appimage + .deb, flatpak, rpm, snap → Paketablage),
  `release.sh` nur noch GitLab (`--publish` zum Fortsetzen), Installer über GitLab-API (Betas werden
  übersprungen), Links in Anvil/Paketen/README/CONTRIBUTING → GitLab, Issue-Vorlagen in
  `.gitlab/issue_templates/`, Tests `tests/test_release_gitlab.py`. Wiki-Commit `15710e5`
  (Downloads/Issues/clone → GitLab) + `e856f40`, **ins GitLab-Wiki gepusht** (Remote `gitlab`, Zweig `main`,
  40 Seiten). Das Wiki-Repo pusht ab jetzt nur noch nach `gitlab`.
- **Beta:** GitLab kennt keine Vorab-Version → eine Beta bekommt keinen Release (sonst „neueste“),
  nur Tag + Dateien in der Paketablage. Normale Version: `release.sh` bricht ohne `## [x.y.z]` im CHANGELOG ab.
- **Probelauf:** Pipeline sofort abgebrochen: „The pipeline failed due to the user not being verified.“
  → Marc muss sein GitLab-Konto bestätigen. Probe-Tag `v0.0.1b1` und Pipeline wieder gelöscht
  (lokal liegt der Tag noch, Worktree in `$CLAUDE_JOB_DIR/tmp/probe`).
- **Später, beim 2.0-Release:** Webseite (index.html/goodbye.html auf GitHub `main`) Download-Knöpfe auf
  GitLab; `beta` → `main` auf GitLab; GitHub-Abläufe abschalten. `GameSupportURL` in den Spiel-Plugins
  wird nirgends angezeigt – bleibt.

## Ziel

Neue Anvil-Versionen erscheinen ab jetzt auf **GitLab**
(https://gitlab.com/Marc13261/anvil-organizer), nicht mehr auf GitHub. `./release.sh <Version>`
soll wie bisher alles in einem Rutsch machen – nur eben auf GitLab.

## Was ich gemessen habe

- **GitLab-Projekt:** öffentlich, Build-Jobs sind an, Shared Runners sind an. `glab` ist angemeldet
  (Marc13261). Der Zweig `beta` liegt dort schon (Stand `2174d10`).
- **`release.sh` kann nur GitHub:** `git push origin` (= GitHub), `gh release create/edit/download`,
  Tarball-Adresse von github.com, Links am Ende.
- **Gebaut wird auf GitHub:** 4 Abläufe in `.github/workflows/` (AppImage + .deb, Flatpak, RPM, Snap).
  Jeder startet bei einem Tag `v*` und hängt seine Datei an den GitHub-Release. Der Snap-Ablauf lädt
  zusätzlich in den Snap Store (`snapcraft upload --release=edge`).
- **Weitere Stellen, die auf GitHub zeigen:**

  | Wo | Was |
  |---|---|
  | `install-flatpak.sh`, `Anvil-Organizer-installer.sh` | holen die neueste Version über die GitHub-API; im README per `curl …raw.githubusercontent…` |
  | `packaging/aur/PKGBUILD` | `url=` und Quell-Tarball von GitHub |
  | `packaging/flatpak/*.metainfo.xml` | Links zu Fehlerliste und Code, ein Bild |
  | `anvil/_mainwindow/menus.py`, `menus_classic.py` | Menü: Wiki, Fehler melden, GitHub-Knopf |
  | `anvil/core/whats_new.py` | Link zum CHANGELOG |
  | `anvil/locales/*.json` | `deployment_wiki_url` (Wiki auf GitHub) |
  | `anvil/plugins/plugin_loader.py`, `game_cyberpunk2077.py` | Wiki-Links |
  | `README.md` | Abzeichen, Download-Links, `git clone` |
  | `anvil/core/update_checker.py` | Git-Nutzer holen Updates von **ihrem** `origin` (bei fast allen GitHub) |

- **Bleibt, wie es ist (kein GitHub-Problem):** die App-ID `com.github.Marc1326.AnvilOrganizer`,
  Links zu fremden Projekten (ReShade-Shader, appimagetool, GoodbyeWindows).

## Entscheidungen (Marc)

1. **Wo werden die Dateien gebaut?**
   - **A) Auf GitLab, automatisch wie bisher (würde ich nehmen).** Ich schreibe eine `.gitlab-ci.yml`
     mit denselben 4 Bauschritten. Dein PC bleibt frei.
     Haken: GitLab gibt kostenlosen Projekten nur ein begrenztes Kontingent an Bau-Minuten im Monat.
     Wie viel ein Release verbraucht, messe ich beim ersten Probelauf.
   - B) Auf deinem PC. `release.sh` baut alles selbst und lädt es hoch. Kein Kontingent, aber dein PC
     ist bei jedem Release einige Minuten beschäftigt. Snap und RPM zu bauen braucht zusätzliche
     Programme auf deinem PC.
2. **Was passiert mit GitHub?**
   - **A) Bleibt als Spiegel (würde ich nehmen).** Der Code wird weiter auch dorthin gepusht, aber
     dort gibt es keine Releases mehr. Der letzte GitHub-Release und das README bekommen den Hinweis
     „Neue Versionen gibt es auf GitLab“. Wer Anvil per `git clone` von GitHub hat, bekommt seine
     Updates weiter.
   - B) GitHub wird archiviert, also nur noch lesbar. Dann bekommen Git-Nutzer **still** keine Updates
     mehr – Anvil sagt ihnen nichts davon.
3. **Wohin zeigen die Links in Anvil** (Fehler melden, Wiki, CHANGELOG, „Neu in Anvil“)?
   - **A) Alles auf GitLab (würde ich nehmen).** Fehler werden dann auf GitLab gemeldet. Dafür muss das
     Wiki auch auf GitLab stehen – liegt es dort schon (`anvil-wiki`)? Das prüfe ich vor dem Bauen.
   - B) Nur die Downloads auf GitLab, Fehler und Wiki bleiben auf GitHub.
4. **Die Webseite anvil-organizer.net** läuft über GitHub Pages (`CNAME`).
   - **A) Bleibt auf GitHub (würde ich nehmen)** – nur die Download-Knöpfe zeigen auf GitLab.
   - B) Umzug zu GitLab Pages. Dann musst du beim Anbieter deiner Domain einen Eintrag ändern.

## Warnungen

- **Wer Anvil schon hat, merkt den Umzug nicht von selbst.** Flatpak- und AppImage-Nutzer holen
  Updates von Hand. Darum gehören die Hinweise aus Entscheidung 2 auf GitHub, sonst suchen alle weiter
  dort.
- **Snap Store:** Das automatische Hochladen braucht deinen Snapcraft-Schlüssel. Auf GitHub liegt er
  als Geheimnis im Projekt. Auf GitLab musst **du** ihn selbst als geschützte CI-Variable eintragen. Ich
  sage dir genau, wo. Ich fasse ihn nicht an.
- **AUR:** Das PKGBUILD lädt den Quellcode künftig von GitLab. Die Prüfsumme dafür rechnet
  `release.sh` wie bisher nach dem Tag aus.
- **App-ID nicht ändern:** `com.github…` bleibt. Eine neue ID wäre für Flatpak ein anderes Programm.
  Einstellungen und Daten der Nutzer lägen dann woanders.
- **Kosten/Recht:** GitLab ist für öffentliche Projekte kostenlos (bis auf das Minuten-Kontingent).
  Keine neuen Nutzerdaten, nichts Neues zu installieren, läuft überall wie bisher.
- **Gut an GitLab:** Ein veröffentlichter Release lässt sich dort nachträglich ergänzen. Das Problem
  von v1.7.0 – `install-flatpak.sh` fehlt für immer, weil GitHub den Release gesperrt hat – kann dort
  nicht passieren.

## Schritte (nach GO)

1. `.gitlab-ci.yml`: die 4 Bauschritte aus `.github/workflows/` übertragen (bei 1A). Start bei einem
   Tag `v*`. Die Dateien kommen in die Paketablage des Projekts, und der Release bekommt Links darauf.
2. `release.sh` umbauen:
   - Push und Tag nur nach `gitlab` (Entscheidung 2B: nichts mehr nach GitHub).
   - Release über die GitLab-API (`glab api`), Links auf die Paketablage.
   - Auf die Pipeline warten, nicht mehr auf GitHub Actions.
   - Dateien nach `release/` laden, Prüfsumme für das PKGBUILD von GitLab holen.
   - Am Ende den GitLab-Link ausgeben.
   - Beta: kein Release (GitLab kennt keine Vorab-Version), nur Tag + Paketablage.
3. `install-flatpak.sh` und `Anvil-Organizer-installer.sh`: neueste Version über die GitLab-API holen.
   Die alten Befehle mit `curl …githubusercontent…` holen weiter die Skripte von GitHub `main` – die
   installieren 1.9.1 (GitHub-API).
4. Links umstellen, je nach Entscheidung 3 und 4: Menüs, „Neu in Anvil“, Wiki-Links, metainfo, PKGBUILD,
   README.
5. Hinweis „Neue Versionen auf GitLab“ im GitHub-README und im Release v1.9.1 – **erledigt** (Marcs Ja, 05.12.).
6. **Probelauf** (Tag `v0.0.1b1` auf `gitlab/beta` + CI-Dateien, nichts Unveröffentlichtes): prüfen, ob
   AppImage, .deb, Flatpak, RPM und **Snap** ankommen, AppImage-Inhalt mit v1.9.1 vergleichen, Minuten
   messen. Danach Tag, Pipeline und Paket wieder löschen. **Wartet auf Marcs Kontobestätigung.**
7. Tests für die geänderten Skripte, soweit sie sich ohne Netz testen lassen. Dazu die Prüfer laut
   CLAUDE.md, Wiki und Gedächtnis nachziehen, Commit.
8. Die GitHub-Abläufe (`.github/workflows/`) bleiben bis zum ersten echten GitLab-Release liegen. Erst
   danach schalte ich sie mit deinem Ja ab.

## Beim 2.0-Release (Reihenfolge)

1. Die 2 eigenen Commits auf dem lokalen `main` stecken schon in `beta` (`e5b86df` = `ae7267a`,
   `07a685f` ebenso) – **nicht** cherry-picken (Konflikt in `instance_manager.py`).
2. GitHub-`main` hat `4561dc2` (README-Hinweis), den Git-Nutzer schon geholt haben können. Damit
   `git pull --ff-only` nach dem Umstellen auf GitLab klappt: `git merge -s ours origin/main` in `beta`.
3. CHANGELOG: `[Unreleased]` → `## [2.0.0] — <Datum>`, Text englisch (wird Release-Text).
4. `beta` → `main` (lokal + `gitlab`); lokaler `main` hat 2 eigene Commits und weicht ab – mit Marc klären
   (zurücksetzen = Git-Rollback, nur mit Frage).
5. `./release.sh 2.0.0` vom Zweig `main`.
6. Webseite (index.html/goodbye.html auf GitHub `main`): Download-Knöpfe auf GitLab (Entscheidung 4A).
7. GitHub-Abläufe abschalten (mit Marcs Ja). AUR: Das AUR-Paket steht dort auf 1.6.1, `anvil-organizer-git`
   gibt es nicht – PKGBUILD im Repo ist aktuell, Hochladen ins AUR macht Marc bzw. eigener Schritt.

## Was ich von Marc brauche

1. GitLab-Konto bestätigen: https://gitlab.com/-/identity_verification – dann Probelauf (Schritt 6).
2. Für Snap im Store: CI-Variable `SNAPCRAFT_STORE_CREDENTIALS` (geschützt, maskiert) unter
   Einstellungen → CI/CD → Variablen – nur wenn der Snap-Bau im Probelauf klappt.
