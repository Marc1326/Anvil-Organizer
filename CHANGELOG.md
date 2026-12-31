# Changelog

## [Unreleased]

### Fixed
- **Switching profiles and clicking a body button is much faster** with many mods. Anvil read the info file of every mod several times for each click, so the window stood still for up to two seconds.

## [2.1.5] — 2026-12-31

A new mod window, a search that filters the lists directly, and downloads that go straight into the wardrobe in Cyberpunk.

### Added
- **The Cyberpunk phone (V's API Overlay) runs directly on Linux** on niri, without Proton. It is drawn by the graphics card and is much smoother, and Anvil no longer changes any niri settings for it. Helper programs of other mods that use the phone, such as the picture helper of OnlySins, work this way too. Anvil asks once for permission, because these programs run with your normal rights. It needs PyQt6 and LayerShellQt from your system; without them, on other desktops, or if you say no, the phone runs through Proton as before. The files of the mods are not changed.
- **Install a download straight into the wardrobe** (Cyberpunk, while the wardrobe is switched on). Right-click a download, choose “Install to wardrobe” and pick a compartment, or let Anvil choose it. Anvil only asks if it cannot tell the body or the kind of clothing.

### Changed
- **New mod window** (double-click a mod). The picture from Nexus is at the top, and the new overview shows the translation, conflicts and everything known about the mod at a glance, so the “Nexus Info” tab is gone. The tabs show how many files they hold. Conflicts are grouped by the other mod, images have a large preview, and text files in subfolders are listed too. Unsaved text is no longer lost: Anvil asks before you close the window or go to another file or mod.
- **Searching “Everywhere” filters the mod list and the wardrobe right away**, without a box over the list. A line above the list says where else there are hits, for example “Also in: another profile (2)”; a click takes you there with the search still active. The two “Wardrobe” choices filter the wardrobe in the same way.
- **The “Conflicts” tab in the side panel has more room.** Flat lines replace the big boxes, the files are grouped by the other mod, long paths are shortened in the middle, and empty lists are gone.
- **New look for the window that warns about a new mod.** Each problem has its own card, what helps stands out in color, and the window is only as tall as its content.
- **New look for the “What's new” window.** It is wide now, with the version in a banner at the top and the news in three columns, so you see everything at a glance.
- **The lock over the mod list** while a game is running no longer has a line of text below it, and its round glass has a frame in the color of the current look. A right-click still unlocks the list.

### Fixed
- **Cyberpunk phone (V's API Overlay) on Linux:** it has sound now, and it no longer freezes while something is animated on it. Glowing borders are drawn once and reused, and only the area of the open windows is redrawn. The files of the mod are still not changed.
- **The update window now always opens** when you click the update symbol of a mod. If Anvil does not know the new file, it used to open the Nexus page right away without a word. Now the window shows the versions and changes first, with the button “Open on Nexus”.
- **Changing the look is much faster.** OK in the settings no longer reloads all mods when you only changed the theme, the colors or Compact/Comfortable, and it no longer gets slower the more often you open the settings.

## [2.1.0] — 2026-12-29

Several playthroughs with their own profiles and saves, a mod list for every body in Cyberpunk, and the phone from “V's API Overlay” on Linux.

### Profiles
- **Switch profiles:** the “Profiles” header is now a drop-down button that loads another group of profiles, for example one per playthrough. Each group has its own profiles, order, body lists, wardrobe, profile mode, mod settings (overwrite), backups and saves; the mod files, downloads and frameworks are shared and exist only once. A new group starts with the current mods or empty, and with no saves or a copy of the current ones. When you switch (only with the game closed), Anvil swaps the saves, checks the copy and keeps the replaced set in `.backups`; an interrupted switch is repaired the next time Anvil loads the game. Removing a mod that another group uses asks “only here” or “everywhere”. Not available for BG3. Turn off Steam Cloud for the game when you use this.
- **Profile mode** (click the “Profiles” header → Manage groups → Change mode): Normal, Separate profiles or Several profiles in game (all games except BG3; “several in game” where the game supports it, today Cyberpunk). Changing the mode asks first and copies all profiles to `.backups` before. The unused “Local saves” switch is gone.
- **Default is a normal profile now** (modes “Normal” and “Several profiles in game”): rename it, drag it to another place or delete it. The order of the profile bar decides who wins, for Default too. Bodies always stay on top. With “Separate profiles” Default is still the collection you share from; in the Dark/Light layout it also stays fixed once there are body lists.

### Cyberpunk 2077
- **The phone from “V's API Overlay” works on Linux** (Cyberpunk). The mod brings a Windows program that does not show up over the game here. Anvil recognizes the mod, asks once, downloads what the phone needs (Python and PyQt6, checked) and from then on starts the phone with the game and closes it afterwards. F10 opens it. It runs only while the mod is enabled in the profile you play, and the files of the mod are not changed. Tested on KDE Plasma and niri; GNOME and Steam Deck are untested, Steam as a Flatpak is not supported.
- **Every body has its own mod list** (Cyberpunk, main profile). A click on a body button turns the body on and shows only its list, in the order you drag the mods; no profile is selected then. A click on a profile goes back. The mods of the body lists are no longer shown in Default. In the game, the list of the active body wins over Default. Drag mods from Default onto a body button to put them in its list, or right-click → “In body list …” (a mod can be in several lists; without any tick it is back in Default). Anvil suggests the lists once from what it already remembers per body and only sets them up after you confirm (with a backup); later: right-click a body button, also to copy the list of another body. In Dark and Light, which have no body buttons, the active list sits at the top of Default. The Crash-Helper checks the order that really goes into the game.
- **Install straight into a body list.** An archive dropped into the open list of a body (or installed from the downloads while it is open) stays in that list, at the spot where you dropped it, and the view stays open.
- **Body buttons:** long names are no longer cut off when the button is active. The right-click menu opens centered below the button and shows, with short body names, how many new mods each other body would add.
- **“In body list …” window redesigned:** short body names like on the buttons, “3 of 12” when only some of the chosen mods are in a list, buttons for all, none and only the open body, no scrolling.
- **New body “VBR”** (Vanilla Body Redux, Cyberpunk): recognized as its own body in the vanilla family, so vanilla, EVB and VTK Vanilla HD clothing fits. Renamed body mods are now also recognized by the names of their archives.
- **A window instead of the bell when a mod might cause problems** (Cyberpunk). After installing or enabling a mod, Anvil says which mod it clashes with, why, and what to do: keep one of them, move it above the other (one click), or leave it disabled. It now also covers wrong order, duplicates and bodies, and looks at everything that goes into the game, not only the open profile. “Don't warn about this again” silences it.
- **Crash-Helper: fewer false alarms.** Script mods that step aside for another mod by themselves (`@if(!ModuleExists(…))`, e.g. Chipware Expansion with Cyberware-EX) are no longer reported, and neither are two mods that set the same value to the same thing. Clothing add-ons for a body you do not use are suggested to be disabled instead of moved up.
- **New clothing is tagged “New” in WEAVE** (Equipment-EX Extension, Cyberpunk). Everything that lands in the wardrobe at install gets the tag, so WEAVE's tag filter in the game shows all new pieces at once. The tag goes away after hours of play, not days (default 5, only games started through Anvil count). The button “New in WEAVE (N)” in the wardrobe bar removes it or changes how long it stays. WEAVE reads it at game start.
- **Filter clothing by body in WEAVE** (Cyberpunk): every piece in the wardrobe gets a tag for each body it is made for (“Body EVB”, “Body VTK Vanilla HD”, “Body EBB” …). Choose it in WEAVE's tag filter in the game. Written before each game start.
- **Wardrobe: “Every body”** in the body choice switches on every body at once, for clothing without versions per body (arms, weapons, accessories). The list then shows “Every body” instead of all names; an add-on set to every body still stays where its main mod is (like shoes) and never pulls it into other bodies. Data for Appearance Menu Mod and entSpawner inside a clothing mod no longer counts as scripts, so such clothing is sorted in without asking.
- **Wardrobe bar in the button color of the theme** (teal in Cyber-Red “Red”), so the open wardrobe is no longer mistaken for the mod list of a profile. The other bars keep their look.
- **“New clothing – where to?” window is shorter:** one line on top, one short hint below. Mod names are bold in the accent color and open their Nexus page when clicked.

### Mod list
- **A new separator is always empty.** It goes in front of the next separator instead of above the selected mod, so it no longer takes in every mod below. Anvil jumps to it and selects it.
- **Moving a separator moves only that separator and its mods.** Dragged or sent to the top/bottom, it always lands between two blocks and never takes in other mods; mods without a separator stay above it. Several selected separators move together.
- **The list no longer jumps when you clear a search** after clicking a separator, or when collapsed separators hide their mods again.
- **Deleting the search letter by letter keeps your place too.** The separator or mod you searched for stays where it is, and a new search always shows the best match.
- **Clearing the search keeps your place.** The mod list stays at the mod or separator you searched for (or the row you selected) instead of jumping to the top.
- **Search** names the body instead of Default for mods that are in a body list.
- **Copy text from the mod details.** Name, version, Nexus ID and the values in the Overview tab can be selected with the mouse and copied.
- **The Requirements tab knows your frameworks.** Installed frameworks such as ArchiveXL or Cyber Engine Tweaks no longer show as missing.

### Look and settings
- **Settings window redesigned:** a list of all areas on the left, one page per area with switches and a short explanation for the settings, and a search that jumps straight to the setting. Saved settings stay as they are. Closing the window right after clicking a design no longer switches the design anyway.
- **New “Cyberpunk” area in the settings** (only for Cyberpunk instances) with the switches “Wardrobe” and “Body management” (choose body, body buttons, one body at a time, clothing follows the body).
- **Update window redesigned, now for mods too:** installed version, new version and your game version on cards and the changes from Nexus as a list. It opens before a single mod or framework is updated; “Get all updates” does not ask for every mod.
- **Top bar with icons** (Cyberpunk and Cyber-Red): every button has a small icon in front of its name. In Cyber-Red the buttons of the top bar no longer have a border, the text keeps the button color. ☰ → View still offers icons only or text only.
- **The “Refresh” button is gone from the top bar.** Reload the mod list with F5 or from the menu.
- **Menus:** no more line under every entry, one stronger line between groups.

## [2.0.5] — 2026-12-21

- **Cyberpunk with separate profiles: new “Main profile”.** It is the list that goes into the game. Every profile has an “In game” switch, several can be on at once. Default always wins, then the switched-on profiles in the order of the profile bar. The main profile card at the top is view-only and can be hidden with ▾ next to PROFILES. In the Dark/Light layout: right-click a profile tab → “In game” or “View main profile”; a dot ● marks the profiles that go into the game. Coupling, “Enable in profiles” and “Also in profile” are gone in this mode: every mod belongs to exactly one profile. Other games are not affected.
- **Bodies live in Default, only the active one is shown.** The other bodies show up greyed out with “Show all”. Anvil remembers per body which Default mods were on and brings that back when you switch.
- **Wardrobe is a fixed profile at the bottom** that owns all clothing. It opens as a panel under the mod list (click its bar) and reaches up to the search field. Compartments are separators. Every body has its own set of clothing and its own on/off state; clothing of other bodies is hidden. Right-click → Wardrobe → “Belongs to body”.
- **ACU presets:** no separate bar in the main profile mode. Anvil only asks “Install as ACU preset?” when a package has presets and other files; the downloads right-click menu has “Install as ACU preset”.
- **Clothing sorts itself (Cyberpunk, separate profiles).** Clothing goes into fixed compartments by type (tops, pants & skirts, shoes, headwear, jewelry …) and is matched to the body by its files (WolvenKit) or its name. New clothing lands in the wardrobe right when you install it; when Anvil is not sure, it asks, and you can pick several bodies. Add-ons (colors, parts, body versions) belong to their main mod and go on, off and along with it. Shoes fit every body. Filters for compartment, core mods, body and modder; a button shows clothing that does not fit the body.
- **Choose body:** several bodies of one family per profile, with a lock against bodies of other families. Skin and tattoos are left alone.
- **Cyberpunk Crash-Helper (new).** Reads crash reports and logs, keeps one session per game start, finds the culprit by halving the mod list, checks whether your mods really arrive in the game and warns early about cracks in the logs, with suggestions. It turns red when redscript fails and no mod script runs, and names the culprit and the missing mod. The page “Mods that get in each other's way” shows mods that change the same places, were replaced on Nexus or don't work together, and lets you test them separately.
- **Translations follow their main mod.** Translation mods are linked to their mod by themselves (unsure links get a ⚠). They stay above the original in every profile, move with it into other separators and profiles and go on and off with it.
- **Cyberpunk game patches:** Anvil notices a new game patch, marks mods that might not be ready for it with an hourglass and asks before an update that does not fit your game version.
- **Search:** pick where to search (everywhere, mod list, wardrobe …), results show in a box under the field, Enter jumps to the profile and selects the mod (Ctrl+K). Exact matches come first, `-word` excludes, “Show in mod list” finds the mod in the list. “With update” shows every mod with an update from all profiles. Empty separators are hidden while a filter is on.
- **Mod list:** dragging works while filtering (hidden mods keep their place), the separator the mods will land in lights up, and several mods can be dropped onto selected rows. Jump to top/bottom, faster scrolling while dragging, new mods at the top. Separators may have the same name.
- **Right-click a separator → turn all its mods on or off.** “Enable all” asks first.
- **Frameworks:** daily update check with a column, the bell and an update window; “Install framework…” in the right-click menu; RedFunctions and Redscript Config Framework count as frameworks.
- **A mod is already in another profile:** a window with profile switches instead of silently doing nothing. Installing a mod that already exists in Default releases it for that profile instead of replacing it invisibly.
- **Shared mods and separators can be taken out of single profiles.**
- **Missing folder:** a window instead of an empty mod list. If only the download folder is missing, the game loads normally and you can create the folder again or pick another one.
- **Cyber-Red:** the top toolbar uses the theme's button color (teal in “Red”).
- **Game start with REDmod failed** when the overlay was not mounted, because pkexec refused the user's shell. Fixed.
- **Profiles:** clicking into the name field no longer closes it, Escape cancels.
- **Cyberpunk Crash-Helper: new “Load order” page.** It looks inside the archives of the enabled mods and finds what gets in the way in game: a patch or replacer below its original, a face mod beating Unique Eyes, body mesh and shape from two different mods, and too many mods for the same thing (the same mod twice, several variants of one mod, two body mods, a feet mod next to a body that already switches feet, mods that are completely covered by another one). Each finding says what you see, why and how it should be; “Fix order” moves the mod right above the one it has to beat (backup first, only while the game is closed), “Turn off” buttons are there for the too-many cases. Hints for clothes made for a different body. New findings show up in Health and once in the bell.
- **Frameworks have their own storage and list.** CET, RED4ext, ArchiveXL & co. now live in `.frameworks/` next to your mods, with one list for all profiles (`frameworks.txt`). They never show up in the mod list again. They go into the game when you start it and come out again afterwards, like mods (unless “keep mods deployed” is on). Turning one off in the framework area turns it off in every profile. On the first start Anvil moves existing frameworks from the mod folder and the game folder into the new storage and makes a backup first (`.backups/frameworks-umzug-…`). Frameworks in the game folder that Anvil did not install stay where they are. Baldur's Gate 3 and Ghost Recon Breakpoint are not affected.
  - **Heads-up for Steam launch options:** if Steam starts a script extender loader directly (for example `sfse_loader.exe %command%`), that loader is now only in the game folder while Anvil runs the game. Start the game from Anvil instead.
- **Frameworks are only locked while the game runs**, like the mod list. The always-on framework glass with its 5-minute unlock is gone. Right-click the free space next to the frameworks to check for updates.
- **“Open on Nexus”** in the framework right-click menu.
- **Anvil thought the game was still running** whenever another program only mentioned the game's file name in its command line (a terminal search, a script). Only the game process itself counts now, so Anvil cleans up after the game again.
- **“Query Nexus info” for frameworks crashed** (`_batch_query_active`). Fixed.
- Cyberpunk: “JB - TPP MOD WIP third person” is no longer listed as a framework; it is a normal mod. If you installed it “as framework” into the game folder before, delete `bin/x64/plugins/cyber_engine_tweaks/mods/jb_third_person_mod/` there or install it again as a normal mod.
- **“What's new” window is easier to read:** larger text, features grouped under headings with the name in bold and a short description below.
- **Translations:** the storage assistant and base directory dialogs are now translated in all languages; Russian texts that were written in Latin letters are now in Cyrillic; missing accents and umlauts fixed in Spanish, French, Italian, Portuguese and German.
- **Standard buttons (OK, Cancel, Yes, No …) no longer show system icons**, which didn't match the theme colors.
- **Larger text in all dialogs and menus** (14 px instead of 12 px, right-click menus too), the main window stays compact. Several cramped dialogs are wider now (backup, share with profiles, collection import, framework detection, ReShade, Proton tools, game plugin creator …).
- **Links are shown in the accent color** instead of dark blue, which was hard to read on dark backgrounds.
- **Tools → Executables (Ctrl+E) opens the real editor** for your own programs. Before, it showed an old placeholder with a fixed example list.
- **Profiles (Dark/Light layout): clicking a renamed tab still used its old name**, so Anvil could switch to an empty profile with that name. Fixed.
- **“&” in names is shown again** instead of an underscore: ReShade tab “Status & Installation”, names like “Armor & Clothing” in the filter bar, the right-click menu, the mod details, profile tabs, the program menu and FOMOD installers.
- Cyberpunk: the small headings in the style settings use the main color like the other headings.
- **Archives that only contain a `scripts`, `tweaks`, `input` or `config` folder are installed correctly.** Before, Anvil removed that folder like a wrapper, so the files ended up in the wrong place and the mod did nothing (Cyberpunk redscript/TweakXL packages, Papyrus script packages). Already installed mods of that kind need to be reinstalled.
- **Separate profiles: pick a separator when moving mods to another profile.** Right-click → Move to profile: clicking a profile moves the mods like before, hovering it shows its separators on the right; picking one puts the mods at the end of that group. When a separator is part of the selection it keeps its place, so there is no separator list.
- **Your own markers:** right-click one or more mods → Marker to show a symbol (translation, flag, star, attention) in the Markers column. The column can be sorted by it, and the marker is saved in the mod's meta.ini, so it applies in every profile.
- **The catch-all separator is always called “Unsorted”.** If you rename it, it becomes a normal separator and the next new mod gets a fresh “Unsorted” separator again.
- **Subseparators:** one more level inside a separator, like a subfolder (“Clothing” → “Shoes”, “Pants”). Right-click → All mods → Create subseparator (above the selected mod, at the end of a selected separator's block, or at the end of the list). Subseparators are drawn indented and in italics, their mods a bit further in. They can be collapsed, dragged (their mods come along), renamed, colored and picked in “Move to separator”. Everything a separator does still applies to the whole block, including the mods in its subseparators (sharing from Default, target folder, profile owner). Not available for Baldur's Gate 3.
- **Default for a new profile:** the first time a newly created profile is linked to Default, a window asks which Default mods it should get. You can copy the choice from another profile, start empty or pick mods one by one. Cancel keeps everything as it is. A backup of the profile lists is made first.
- **Menus are easier to read:** a thin line under every entry and a stronger line between groups.
- **New design “Cyber-Red”:** warm black and red with red, teal, yellow and white, in the panel layout of Cyberpunk. Five variants decide which part gets which color (Classic, Red, Teal, Calm, Yellow), each bright or matte; in bright “Red” thin yellow lines separate the panels (matte “Red” has no yellow at all). In Classic, Red and Yellow the profile names are light red, the active profile is teal in every variant. Settings → Style.
- **Cyberpunk: every color pair is now available bright and matte.** The settings show a “Bright” and a “Matte” row, each matte pair right under its bright sister (Night is the matte Neon).

## [2.0.1] — 2026-12-08

Flatpak update, nothing changes in the other packages.

- **Flatpak now runs on KDE 6.11.** KDE 6.7 is end-of-life and gets no more security updates. Flatpak downloads the new KDE runtime once (about 400 MB) if you don't have it yet. Your settings and mods stay where they are.
- **Flatpak: the Nexus API key is now stored in the system keyring.** A missing Python module made the keyring unusable, so Anvil quietly used its encrypted file instead. An existing key keeps working.

## [2.0.0] — 2026-12-07

A big one: new look, profiles that really stand on their own, mod updates and Nexus collections in a few clicks, and OverlayFS out of the experimental corner. On the first start Anvil makes a backup before it converts anything.

### New look
- **New design “Anvil Cyberpunk”** (Settings → Style): sharp corners, glowing frames, a typewriter font for numbers and eight color pairs – five bright ones (Neon, Classic, Matrix, Blood red, Violet) and three muted ones (Night, Ember, Deep Sea).
- Cyberpunk has its **own layout with panels**: downloads/saves/data/plugins top left, frameworks top right, profiles as cards on the left with the big **Check in** button, the mod list in the middle and the mod details on the right. The menu bar moves into **☰** (top left) and **?** (top right); all keyboard shortcuts stay. Panel sizes are saved separately from the classic layout.
- **Anvil Dunkel (dark) and Anvil Hell (light) keep the familiar layout.** Switching between them and Cyberpunk asks for a restart (“Restart now” cleans up and starts Anvil again).
- The nine old themes (Dracula, Nord, Paper Dark …), custom `.qss` files and their color editor are gone. If you used one, Anvil starts with Anvil Dunkel. Accent color (now also Magenta) and row height can still be changed.
- New app logo.
- Short notifications use the colors of the current design.

### Profiles
- **Every profile has its own load order** with its own separators (`.profiles/<profile>/modlist.txt`). Reordering only changes the current profile. On the first start every profile gets a copy of the previous shared order, so nothing changes in the game. `.profiles/modlist.txt` is still written (as the order of Default) for older Anvil versions. Deploying (symlink, overlay, GRB) uses the order of the profile you start.
- **Separate profiles** (Settings → General, off by default): every profile shows only its own mods. Shared mods live in **Default** and are shared from there. When you turn it on, Anvil sorts every mod into the profile where it is enabled; mods enabled in several profiles go to Default and are shared.
- **Share mods from Default:** in Default, right-click → **“Enable in profiles …”** – one switch per profile, for a mod or a whole separator (also for mods added below it later). Shared mods have a tinted background in the other profiles and only load while they are enabled in Default.
- **Move mods between profiles** (with *Separate profiles*): right-click → “Move to Default” or “Move to profile ▸”; the on/off state moves along.
- **Couple Default with a profile** (with *Separate profiles*): right-click on Default → **“Couple with …”**. A click on **Check in** in Default then starts the coupled profile with its mods and game settings. Shared mods keep the same order in Default and the coupled profile, and moving them in Default moves them there too. Starting from Default without a coupling first asks which profile to couple.
- **Cyberpunk 2077: one mod in several profiles, each with its own priority** (with *Separate profiles*, not in Default). Right-click → “Also use in profile …”. The mod is a normal mod in each of those profiles (own place, own switch), and the new column **“Also in”** shows where else it is used. Deleting it in one profile only removes it there.
- **Game lock as glass:** while the game is running, a glass layer covers the mod list (right-click unlocks, right-click in the list locks again). Frameworks are always under glass; right-click unlocks them for 5 minutes.
- New profiles start empty.

### Mod updates and Nexus
- **Find and install mod updates:** the Version column shows when Nexus has a newer version. Click the update symbol to get it – Anvil downloads the new file and replaces the mod in place (old version goes to `.backups/Mod-Updates`).
- **Get all updates …** (File menu – ☰ in the Cyberpunk layout – or right-click): a window lists every mod with an update, grouped by separator, each with a switch. Anvil then downloads and replaces them one after another with a progress window and a **Stop** button. FOMOD mods show their installer pre-filled with your previous choices. Mods Anvil can't fetch itself end up in a list with an **On Nexus** button and **Try again**; the notification bell opens that list again later. Direct downloads need Nexus Premium.
- **Install Nexus collections:** “Download with Mod Manager” on a collection page (or File menu – ☰ in the Cyberpunk layout – → *Install collection from Nexus …*) opens a window with all mods of the collection – required ones on, optional ones off, mods you already have (same Nexus file) are reused. It checks disk space and installs everything into a **new profile** named after the collection (or the current one), under its own separator and sorted by the author's rules. FOMOD installers get the author's choices automatically; installers with a script and the plugin load order are not supported. **Newly downloaded mods and presets stay disabled** – you decide what to turn on; reused mods and frameworks are on right away. The version shown is the one from the collection. Supported for Cyberpunk 2077 and other games without a plugin load order; Skyrim, Fallout, Starfield and Baldur's Gate 3 collections are not supported yet.
- **Install several archives at once** with a **“Replace all”** button when mods already exist (category, notes and color are kept).
- Newer Nexus file names (`Name 1234 1.2.3 2026-11-15T18-43Z ….zip`) are recognized, so an update replaces the old mod instead of creating a second one. New mods are placed at the selected spot (separator or below the selected mod).
- Framework versions are read from the Nexus file name when an archive has no `.meta` file.

### Mod details
New panel on the right in the Cyberpunk layout:
- Four tabs: **Overview, Files, Requirements, Conflicts** (the full detail dialog is still a double-click away).
- The overview shows the **Nexus preview image** (click opens the Nexus page) and, for Cyberpunk 2077, the **CET codes** found in the mod's text files with a copy button.
- **Requirements** lists what the author names on Nexus, marked as installed or missing.

### OverlayFS
- **OverlayFS is no longer experimental.**
- **Security update for the overlay helper – please set it up again** (Settings → Expert). The old helper ran with full root rights; the new one drops them right away, builds the overlay in a user namespace and only touches folders that belong to you. Needs **Linux 5.11 or newer** and **python3**.
- Many more checks before mounting and unmounting: programs still running in the game folder, FUSE drives without `allow_other`, write-protected folders, nested target folders. Cancelling the password prompt is reported instead of failing silently. Without active mods the game starts without mounting anything.
- Cyberpunk 2077: REDmod scripts are kept out of the overlay layer (redMod built a broken `final.redscripts` from them).
- Cyberpunk 2077: “Keep file names” now also works with the overlay. Mods that look for their own archive name (e.g. CET NPC Body Tweaks) load again.
- Overlay markers are stored as `user.overlay.*`; old `trusted.overlay.opaque` markers from 1.9.x no longer apply.

### ReShade
- The ReShade assistant takes the **setup file from reshade.me** (only unpacked, never run).
- New **Shaders** tab: the same 46 shader packages as the official installer, downloaded straight from GitHub, with version check and updates (also once a day on start). The status page shows the Steam launch option with a copy button.

### Other changes
- **Backups contain more:** load order and enabled mods of every profile, plugin lists, groups, game settings, framework states, custom properties and the FOMOD choices of every mod.
- After an update Anvil shows a **“New in Anvil”** window once.
- Cyberpunk 2077: **AudioXL** and **REDGraph** are recognized as frameworks. Mods whose name merely starts with a framework name are no longer treated as one.
- Cyberpunk mods that ship their own RED4ext plugin (e.g. Identity Character Studio) are no longer offered as a framework – confirming that copied only the DLLs into the game root and the rest of the mod went missing. If this happened to you: remove the entry under “Edit Game Plugin…” (Frameworks table), delete the copied DLLs from the game root and install the mod again.
- Updating a framework now also updates its copy in the mod folder, so the game really loads the new version.
- Large mods are unpacked on disk (`<Anvil folder>/cache/entpacken`) instead of the RAM-based temp folder; leftovers are cleaned up after a failed install.
- “Check for Updates” moved to the Help menu (Git installations only). Grayed-out placeholders that never worked, the donate button and the “automatic archive invalidation” checkbox (it did nothing) are gone.

### Fixes
- Anvil could crash when the search box was cleared while a mod was selected, when using “Change Group Color...”, and when clicking the notification about a new Anvil version after the changelog window had been open.
- Changing the language restarts Anvil cleanly (before, the new process sometimes bounced off and Anvil was just closed).
- Archives with Windows paths (e.g. REDGraph) now unpack into real folders.
- FOMOD: options from steps hidden by a later choice are no longer installed.
- A mod name with “%” no longer causes an error after installing.
- Downloads over 2 GB no longer flood the log; clicking “Mod Manager Download” twice no longer starts a second download into the same file.
- “Keep mods in the game directory permanently” was switched off again every time the settings were saved.
- Renaming a separator no longer turns it into a normal mod.
- The game sidebar opens with a tab selected; the Proton shim hint shows the launch option instead of an internal key.

### Internal
- Large files (main window, mod list, sidebar, deployer, settings and more) are split into smaller parts. Nothing changes for users.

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
