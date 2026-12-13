# Plan: Kleiderschrank – Körper aus der Mod, nicht aus Marcs Namen (13.12.)

## Marcs Wunsch
Marc hat in ebb viele Mods umbenannt und „EBB“ angehängt. Anvil soll den Körper aus der **Mod selbst**
prüfen. Marcs Name kann falsch sein, weil er eine Mod auch mal falsch abgelegt haben kann.

## Gemessen (nur gelesen, Profil ebb)
- Bisher ist bei Marc noch keine Kleidung geprüft (keine `wardrobeBodies`).
- Anvil liest heute in dieser Reihenfolge:
  1. Meshes im Archiv (WolvenKit) und die .xl
  2. **Ordnername der Mod (= Marcs Name)** zusammen mit den Archiv-Dateinamen
  3. Trenner- oder Fachname

  Marcs Name zählt also schon in Stufe 2 gleich viel wie die Archiv-Dateinamen.
- Für fast jede Mod gibt es Angaben, die Marc nicht ändert:
  - Archiv-Dateinamen, z. B. `_Vesna_..._Hyst_EBB.archive`
  - Name der heruntergeladenen Datei in der meta.ini, z. B. `Backless Gown EBB-14624-…`
  - Nexus-Name, enthält meist keinen Körper
- Bei einigen gibt es **nur** Marcs Namen und keine Datei-Angabe, z. B. „EBB“, „EBB Dress“,
  „EBB Dress_EBB“, „Mesh Replacer - EBBN“. Dort hilft nur der Blick ins Archiv (WolvenKit).

## So soll es werden
1. **Reihenfolge neu:**
   1. Archiv-Inhalt (WolvenKit) und .xl
   2. Archiv-Dateinamen und Name der Download-Datei
   3. erst dann Marcs Name
   4. dann nur ein Spiel-Mesh → Vanilla (pwa)
   5. dann Trenner oder Fach
2. **Warnung bei Widerspruch:** Sagt Marcs Name einen anderen Körper als die Mod selbst, steht in der
   Spalte „Markierungen“ ein ⚠ mit Tooltip, z. B. „Der Mod-Name in Anvil sagt EBB, die Mod selbst ist für Vanilla – falsch abgelegt?“. So findet Marc
   falsch abgelegte Mods. Anvil nimmt dann den Körper aus der Mod.
3. Die Quelle „aus deinem Namen“ zeigt Anvil als eigenen Hinweis an. Dann sieht Marc, wo nur sein Name
   entscheidet.
4. „Neu prüfen“ liest alles neu (wie heute).

## Warnungen
- Ohne WolvenKit bleiben Mods ohne Archiv- und Dateinamen-Angabe auf Marcs Namen angewiesen.
- Keine Datenänderung an Marcs Mods: Anvil liest nur, Ordnernamen bleiben.

## Schritte
1. Erkennung umbauen (`wardrobe_scan`, `wardrobe.bodies_from_name`), Quelle „Name“ trennen.
2. Warnung in der Spalte „Markierungen“ und im Tooltip, in 7 Sprachen.
3. Tests, Prüfer, ganze Testsammlung, Commit, Flatpak.

## Stand
- [x] GO von Marc (13.12.)
- [x] Gebaut: Quellen `own`/`own_only`, `download_name`, `name_conflict` (mit Hosen-Regel), `SCAN_VERSION` = alte Einträge werden einmal neu geprüft
- [x] Tests, Prüfer, Wiki
