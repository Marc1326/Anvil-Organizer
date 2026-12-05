# Changelog

## [Unreleased]

> **Anvil 2.0 is released on GitLab:** https://gitlab.com/Marc13261/anvil-organizer — downloads, wiki and bug reports are there now. The GitHub repository stays at 1.9.

### Neuer Aufbau im Design Cyberpunk
**Anvil Dunkel und Anvil Hell behalten den gewohnten Aufbau** — Menüleiste, Profil-Reiter, Spiel-Seitenleiste rechts mit Cover und Starten, Frameworks und Presets unter der Mod-Liste. Dort ändert sich nichts.

Das Design **Anvil Cyberpunk** hat einen eigenen Aufbau mit Kästen. Es fällt keine Funktion weg, manches steht nur an einem anderen Platz:
- **Oben links** ein Kasten mit den Reitern **Downloads · Spielstände · Daten · Plugins** (im gewohnten Aufbau rechts in der Seitenleiste). Seine Höhe lässt sich mit der Maus ziehen. „Neu laden“, „versteckte Dateien“ und der Filter stehen in einer Zeile unter der Download-Liste.
- **Oben rechts** die **Frameworks** — gleiche Einträge, an/aus, Rechtsklick-Menü und Archive hineinziehen wie bisher.
- **Links** die **Profile als Karten** mit Name, „AKTIV“ und wie viele Mods an sind. Darunter **+ Neu · Umbenennen · Löschen** (Löschen fragt nach). Doppelklick benennt um, Rechtsklick löscht, Ziehen sortiert — wie bei den Profil-Reitern. Unten **Einstellungen**, der Knopf für die Desktop-Verknüpfung und der große **STARTEN**-Knopf mit der Programm-Auswahl ▾.
- Zwischen Profilen und Mod-Liste eine **schmale Filter-Leiste**: „»“ klappt das Filter-Panel auf, dazu Schnellfilter für Aktiviert, Deaktiviert, Konflikt gewinnt und Konflikt verliert.
- **Mitte** die Mod-Liste. Im Kopf: **+ Mod installieren**, **Nexus**, **Sortieren** (Sortierung und Spaltenwahl, wie per Rechtsklick auf die Spaltenköpfe) und **⋯** (das Menü der Profil-Reiter: Trenner anlegen, alle auf-/zuklappen, alle an/aus, Neu laden, Export/Import). Daneben Suche, Mod-Zähler und **Filter**. Presets bleiben unter der Liste.
- **Rechts** die **Mod-Details** der angeklickten Mod: Übersicht (mit Vorschaubild und CET-Codes), Dateien, Voraussetzungen, Konflikte. Der Detail-Dialog per Doppelklick mit allen Reitern bleibt.
- **Keine Menüleiste:** alles daraus steckt im Knopf **☰** oben links, die Hilfe im **?** oben rechts. **Alle Tastenkürzel bleiben** (Strg+M, Strg+N, Strg+F, Strg+E, Strg+S, Strg+H, F5). Die Instanz-Auswahl mit kleinem Spiel-Cover, Hell/Dunkel und die Benachrichtigungen (als Glocke) sitzen rechts in der Werkzeugleiste.
- In der Werkzeugleiste fehlen nur die doppelten Knöpfe „Profile“, „Einstellungen“ und „Mod installieren“ (stehen im Fenster). Der Zähler „Aktiv x / y“ steht neben der Suche.
- Ohne Menüleiste entfallen hier die Schalter für Menü- und Hauptleiste, die Einstellung „Alt-Taste zeigt die Menüleiste“ und die Symbolgröße der Werkzeugleiste. Der Knopfstil (nur Text / nur Symbole / beides) und die Statusleiste stehen unter ☰ → Ansicht.
- Die Größen der Kästen werden gespeichert — getrennt von denen des gewohnten Aufbaus. Wer zwischen den Designs wechselt, findet beim Zurückwechseln seine alten Größen wieder.

**Design wechseln:** Die Farben wechseln wie bisher sofort. Der Aufbau wird beim Start gebaut — wer zwischen Dunkel/Hell und Cyberpunk wechselt (in den Einstellungen oder mit dem Hell/Dunkel-Knopf), bekommt den Hinweis mit **„Jetzt neu starten“**. Anvil räumt dann wie beim Beenden auf und startet von selbst neu; „Später“ lässt den Aufbau bis zum nächsten Start, wie er ist.

