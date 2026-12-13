# PLAN: Kleiderschrank – Oberteile nach Brust, Unpassendes ausschalten

GO von Marc: 13.12.2026 („ja“), dann „mach die Arbeit fertig!“

## Anlass
Profil `ebb` hat den Körper EBB RB (Hyst BigBreastsBody … BIG BOOTY). 43 Kleidungs-Mods
sind dort an, die laut Anvil „nicht passen“, u. a. LaraCroftUnified - EBB (Outfit mit Hose).
Anvil schaltet Unpassendes nur bei einem Körperwechsel aus – im Profil gab es nie einen.

## Entscheidungen
1. Oberteile: nur die Brust zählt. EBB ↔ EBB RB, EBBP ↔ EBBP RB, EBBN ↔ EBBN RB.
   - Kleider (dress, gown, kleid im Namen; nicht „Kleidung“) bleiben streng: sie reichen über den Po.
   - Vanilla ↔ RB NICHT (unklar, ob RB die Vanilla-Brust hat).
   - Grenze: Ein Kleid, das nur über die .yaml/Meshes als Oberteil erkannt wird, gilt als Oberteil.
   - Folge im Abgleich: EBB-RB-Oberteile wandern auch in EBB-Profile (und umgekehrt) und gehen dort an.
2. Knopf „Unpassende aus (N)“ in der Kleiderschrank-Leiste – nur im Profil und nur wenn N > 0.
   Klick → Liste mit Haken (alle an), „Ausschalten“ schaltet die angehakten aus.
   Ausgenommen: von Hand „trotzdem in diesem Profil“ (pin = true). Spiel läuft → nichts.
   Vorher Sicherung (wie Abgleich).

## Schritte
- [x] Ursache gefunden
- [x] Test (Oberteil-Regel, Auswahl der Unpassenden, Fenster, Knopf)
- [x] core/wardrobe.py: for_kind + unfitting(); wardrobe_kind.is_dress()
- [x] Leiste + Dialog + Ausschalten
- [x] Texte in 7 Sprachen
- [x] Prüfer Runde 1 (Code: 2 Befunde, Architektur: 6) – alle nachgebessert
- [x] Wiki ARCHITEKTUR.md
- [ ] Prüfer Runde 2, Commit

## Stand Profil ebb (gerechnet, nichts geschaltet)
Mit der neuen Regel bleiben 25 von 43 unpassend. Darunter einige, die eher Körper-/Mesh-Mods als
Kleidung sind („EBB“, „Hyst EBB“, „Hyst EBB Mesh Replacer“, „MESH - EBBN (CIS) (F) (GS)“, „MESH - EBBPN“)
→ Marc prüft, ob die aus dem Kleiderschrank heraus sollen, bevor er „Unpassende aus“ drückt.
