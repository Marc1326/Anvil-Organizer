"""Suche verfeinern: genauer Treffer vorn, „-wort“ schließt aus, Treffer in die Mod-Liste."""

from __future__ import annotations

from types import SimpleNamespace

from anvil.core import mod_search as ms
from tests.test_suche_auswahl import _BOX

_RB = "Hyst BigBreasts PUSH UP RB"
_OHNE = "Hyst BigBreasts PUSH UP"


def _quelle(mit_ohne: bool = False) -> ms.Source:
    orders = {
        "Default": ["Optik_separator", "Mod A"],
        "ebbp": ["ebbp_separator", "Push Up Rb", "Hyst Rock"],
    }
    labels = {"Mod A": "Schöne Augen", "Push Up Rb": _RB, "Hyst Rock": "Hyst Rock"}
    owners = {"ebbp_separator": "ebbp", "Push Up Rb": "ebbp", "Hyst Rock": "ebbp"}
    if mit_ohne:
        orders["ebbp"].append("Push Up")
        labels["Push Up"] = _OHNE
        owners["Push Up"] = "ebbp"
    return ms.Source(profiles=["Default", "ebbp"], orders=orders,
                     active={"Default": set(), "ebbp": set()}, labels=labels, owners=owners)


def _namen(treffer):
    return [(t.label, t.exact) for t in treffer]


# ── Rechnen ─────────────────────────────────────────────────────────

def test_marcs_fall_nur_die_rb_fassung_ist_da():
    treffer = ms.search(_quelle(), _OHNE, ms.SCOPE_ALL)
    assert _namen(treffer) == [(_RB, False)]
    assert ms.has_exact(treffer) is False


def test_genauer_treffer_steht_vorn_und_ist_markiert():
    treffer = ms.search(_quelle(mit_ohne=True), _OHNE.lower(), ms.SCOPE_ALL)
    assert _namen(treffer) == [(_OHNE, True), (_RB, False)]
    assert ms.has_exact(treffer) is True
    # Groß/klein und doppelte Leerzeichen sind egal
    assert ms.search(_quelle(), "hyst  bigbreasts push up RB", ms.SCOPE_ALL)[0].exact is True


def test_minus_schliesst_aus():
    treffer = ms.search(_quelle(mit_ohne=True), "hyst push up -rb", ms.SCOPE_ALL)
    assert _namen(treffer) == [(_OHNE, False)]
    assert [t.label for t in ms.search(_quelle(), "hyst -rb", ms.SCOPE_ALL)] == ["Hyst Rock"]
    # Nur Minus: nichts suchen (sonst käme alles)
    assert ms.search(_quelle(), "-rb", ms.SCOPE_ALL) == []
    # Ein einzelnes „-“ ist ein normales Zeichen
    assert ms.parse_query("a - b").without == ()


def test_name_mit_minus_vorn_wird_genau_gefunden():
    src = _quelle()
    src.orders["Default"].append("Poster")
    src.labels["Poster"] = "-4x- NSFW Posters"
    treffer = ms.search(src, "-4x- nsfw posters", ms.SCOPE_ALL)
    assert _namen(treffer) == [("-4x- NSFW Posters", True)]


def test_genaue_mod_im_trenner_zieht_den_trenner_nach_vorn():
    src = _quelle()
    src.orders["Default"] = ["Optik_separator", "Mod A", "Hyst Körper_separator", "Hyst"]
    src.labels.update({"Mod A": "Hyst Augen", "Hyst": "Hyst"})
    treffer = ms.search(src, "hyst", ms.SCOPE_ALL)
    assert treffer[0].label == "Hyst Körper" and treffer[0].exact is False
    assert [(k.label, k.exact) for k in treffer[0].children] == [("Hyst", True)]
    assert treffer[1].label == "Hyst Augen"


def _proxy(text, *namen):
    from anvil.widgets._mod_list.proxy import ModListProxyModel
    proxy = ModListProxyModel()
    proxy._mod_entries = [SimpleNamespace(name=n, display_name=n, author="", primary_category=0)
                          for n in namen]
    proxy._filter_text = text.lower()
    proxy._filter_prop_ids = proxy._filter_cat_ids = proxy._filter_nexus_cat_ids = set()
    return proxy