### OverlayFS
- **OverlayFS is no longer experimental.**
- **Security update for the overlay helper – please set it up again.** If you set up “Overlay without password” before, Anvil shows a warning on start: choose **Set up again** (asks for the password once) or **Remove**. The old helper ran with full root rights and did not check what it mounted or deleted.
- The helper now drops root right away. The overlay is built in a user namespace with only your own rights and then attached to the checked game folder. Files that belong to other users (or root) can no longer be read, changed or deleted through it.
- New requirements: **Linux 5.11 or newer** and **python3** on the system. Without a setup there is no longer any file written to your home folder; the helper is passed as text.
- Cancelling the password prompt while mounting aborts the game start with a message; cancelling it while unmounting says the mod layer is still mounted (instead of failing silently). After a cancel Anvil does not ask again for 30 seconds.
- Without any active mods the game starts without mounting anything.
- Two target folders that lie inside each other (separator target paths) are refused with a message.
- If a program still works in the game folder (a launcher or Wine helper, also inside the Proton/Flatpak sandbox), Anvil does not unmount and says so; folders on a FUSE drive without `allow_other` and write-protected target folders (read-only, or with locked files inside via `chattr +i`/`+a`) are refused. A game folder on a `noexec` drive stays `noexec` through the overlay.
- Overlay markers are now stored as `user.overlay.*`. Old `trusted.overlay.opaque` markers in an existing `.overwrite` (from the experimental overlay in 1.9.x) no longer apply; deletion markers still work.

### Profile
- **Own load order per profile:** every profile now has its own load order with its own separators (`.profiles/<profile>/modlist.txt`). Reordering only changes the current profile; new mods, separators, collections and presets are placed in the current profile and only added to the others (see below). Deploy (symlink, overlay, GRB) reads the order of the profile the game is started with; how mods are deployed is unchanged. On the first start Anvil makes a backup and copies the previous shared order into every profile — no profile ends up empty and nothing changes in the game. `.profiles/modlist.txt` is still written (as the order of Default) for older Anvil versions. A mod installed in one profile (or a mod folder copied into `.mods` by hand) lands at the very top of all other profiles (off), a new separator at the bottom. With *Separate profiles*, moved mods and separators keep their place from the source profile in the target profile's order (in their separator's group). Mods that are already enabled in the target profile (e.g. shared from Default) keep their place there, and a moved separator stays where it is if mods below it are already enabled in the target profile, so that profile's load order does not change. A new profile starts empty: order like Default, no mod enabled. Mods shared from Default stay at their real place in the profile's own order, with a tinted background and switchable only in Default; newly shared ones go to the very bottom (lowest priority), so the profile's own mods win. The separate “From Default” section below the mod list is gone. Backups now contain the order of every profile; older backups (one order for all) still restore, giving that order to every profile. If an older Anvil version changed `.profiles/modlist.txt` in the meantime, that order becomes the order of Default on the next start (after a backup).
- **Mods aus Default in anderen Profilen einschalten:** Im Profil Default per Rechtsklick „In Profilen aktivieren …“ — je Profil ein Schalter, für eine Mod oder einen ganzen Trenner (dann auch für Mods, die später darunter landen). In den anderen Profilen stehen diese Mods farbig hinterlegt in der Liste und werden nur in Default geschaltet. Teilen aufheben schaltet sie dort wieder aus. Frameworks werden nicht geteilt.
- **Profile trennen** (Einstellungen → Allgemein, anfangs aus): Jedes Profil zeigt nur seine eigenen Mods, gemeinsame liegen in Default und werden von dort geteilt. Beim Einschalten sortiert Anvil jede Mod in das Profil, in dem sie an ist (in mehreren Profilen an → Default und geteilt); im Spiel ändert sich nichts. Neu installierte Mods gehören dem aktuellen Profil. Rechtsklick „Nach Default verschieben“ bzw. in Default „In Profil verschieben“ — das An/Aus wandert mit. Wird eine Mod unter einem geteilten Trenner in ein Profil verschoben, gilt der Trenner für sie nicht mehr. Die Mods eines gelöschten Profils gehen nach Default, ebenso Mods eines Profils, das es nicht mehr gibt. Ein neu angelegtes Profil beginnt leer — Gemeinsames teilt man aus Default. Ausschalten zeigt wieder alles und nimmt das Teilen zurück, das beim Einschalten entstanden ist.
- **Default is the master switch for shared mods:** a shared mod only loads in other profiles while it is enabled in Default. Switching it off in Default hides it everywhere; switching it on again brings it back at its old place in each profile. When *Separate profiles* is turned on, mods it shares are also enabled in Default, so nothing changes in the game.
- **Move mods directly between profiles:** with *Separate profiles*, right-click → “Move to profile ▸” now lists every other profile too, not only Default.