def test_liste_minus_und_genau():
    proxy = _proxy("hyst push up -rb", _RB, _OHNE)
    assert [proxy._entry_matches_filter(i) for i in range(2)] == [False, True]
    assert _proxy(_OHNE, _RB).exact_names() == []
    assert _proxy(_OHNE, _RB, _OHNE).exact_names() == [_OHNE]
    assert _proxy(_OHNE, _RB).has_text_filter() is True
    assert _proxy("  ", _RB).has_text_filter() is False


def test_box_zeigt_hinweis_marke_und_knopf():
    from PySide6.QtWidgets import QApplication, QWidget
    QApplication.instance() or QApplication([])
    from anvil.widgets.search_popup import SearchPopup
    eltern = QWidget()
    eltern.resize(800, 600)
    box = SearchPopup(eltern)
    box.show_rows([("A", "x", False, True), ("Rock", "Schrank", False), ("B", "y", False)], eltern,
                  note_text="Keine Mod heißt genau so",
                  list_texts=["Liste: Default", "", "Liste: eve"], exact_text="✓ genau")
    assert box.note_text() == "Keine Mod heißt genau so"
    assert [box.row_exact(i) for i in range(3)] == [True, False, False]
    assert box.list_btn.isVisibleTo(box) and box.list_btn.text() == "Liste: Default"
    # Tastatur wählt die Zeile für den Knopf ...
    box.move_current(2)
    assert box.list_row() == 2 and box.list_btn.text() == "Liste: eve"
    # ... Überfahren mit der Maus auf dem Weg zum Knopf nicht
    box.set_current(0, scroll=False)
    assert box.list_row() == 2 and box.list_btn.text() == "Liste: eve"
    # Kleidung (kein Profil): kein Knopf
    box.set_current(1)
    assert box.list_row() == -1 and not box.list_btn.isVisibleTo(box)
    # Eingerückte Mod ohne Knopf: ihr Trenner darüber (selbes Profil)
    box.show_rows([("Body Tweaks", "eve", False), ("Body", "ebbp", False), ("Mod", "", True)],
                  eltern, list_texts=["Liste: eve", "Liste: ebbp", ""])
    box.move_current(2)
    assert box.list_row() == 1 and box.list_btn.text() == "Liste: ebbp"
    # Geschwister-Mod mit Knopf zählt nicht -- es gilt der Trenner
    box.show_rows([("EBB", "ebbp", False), ("EBB Body", "ebbp", True), ("Shoes", "", True)],
                  eltern, list_texts=["Liste: ebbp", "Liste: ebbp", ""])
    box.move_current(2)
    assert box.list_row() == 0
    box.show_rows([("Rock", "", False), ("Mod", "eve", False)], eltern, list_texts=["", "Liste: eve"])
    assert box.list_row() == -1 and not box.list_btn.isVisibleTo(box)
    box.move_current(1)
    assert box.list_row() == 1 and box.list_btn.isVisibleTo(box)
    box.show_rows([("Rock", "Schrank", False)], eltern, list_texts=[""])
    assert not box.list_btn.isVisibleTo(box)
    box.show_rows([], eltern, "Nichts", list_texts=["x"])
    assert not box.list_btn.isVisibleTo(box) and box.note_text() == ""


# ── Mit echtem Hauptfenster ──────────────────────────────────────────

_TEST = _BOX + """
liste_vorher = {p: (ordner / ".profiles" / p / "modlist.txt").read_bytes()
                for p in ("Default", "eve")}
# Beim Profilwechsel schreibt Anvil active_mods.json neu (nur Einrückung) -- Inhalt zählt
aktiv_vorher = {p: json.loads((ordner / ".profiles" / p / "active_mods.json").read_text())
                for p in ("Default", "eve")}
view = fenster._mod_list_view
hint = view.filter_hint
proxy = view._proxy_model
box = fenster._search_popup
"""


def test_in_mod_liste_zeigen(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_TEST + """
# Einmal hin und zurück: dabei kommt das Weitergeleitete in eve an -- erst danach vergleichen
for profil in ("eve", "Default", "eve"):
    nach(profil)
aktiv_vorher = {p: json.loads((ordner / ".profiles" / p / "active_mods.json").read_text())
                for p in ("Default", "eve")}
fenster._search_set_scope("shared")
suchen("od a")
ergebnis["hinweis"] = box.note_text()
ergebnis["knopf"] = box.list_btn.isVisibleTo(box)
ergebnis["knopf_text"] = box.list_btn.text()
box.set_current(0, scroll=False)     # Maus fährt über die Zeile darüber
box.list_btn.click()
QApplication.processEvents()
ergebnis["profil"] = fenster._current_profile_path.name
ergebnis["box_zu"] = box.isHidden()
ergebnis["liste"] = proxy._filter_text
from anvil.models.mod_list_model import ROLE_FOLDER_NAME
ergebnis["sichtbar"] = [proxy.index(r, 0).data(ROLE_FOLDER_NAME) for r in range(proxy.rowCount())]
ergebnis["leiste"] = hint.text.text() if hint.isVisibleTo(view) else ""
ergebnis["gewaehlt"] = view.get_current_folder_name()
# Weitertippen: Liste folgt, die Box bleibt zu
fenster._mod_search.setText("mod a")
QTest.qWait(250)
ergebnis["genau"] = hint.text.text()
ergebnis["box_bleibt_zu"] = box.isHidden()
# Ziehen geht auch gefiltert (das eigentliche Ziehen von Qt abgeklemmt)
from PySide6.QtWidgets import QTreeView
gezogen = []
QTreeView.startDrag = lambda self, aktionen: gezogen.append(1)
view._tree.startDrag(Qt.DropAction.MoveAction)
ergebnis["zieh_frei"] = gezogen == [1]
# ✕: Liste wieder ganz, Text bleibt für die Box
hint.close_btn.click()
QApplication.processEvents()
ergebnis["nach_x"] = (proxy._filter_text, hint.isVisibleTo(view), fenster._mod_search.text())
ergebnis["unveraendert"] = all(
    (ordner / ".profiles" / p / "modlist.txt").read_bytes() == liste_vorher[p]
    and json.loads((ordner / ".profiles" / p / "active_mods.json").read_text()) == aktiv_vorher[p]
    for p in ("Default", "eve"))
""")
    assert ergebnis["hinweis"].startswith("Keine Mod heißt genau so")
    assert ergebnis["knopf"] is True
    assert ergebnis["knopf_text"] == "In Mod-Liste zeigen: Default"
    assert ergebnis["profil"] == "Default"
    assert ergebnis["box_zu"] is True
    assert ergebnis["liste"] == "od a"
    assert "Mod A" in ergebnis["sichtbar"] and "Haare" not in ergebnis["sichtbar"]
    assert ergebnis["gewaehlt"] == "Mod A"
    assert ergebnis["leiste"] == "Liste gefiltert: „od a“ · Keine Mod heißt genau so"
    assert ergebnis["genau"] == "Liste gefiltert: „mod a“ · Genau so heißt: Mod A"
    assert ergebnis["box_bleibt_zu"] is True
    assert ergebnis["zieh_frei"] is True
    assert ergebnis["nach_x"] == ["", False, "mod a"]
    assert ergebnis["unveraendert"] is True


def test_dieses_profil_leiste_und_x_leert(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_TEST + """
fenster._search_set_scope("profile")
suchen("haare")
ergebnis["leiste"] = hint.text.text() if hint.isVisibleTo(view) else ""
suchen("a -haare")
ergebnis["minus"] = proxy._filter_text
ergebnis["zeilen"] = proxy.rowCount()
hint.close_btn.click()
QApplication.processEvents()
ergebnis["text"] = fenster._mod_search.text()
ergebnis["leiste_weg"] = not hint.isVisibleTo(view)
# Ohne Filter: Ziehen geht wie immer (das eigentliche Ziehen von Qt abgeklemmt)
from PySide6.QtWidgets import QTreeView
gezogen = []
QTreeView.startDrag = lambda self, aktionen: gezogen.append(1)
view._tree.startDrag(Qt.DropAction.MoveAction)
ergebnis["ohne_filter_frei"] = gezogen
""")
    assert ergebnis["leiste"] == "Liste gefiltert: „haare“ · Genau so heißt: Haare"
    assert ergebnis["minus"] == "a -haare"
    assert ergebnis["zeilen"] == 2        # Optik, Mod A -- Haare fällt raus
    assert ergebnis["text"] == ""
    assert ergebnis["leiste_weg"] is True
    assert ergebnis["ohne_filter_frei"] == [1]