### Änderungen
- **Mod updates with one click:** click the update symbol (arrow in a circle) in the Version column to get the update – same as right-click → “Get update”, without the menu.
- **Get all updates …** (main menu, right-click → Query Nexus Info, or click the message after “Check for mod updates”): a window lists every mod with an update, grouped under its separator, each with a switch (all on at first; click a switch, the mod name or its version to leave a single mod out; the switch or name of a separator heading turns the whole group on or off, and its switch stays on while any mod in it is on). Anvil then downloads and replaces them one after another with a progress window and a **Stop** button, and shows a summary at the end. Old versions go to `.backups/Mod-Updates` as before. Mods Anvil cannot download directly (installed file unknown, or no newer file listed on Nexus) are shown greyed out (only via the Nexus page), as are frameworks (they install differently, also into the game folder – update them the way you first installed them). FOMOD mods are marked in the list and still show their installer, pre-filled with the previous choices; cancelling it skips the mod and the next one continues. Presets are not part of it (they have their own area). An update of a normal mod no longer asks whether to install it as a framework. Needs Nexus Premium for direct downloads – without it Anvil stops after two refused downloads instead of opening a browser tab per mod. Not available while the game is running. Double-click on the symbol still opens the mod details; Ctrl/Shift-click only selects.
- **What is left after “Get all updates”:** if mods failed, were skipped or can only be updated via the Nexus page, a window lists them at the end instead of the summary message (frameworks stay out). Each row shows the versions, the reason and an **On Nexus** button that opens the mod's files page; download the new file there and install it from the Downloads tab, and Anvil asks whether to replace the old version (as with the update symbol of a greyed-out mod). Replaced rows get a ✓. **Try again** runs the batch once more for the mods Anvil can download itself. The window does not block Anvil; after closing it, a click on the message in the notification bell opens it again. Bell messages can now be clickable in general.
- **Install Nexus collections:** “Download with Mod Manager” on a collection page (or main menu → *Install collection from Nexus …* and paste the link) opens a window with the collection’s name, author, notes and all its mods: required ones are on, optional ones off (also optional ones you already have), mods you already have (same Nexus file) are reused instead of downloaded again, and mods Anvil cannot fetch itself (other sites, patches) are listed separately. It shows how much disk space is needed and how much is free (archives already in the Downloads folder are used instead of being downloaded again); if space is tight it warns, and only blocks when the mods cannot fit at all. By default everything goes into a **new profile** named after the collection (or into the current profile). Anvil then downloads and installs one mod after the other with a progress window and a **Stop** button – without asking for names; FOMOD installers get the author’s choices automatically (if they no longer fit, the installer opens with whatever still matches pre-selected). Installers with a script and the plugin order are not supported. The mods end up under a separator with the collection’s name, sorted by the author’s phases and “before/after” rules (the top mod wins); in a new profile your existing mods that the collection uses go there too, in the current profile your own order stays as it is. Anything that is left opens in a list with a link to the mod’s page, the author’s notes and **Try again** (only in the profile the collection was installed to). With “Separate profiles”, mods of the target profile itself and mods that belong to Default and are enabled there are reused; mods of other profiles are downloaded again. Needs Nexus Premium for downloads (without it, Anvil stops after two refused downloads and the list with links remains). Cyberpunk 2077 and other games without a plugin load order for now – Skyrim, Fallout, Starfield and Baldur’s Gate 3 collections are not supported yet.
- **Mod details show the Nexus preview image** above the tabs (Cyberpunk layout). The image address is saved with the Nexus info; for installed mods with a Nexus ID Anvil asks Nexus once when the mod is shown. Images are cached in `<Anvil folder>/cache/nexus-bilder/`. Clicking the image opens the Nexus page.
- Mod details: the arrows of the tab bar now switch to the previous/next tab (they seemed to do nothing).
- **ReShade assistant takes the setup from reshade.me:** select the downloaded `ReShade_Setup_….exe` (it is only unpacked, never run); Anvil takes the matching ReShade DLL from it. A new **Shaders** tab shows the same 46 shader packages as the official installer to tick, downloads them straight from GitHub, remembers their version and checks for updates (also once a day on start, via the bell). The status page shows the Steam launch option `WINEDLLOVERRIDES="dxgi=n,b" %command%` with a copy button, which Proton needs to load ReShade. Uninstalling ReShade also removes the shaders Anvil installed.
- **Archives with Windows paths install correctly:** some archives (e.g. REDGraph) store paths with backslashes (`red4ext\plugins\…`). Anvil unpacked them as single files with backslashes in the name, so the mod or framework never landed in its folder (a framework stayed greyed out). They now become real folders; entries leading outside the archive folder are skipped.
- Frameworks list: locked frameworks no longer show a lock emoji in front of the name (hard to recognise); the row gets a subtle glass layer with a small drawn lock at its right end instead, in the colours of every design.
- Short notifications (toasts) now use the colours of the current design instead of a fixed teal.
- Framework version: if an archive has no `.meta` file (downloaded in the browser), Anvil reads the version from the Nexus file name (e.g. `RED4ext-2380-1-31-1-….zip` → 1.31.1).
- **Update several mods at once:** when installing several archives and a mod already exists, the question now has a **“Replace all”** button: this and every further existing mod is replaced without asking again; category, notes and colour of the old mod are kept. The right-click entry “Install mod…” now also accepts several archives, like the button.
- **Updating a framework now really takes effect:** if the framework also lies in the mod folder (e.g. ArchiveXL), Anvil updates it there too. Before, only the game folder got the new version, and with OverlayFS the game kept loading the old one from the mod folder. After a framework install or update Anvil shows a clear message and writes it to the log.
- **Mod details now have four tabs like other managers:** Overview, Files, Requirements, Conflicts. The other tabs (categories, text files, INI, images, ESPs) stay in the detail dialog (double-click). For Cyberpunk 2077 the overview lists the **CET codes** found in the mod's text files, each with a copy button. *Requirements* shows what the author lists on Nexus, marked as installed or missing, for every mod with a Nexus ID.
- Nach einem Update zeigt Anvil einmal das Fenster **„Was ist neu“** (nicht bei einer frischen Installation).
- **Von den bisherigen Designs bleiben nur „Anvil Dunkel" und „Anvil Hell"** (neu dazu kommt „Cyberpunk", siehe unten). Die neun alten Themes (Dracula, Nord, Cyberpunk, Paper Dark …) sind entfernt, ebenso eigene .qss-Dateien und der Farbeditor dafür. Wer ein altes Theme benutzt hat, sieht nach dem Update „Anvil Dunkel". Akzentfarbe und Zeilenhöhe lassen sich weiter einstellen. Im Ordner-Menü der Werkzeugleiste fehlt deshalb auch „Anvil-Styles-Ordner öffnen".
- „Nach Updates suchen" steht jetzt im Hilfe-Menü (nur bei einer Installation aus dem Git-Repository).
- Ausgegraute Platzhalter in Menüs, Kontextmenü und Einstellungen, die nie funktioniert haben, sind entfernt. Der Spenden-Knopf ist vorerst weg.
- Im Instanz-Assistenten fehlt das Häkchen „Automatische Archiv-Invalidierung" — es tat nichts.
- Im Tab „Textdateien" der Mod-Details stehen keine Platzhalter-Dateien mehr, wenn eine Mod keine Textdateien hat.
- **Neues Design „Cyberpunk“** (Einstellungen → Style): eckig, leuchtende Rahmen, Schreibmaschinenschrift für Zahlen; acht Farbpaare zur Wahl: fünf leuchtende (Neon, Klassisch, Matrix, Blutrot, Violett) und drei gedämpfte (Nacht, Glut, Tiefsee). Bei Dunkel und Hell gibt es neu die Akzentfarbe Magenta.
- Cyberpunk 2077: **AudioXL** und **REDGraph** werden als Frameworks erkannt (REDGraph braucht z. B. Atmos 2077).
- **Die Sicherung nimmt mehr mit:** pro Profil Plugin-Liste, Gruppen und Spiel-Einstellungen, dazu An/Aus der Frameworks, eigene Eigenschaften und die FOMOD-Auswahl jeder Mod. Später dazugekommene Plugins behalten beim Wiederherstellen Platz und Zustand. Die gesicherten Spiel-INIs des Profils, dem die INIs im Spiel gerade gehören, schreibt Anvil wie beim Profilwechsel ins Spiel (überschreiben, nie löschen) — außer das Spiel läuft oder „Lokale INIs" ist aus.

### Fixes

- FOMOD installer: options from steps that are hidden by a later choice are no longer installed.
- A mod name with “%” no longer causes an error after installing, and its archive size/date show up in the mod list.
- Anvil could crash when the search box above the mod list was cleared (×) while a mod was selected: highlighting its conflict partners during the list rebuild made the list rebuild again, endlessly.
- Installing or updating a very large mod (several GB, e.g. Named NPCs AIO 4K) could fill the temporary folder: in the Flatpak it shares a few GB of memory with the desktop. Every install after it failed, and the half-unpacked files stayed behind. Anvil now unpacks into `<Anvil folder>/cache/entpacken` on disk, cleans up after a failed install and removes its own leftovers there on start.
- Downloads over 2 GB flooded the log with overflow errors while showing their progress.
- Clicking “Mod Manager Download” on Nexus a second time while the same file was still loading started a second download into the same file, which could break the archive. Anvil now shows “already being downloaded” instead.
- Cyberpunk mods that ship their own RED4ext plugin (e.g. Identity Character Studio) were offered as a “framework”. Confirming that with an empty target folder copied only the two DLLs into the game root, and the rest of the mod went missing. Such mods now install as normal mods. If you already confirmed it: remove the entry under “Edit Game Plugin…” (Frameworks table), delete the copied DLLs from the game root, then install the mod again.
- Clicking the “new version available” message could crash Anvil after the changelog window had been open for a few seconds.
- „Mod umbenennen“ auf einem Trenner machte daraus eine gewöhnliche Mod (die Endung fehlte). Er bleibt jetzt ein Trenner.
- Einstellungen → Style: Der gewählte Knopf (z. B. „Komfortabel“, „Violett“) schneidet seine fette Schrift nicht mehr ab.
- In der Spiel-Seitenleiste war kein Reiter ausgewählt (leere Seite statt „Daten“). Im Log hatten Symbol und Uhrzeit jedes Eintrags einen eigenen Strich.
- Beim Spielstart über Steam mit Proton-Shim stand statt des Hinweises nur ein interner Schlüssel im Fenster. Jetzt steht dort, welche Startoption in Steam einzutragen ist.
- „Gruppenfarbe ändern…“ im Kontextmenü einer Mod-Gruppe brachte Anvil zum Absturz.

### Intern
- Große Dateien (Hauptfenster, Mod-Liste, Seitenleiste, Deployer, Einstellungen u. a.) sind nach Aufgaben in kleinere Teile aufgeteilt. Für Nutzer ändert sich nichts.

## [1.9.1] — 2026-12-05

### Fixes
- **Frameworks and presets open properly again.** Clicking their bar only lifted the height limit, so the area opened but stayed empty. Now a click opens it at the last height you dragged it to (or 220 px), an open area always shows at least one row, and the mod list keeps at least 120 px.
- **The backup includes the load order again.** It saved an old file that nothing reads anymore, so the order and which mods were enabled were missing. The backup now contains the real order and the enabled mods of every profile. When restoring, mods installed later keep their place and state, deleted mods do not come back, and a broken backup changes nothing and is reported.
- **AppImage: Cyberpunk 2077 and Ghost Recon Breakpoint work again.** Two modules were missing from the AppImage (reading Cyberpunk archive contents, deploying for Ghost Recon Breakpoint).

## [1.9.0] — 2026-10-04

### Neu
- **Jedes Profil behält seine eigenen Spiel-Einstellungen** (Einstellungen → Allgemein → „Lokale INIs"). Die Option gab es schon, sie tat bisher aber nichts. Jetzt sichert Anvil beim Profilwechsel die Einstellungsdateien des Spiels im alten Profil und spielt die des neuen zurück. Ein neues Profil startet mit den aktuellen Einstellungen. Nach dem Spielende landen Änderungen sofort im Profil. Unterstützt werden Skyrim SE, Fallout 4 und Starfield (die INI-Dateien im My-Games-Ordner) sowie Baldur's Gate 3 (Grafik, Spieloptionen und Tastenbelegung — Modliste und Spielstände bleiben unberührt). Läuft das Spiel gerade, wird nichts getauscht; das holt Anvil beim nächsten Start über Anvil nach.
- **Spalten lassen sich per Klick auf den Titel sortieren.** Das ändert nur die Anzeige — Ladereihenfolge, `modlist.txt` und `plugins.txt` bleiben, wie sie sind.
- **The Blood of Dawnwalker wird unterstützt** (Steam und GOG). Das Spiel hat keine offizielle Mod-Unterstützung; Anvil verteilt die vier Mod-Arten selbst: Pak-Mods nach `~mods`, Blueprint-Mods nach `LogicMods`, UE4SS samt Lua-Mods neben die Spiel-Exe und den SML-Konsolen-Loader direkt in den Paks-Ordner. UE4SS und der Console Enabler and Mod Loader sind als Frameworks hinterlegt. Hinweis: UE4SS läuft nur mit dem für Dawnwalker vorkonfigurierten Paket und ist an den jeweiligen Spiel-Build gebunden.

### Fixes
- **„Nexus-Seite öffnen" im Download-Tab führte ins Leere**, z. B. bei Skyrim SE auf `nexusmods.com/SkyrimSE/...` statt `.../skyrimspecialedition/...`. Der Link nutzt jetzt den Nexus-Namen des Spiels, wie es die Mod-Liste schon tat.
- **Die Seitenleiste lässt sich im modernen Design wieder breiter und schmaler ziehen.**
- Downloads landeten nach einem Instanzwechsel im Ordner der vorigen Instanz.
- Beim Löschen des aktiven Profils legte der anschließende Profilwechsel dessen Ordner wieder an.

## [1.8.4] — 2026-09-12

### Fixes
- **Überschreiben sich zwei Mods bei einer Textdatei, sagt Anvil das jetzt.** Die Konfliktanzeige warf jede `.txt` weg, egal wo sie lag — auch Übersetzungen wie `Interface/Translations/MCM_en.txt`, die sehr wohl im Spiel landen. Zwei Mods mit derselben Übersetzungsdatei überschrieben sich also stillschweigend. Readmes und Änderungslisten bleiben weiterhin still.

## [1.8.3] — 2026-09-12

### Fixes
- **Eigene Programme sahen nur eine einzige Mod.** Wer BodySlide, xEdit oder ein ähnliches Werkzeug aus dem Mod-Ordner eingetragen hat, startete es dort, wo nur diese eine Mod liegt — BodySlide fand seine eigenen Slider und sonst nichts. Anvil biegt den Pfad jetzt auf das Spielverzeichnis um, wo alle Mods zusammenlaufen. Das gilt beim Eintragen wie beim Starten, also auch für Einträge, die schon länger bestehen. Ein selbst gesetzter Arbeitsordner bleibt unangetastet.
- **Die Konfliktanzeige meldete Dateien, die im Spiel nie ankommen.** Bei Mods aus einem FOMOD-Installer stand `fomod_choices.json` als Konflikt in der Liste, dazu der `fomod`-Ordner selbst, Vorschaubilder und andere Verwaltungsdateien aus dem Mod-Verzeichnis. Anvil rollt all das gar nicht erst aus — dort kann also nichts kollidieren. Konflikterkennung und Ausrollen richten sich jetzt nach denselben Regeln.
- **Lange Beschreibungen im FOMOD-Installer waren nicht zu Ende zu lesen.** Schrieb ein Installer mehrere Absätze zu einer Option, brach der Text am unteren Fensterrand ab, ohne dass man weiterblättern konnte. Die Beschreibung lässt sich jetzt rollen; bei einer anderen Option beginnt sie wieder oben.
- **Beim Packen in BA2-Archive landeten Verwaltungsdateien mit im Archiv** — `fomod_choices.json`, der `fomod`-Ordner des Installers, Vorschaubilder und Readmes. Im Spiel haben sie dort nichts zu suchen und blähten die Archive unnötig auf. Packen, Ausrollen und Konflikterkennung richten sich jetzt nach einer gemeinsamen Regel.

## [1.8.1] — 2026-08-28

### Fixes
- **Mods mit Ordnern in gemischter Schreibweise werden nur noch halb geladen — das ist behoben.** Unter Windows sind `meshes` und `Meshes` derselbe Ordner, unter Linux zwei verschiedene. Brachte eine Mod beide Schreibweisen mit oder schrieben zwei Mods denselben Ordner unterschiedlich, lagen im Spiel zwei Ordner nebeneinander und die Hälfte der Dateien blieb unsichtbar. Anvil legt sie beim Ausrollen jetzt zusammen: Es zählt, was im Spielordner bereits liegt, sonst die Schreibweise der zuerst ausgerollten Mod. Das gilt für beide Wege, Symlink wie OverlayFS, und für jedes Spiel. In den Mod-Ordnern selbst wird nichts verändert — auch bereits installierte Mods sind damit repariert, ohne sie neu installieren zu müssen.
- **Bei FOMOD-Installern entschied nicht mehr die getroffene Auswahl.** Lieferten zwei Optionen dieselbe Datei in unterschiedlicher Schreibweise, landeten beide im Mod, und welche im Spiel galt, hing vom Zufall ab. Jetzt gewinnt wieder die Option mit der höheren Priorität — also das, was im Installationsdialog ausgewählt wurde.
- Ein Mod-Archiv mit `data/` statt `Data/` landete unter `Data/data/` und war damit wirkungslos. Betraf jedes Spiel mit eigenem Datenordner, unter anderem Skyrim, Fallout 4, Starfield, STALKER 2, Witcher 3 und Stellar Blade.
- **Die Konfliktanzeige übersah Überdeckungen**, wenn zwei Mods denselben Pfad unterschiedlich schrieben — sie meldete null Konflikte, obwohl eine Datei die andere verdrängte.
- Hinweis zu den beiden Punkten oben: Bringt eine Mod eine Datei mit, die im Spielordner schon in anderer Schreibweise als **echte Datei** liegt, wird sie jetzt übersprungen und als solche gemeldet, statt still in einem zweiten Ordner zu landen. Gefunden hätte das Spiel sie dort ohnehin nicht — nach dem Update taucht sie nur zum ersten Mal in der Übersprungen-Liste auf. Ein bereits gespaltener Spielordner wird beim nächsten vollständigen Aufräumen zusammengeführt.
- **OverlayFS funktioniert jetzt auch, wenn Anvil als Flatpak läuft.** Mount, Unmount und die polkit-Einrichtung werden über `flatpak-spawn` auf dem Host ausgeführt; die eingerichtete Passwort-frei-Regel greift dort genauso.

## [1.8.0] — 2026-08-14

### Neu
- **Mods lassen sich wahlweise per OverlayFS einbinden statt per Symlink** (Einstellungen → Experte). Das Overlay wird direkt über den Spielordner gelegt: Die Moddateien bleiben komplett außerhalb, die Originaldateien werden nie angerührt, und Steam-Updates oder -Reparaturen sehen ein sauberes Spielverzeichnis, sobald das Overlay abgehängt ist. Auf Wunsch richtet Anvil einmalig eine polkit-Regel ein, danach läuft das Einhängen ohne Passwortabfrage. Voraussetzung: Spielordner auf ext4, btrfs oder xfs. Ausführlich dokumentiert im Wiki — in allen sieben Sprachen.
- **Charakter-Presets haben einen eigenen Bereich** unter der Mod-Liste, so wie die Frameworks. Bei Cyberpunk heißt er „ACU-Presets"; Spiele ohne Presets zeigen ihn gar nicht. Ob etwas ein Preset ist, entscheidet der Inhalt und nicht der Trenner: Wer neben der Preset-Datei noch ein Archiv mitbringt, greift ins Spiel ein und bleibt eine gewöhnliche Mod.

### Änderungen
- Die Plugins für **Windrose** und den Windrose-Server sind entfernt. Für das Spiel gibt es keine Mods, damit war auch nichts zu verwalten.

### Fixes
- **Beim Umsortieren per Drag & Drop rutschte alles ans Listenende, was gerade nicht angezeigt wurde** — gesperrte Frameworks und Presets. Sie standen danach unter dem letzten Trenner der Liste statt an ihrem Platz. Ausgeblendete Einträge behalten ihre Position jetzt.
- Ein neuer Trenner landete an der falschen Stelle, sobald oberhalb der Auswahl ausgeblendete Einträge lagen. Die Position wird jetzt über den Ordnernamen bestimmt statt über die Zeilennummer.
- **Mods konnten stillschweigend aus dem Spiel verschwinden.** Anvil merkt sich die Dateiliste jeder Mod, prüfte auf Änderungen aber nur den obersten Ordner. Wurde eine Datei eine Ebene tiefer umbenannt, hinzugefügt oder gelöscht, galt die Mod als unverändert — ausgerollt wurde die alte, nicht mehr vorhandene Datei. Die Mod fehlte im Spiel, im Log stand trotzdem null Fehler. Geprüft wird jetzt der ganze Ordnerbaum.
- Landet eine Mod nicht vollständig im Spiel, sagt Anvil das über die Benachrichtigungen. Der Spielstart wird dadurch nicht verhindert.
- Ein fehlender Mod-Ordner — etwa weil ein Laufwerk nicht eingehängt ist — wird gemeldet statt übersprungen.
- Eine beschädigte `.modindex.json` ließ die Konfliktanzeige abstürzen und konnte den Programmstart verhindern. Unbrauchbare Einträge werden jetzt beim Einlesen verworfen und neu eingelesen.
- **Anvil startete nicht mehr**, sobald es fremde Dateien im Spielordner fand. Eine Meldung mit unbekannter Dringlichkeitsstufe riss das Fenster mitten im Aufbau um. Betroffen war, wer Anvil bei laufendem Spiel geschlossen hat.

## [1.7.0] — 2026-08-06

### Neu
- **Stellar Blade wird unterstützt.** Das Spiel kennt vier Mod-Arten mit vier Zielen — gewöhnliche Pak-Mods, Logic-Mods, Filmsequenzen und Beschreibungen für das Custom Nanosuit System. Anvil verteilt sie jetzt einzeln statt alles in einen Ordner zu legen, wo drei der vier Arten wirkungslos bleiben.
- Blueprint-Mods sind am Dateinamen nicht zu erkennen. Anvil liest deshalb den Mount-Point aus der `.utoc`; `.pak` und `.ucas` folgen ihrem Inhaltsverzeichnis.
- UE4SS und das Custom Nanosuit System werden als Frameworks erkannt und ins Spielverzeichnis installiert.

### Änderungen
- **Mods werden erst beim Spielstart ausgerollt** und nach dem Beenden wieder entfernt. Vorher lagen sie dauerhaft im Spielverzeichnis, was Updates und Reparaturen über Steam gestört hat.
- Solange das Spiel läuft, räumt Anvil nicht mehr auf.

### Fixes
- **Downloads ohne Dateiendung** ließen sich nicht in die Mod-Liste ziehen. Nexus liefert über sein CDN Dateien aus, die nach ihrer UUID heißen; drei Stellen haben unabhängig voneinander nur die Endung geprüft und sie still verworfen. Jetzt entscheidet der Dateikopf.
- Bei denselben Dateien schlug Anvil Namen wie `c` oder `fbcf` vor, die im Install-Fenster wie ein leeres Feld aussehen. Der Name kommt jetzt aus der `.meta`.
- Frameworks, die ihre Zielstruktur selbst mitbringen, wurden unvollständig installiert — alles neben dem Zweig mit der Musterdatei fiel weg.
- `modindex` hat Mod-Ordner übersprungen, die als Verknüpfung angelegt waren.
- Meldungen zu den Proton-DLL-Overrides zeigten Platzhalter statt Werten, wodurch Schreibfehler an `user.reg` unauffindbar blieben.
- Cyberpunk: *Every Animation Redone* gilt wieder als gewöhnliche Mod.

## [1.0.8] — 2026-03-14

### Fixes
- **Multi-Mod DnD aus Download-Tab:** Beim Ziehen von mehreren Mods gleichzeitig (z.B. 5 Stück) landeten ab dem 3. Mod alle im falschen Separator. Ursache: `insert_at` verwies auf veraltete Source-Model-Zeilen. Fix: Jeder Mod wird jetzt direkt nach dem vorherigen eingefügt.
- **DnD aus Download-Tab (Single):** Mods landeten im falschen Separator, weil Direct-Install Mods den Index verschoben haben. Position wird jetzt korrekt über den Ordnernamen aufgelöst.
- **Mod-Löschung:** Gelöschte Mods wurden nicht aus der globalen modlist.txt entfernt — tote Einträge sammelten sich an. Jetzt wird der Eintrag korrekt aus `.profiles/modlist.txt` entfernt.
- **Index-Mismatch bei Context-Menu:** 15+ Funktionen (Löschen, Umbenennen, Aktivieren, Backup, Nexus, Kategorien) griffen bei DirectInstall-Mods auf den falschen Mod zu. Alle verwenden jetzt sicheren Name-Lookup statt Index-Zugriff.
- **Suche findet Mods in eingeklappten Separatoren:** Wenn ein Separator eingeklappt war, wurden seine Mods auch von der Suche ignoriert. Jetzt werden bei aktiver Suche/Filter alle Mods durchsucht — unabhängig vom Separator-Status.

## [1.0.7] — 2026-03-13

### Fixes
- **Kritisch: modlist.txt Migration verschiebt Mods bei jedem Start** — `migrate_modlist_order()` hat bei jedem Anvil-Start die Mod-Reihenfolge verschoben, wenn der Header noch v1 war aber die Daten bereits im v2-Format vorlagen. Jede Mod-Gruppe rutschte um einen Separator nach unten. Die Reordering-Logik wurde komplett entfernt — die Migration aktualisiert jetzt nur noch den Header.
- Legacy `write_modlist()` schreibt jetzt ebenfalls den v2-Header, damit keine Funktion mehr den alten v1-Header erzeugt.

## [1.0.6] — 2026-03-09

### Fixes
- Separator verschwindet bei Multi-Select DnD: Wenn mehrere Mods gleichzeitig in einen Separator gezogen wurden, verschwand der Separator. Gefixt.
- Mods verschwinden nach Neustart: Neu installierte Mods waren nach einem Neustart nicht mehr sichtbar (falsches Name-Matching). Gefixt.
- Mod-Toggle und Reorder: Checkbox-Toggle und Drag & Drop nutzen jetzt den eindeutigen Ordnernamen statt Display-Namen (verhindert Datenverlust bei doppelten Namen).

### Visuelles
- Ordner-Icon bei Separatoren in der Kategorie-Spalte entfernt
- Ja/Nein-Icons in Bestätigungsdialogen entfernt (Paper Dark & 1809 Dark Mode Theme)

### modlist.txt Format-Korrektur
- Die globale modlist.txt wurde bisher invertiert geschrieben (Separator stand nach seinen Mods statt davor). Format korrigiert und automatische Migration beim ersten Start.
- Bestehende Dateien werden gesichert (modlist.txt.bak) bevor die Migration durchgeführt wird.

## [1.0.5] — 2026-03-08

### Fixes
- Separator-Drag & Drop: Trenner lässt sich wieder per DnD verschieben ohne sich zu schließen
- Separator-Klick: Gesamte Zeile öffnet/schließt Trenner (nicht nur Dreieck)
- Mehrfachauswahl DnD: Mehrere Mods gleichzeitig per Drag & Drop verschieben
- Kontextmenü "In Trenner verschieben": Rechtsklick → ausgewählte Mods in Trenner verschieben
- Kategorie-Spalte: Kein Ordner-Icon mehr bei Trennern
- Dialoge: Keine Icons mehr in Ja/Nein/Ok Buttons

## [1.0.0] — 2026-02-xx
- Erste öffentliche Version