def test_leeres_feld_beendet_listen_modus(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_TEST + """
fenster._search_set_scope("shared")
suchen("haare")
box.list_btn.click()
QApplication.processEvents()
ergebnis["an"] = fenster._search_in_list
fenster._mod_search.clear()
QApplication.processEvents()
ergebnis["aus"] = fenster._search_in_list
suchen("haare")
ergebnis["box_wieder"] = not box.isHidden()
ergebnis["liste_frei"] = proxy._filter_text
""")
    assert ergebnis == {"an": True, "aus": False, "box_wieder": True, "liste_frei": ""}


def test_zeile_waehlen_beendet_listen_modus(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_TEST + """
fenster._search_set_scope("shared")
suchen("haare")
QApplication.sendEvent(fenster._mod_search, QKeyEvent(
    QEvent.Type.KeyPress, Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier))
QApplication.processEvents()
ergebnis["strg_enter"] = (fenster._search_in_list, proxy._filter_text)
# Klick ins Feld öffnet die Box wieder; eine Zeile wählen springt normal
fenster._search_reopen()
taste(Qt.Key.Key_Return)
ergebnis["danach"] = (fenster._search_in_list, proxy._filter_text,
                      view.get_current_folder_name(), hint.isVisibleTo(view))
""")
    assert ergebnis == {"strg_enter": [True, "haare"], "danach": [False, "", "Haare", False]}


def test_trenner_genau_auch_mit_chip_filter():
    proxy = _proxy("optik", "Optik_separator", "Optik Mod")
    proxy._mod_entries[0].is_separator = True
    proxy._mod_entries[1].category_ids = []
    proxy._filter_prop_ids = {999}          # eigene Eigenschaft, die nur „Optik Mod“ hat
    proxy._mod_entries[1].property_ids = [999]
    assert proxy.exact_names() == ["Optik"]
    # Erfüllt keine Mod darunter den Filter, ist auch der Trenner weg
    proxy._mod_entries[1].property_ids = []
    assert proxy.exact_names() == []


def test_knopf_nur_fuer_zeilen_die_die_liste_zeigt(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_TEST + """
fenster._search_set_scope("shared")
suchen("optik")
ergebnis["zeilen"] = [box.row_text(i)[0] for i in range(box.row_count())]
ergebnis["knopf"] = list(box._list_texts)
box.list_btn.click()
QApplication.processEvents()
ergebnis["gewaehlt"] = view.get_current_folder_name()
""")
    assert ergebnis["zeilen"] == ["Optik", "Mod A", "Haare"]
    # Ein passender Trenner bringt in der Liste seine Mods mit -- also überall ein Knopf
    assert ergebnis["knopf"] == ["In Mod-Liste zeigen: Default"] * 3
    assert ergebnis["gewaehlt"] == "Optik_separator"


def test_uebersetzung_steht_in_der_zeile_ihres_originals():
    proxy = _proxy("deutsch", "Gemini")
    assert proxy._entry_matches_filter(0) is False
    proxy.set_translations({"Gemini": ["DE - Gemini Deutsch", "de_gemini"]})
    proxy._query_cache = (None, None, proxy._query_cache[2])
    assert proxy._entry_matches_filter(0) is True
    proxy._filter_text = "de - gemini deutsch"
    assert proxy.exact_names() == ["DE - Gemini Deutsch"]


def test_profilwechsel_abgelehnt_bleibt_wie_es_ist(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_TEST + """
fenster._search_set_scope("shared")
suchen("mod a")
fenster._search_open_profile = lambda profil: False
box.list_btn.click()
QApplication.processEvents()
ergebnis["stand"] = (fenster._search_in_list, fenster._current_profile_path.name,
                     proxy._filter_text, hint.isVisibleTo(view))
""")
    assert ergebnis["stand"] == [False, "Default", "", False]


def test_nur_uebersetzungen_in_der_zeile_ihres_originals():
    from anvil._mainwindow.search import _SearchMixin

    def e(name, original=""):
        return SimpleNamespace(name=name, display_name=name, translation_of=original)
    proxy = _proxy("x", "Gemini", "Raven", "DE Raven")
    fenster = SimpleNamespace(
        _mod_list_view=SimpleNamespace(_proxy_model=proxy),
        _current_mod_entries=[e("Gemini"), e("DE Gemini", "Gemini"),     # in der Zeile
                              e("Raven"), e("DE Raven", "Raven"),        # eigene Zeile (aus)
                              e("DE Fremd", "Fehlt"),                    # Original nicht da
                              e("DE Eve", "Gemini"),                     # anderes Profil
                              e("DE DE Gemini", "DE Gemini")])           # Kette
    fenster._owner_hidden = {"DE Eve"}
    assert _SearchMixin._search_translation_names(fenster) == {"Gemini": ["DE Gemini"]}
    # Neu geladen: Zuordnung frisch, gefilterte Liste neu geprüft, Leiste
    aufrufe = []
    fenster._search_translation_names = lambda: {"Gemini": ["DE Gemini"]}
    fenster._search_update_hint = lambda: aufrufe.append("leiste")
    fenster._search_known_names = lambda: []
    fenster._search_places_later = lambda: aufrufe.append("orte")
    proxy._filter_text = "de gemini"
    _SearchMixin._search_entries_changed(fenster)
    assert proxy._translations == {"Gemini": ["DE Gemini"]} and aufrufe == ["leiste", "orte"]
    assert proxy._entry_matches_filter(0) is True


def test_minus_nur_gegen_die_eigene_zeile():
    proxy = _proxy("eve -deutsch", "Eve Mod")
    proxy.set_translations({"Eve Mod": ["Eve Mod Deutsch"]})
    assert proxy._entry_matches_filter(0) is True       # wie die Box: Original bleibt
    assert _proxy("eve -mod", "Eve Mod")._entry_matches_filter(0) is False


def test_minus_ausnahme_kennt_die_namen_der_box():
    # "-4x- NSFW Posters" heißt eine Mod in einem anderen Profil: Minus gilt nicht
    proxy = _proxy("-4x- nsfw posters", "-4x- NSFW Posters Extra")
    assert proxy._entry_matches_filter(0) is False
    proxy.set_known_names(["-4x- NSFW Posters"])
    assert proxy._entry_matches_filter(0) is True


def test_minus_ausnahme_mit_uebersetzungsnamen():
    proxy = _proxy("-4x- nsfw posters deutsch", "-4x- NSFW Posters")
    proxy.set_translations({"-4x- NSFW Posters": ["-4x- NSFW Posters Deutsch"]})
    assert proxy._entry_matches_filter(0) is True
    assert proxy.exact_names() == ["-4x- NSFW Posters Deutsch"]


def test_box_hoehe_bleibt_beim_pfeil():
    from PySide6.QtWidgets import QApplication, QWidget
    from anvil.widgets.search_popup import SearchPopup
    QApplication.instance() or QApplication([])
    eltern = QWidget()
    eltern.resize(900, 700)
    box = SearchPopup(eltern)
    box.show_rows([("Rock", "", False), ("Mod", "eve", False)], eltern, list_texts=["", "Liste: eve"])
    hoehe = box.height()
    box.move_current(1)
    assert box.height() == hoehe and box.list_btn.isVisibleTo(box)
    box.move_current(-1)
    assert box.height() == hoehe and not box.list_btn.isVisibleTo(box)
    box.show_rows([("Rock", "", False)], eltern, list_texts=[""])
    assert not box.list_btn.sizePolicy().retainSizeWhenHidden()
