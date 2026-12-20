"""Spint: jeder Körper hat eine ID (welche Kleidung, was an ist)."""

from anvil.core import wardrobe_ids as I


def _leer():
    return {"body": None, "ids": {}, "ask": {}}


KLEIDUNG = {
    "Eve Top": {"eve"},
    "EBBP Kleid": {"ebbp"},
    "Schuh": {"eve", "ebbp", "vanilla"},
    "Unbekannt": set(),
}


def test_nur_passende_kleidung_gehoert_zur_id():
    d = _leer()
    assert I.members(d, "eve", KLEIDUNG) == {"Eve Top", "Schuh", "Unbekannt"}
    assert I.members(d, "ebbp", KLEIDUNG) == {"EBBP Kleid", "Schuh", "Unbekannt"}


def test_wechsel_merkt_alten_stand_und_holt_neuen():
    d = _leer()
    an = I.switch(d, None, "eve", {"Eve Top", "Schuh"}, KLEIDUNG)
    assert an == {"Eve Top", "Schuh"}
    # In Eve den Schuh aus, dann zu EBBP: was nur zu EBBP passt, geht an; der
    # Schuh passt zu beiden und bleibt, wie er war; Eve-Kleidung aus
    an = I.switch(d, "eve", "ebbp", {"Eve Top"}, KLEIDUNG)
    assert an == {"EBBP Kleid"}
    # zurück zu Eve: der Schuh bleibt aus, wie er dort war
    an = I.switch(d, "ebbp", "eve", an, KLEIDUNG)
    assert an == {"Eve Top"}
    assert d["body"] == "eve"


def test_kleidung_fuer_mehrere_koerper_hat_je_id_eigenes_an_aus():
    d = _leer()
    I.switch(d, None, "eve", {"Schuh"}, KLEIDUNG)
    an = I.switch(d, "eve", "ebbp", {"Schuh"}, KLEIDUNG)
    an.discard("Schuh")                     # in EBBP aus
    an = I.switch(d, "ebbp", "eve", an, KLEIDUNG)
    assert "Schuh" in an                    # in Eve weiter an
    an = I.switch(d, "eve", "ebbp", an, KLEIDUNG)
    assert "Schuh" not in an


def test_von_hand_zugeordnet_gehoert_dazu_und_nicht_mehr_ueberall():
    d = _leer()
    I.set_member(d, "ebbp", ["Unbekannt"], True, KLEIDUNG)
    assert "Unbekannt" in I.members(d, "ebbp", KLEIDUNG)
    assert "Unbekannt" not in I.members(d, "eve", KLEIDUNG)
    I.set_member(d, "eve", ["Schuh"], False, KLEIDUNG)
    assert "Schuh" not in I.members(d, "eve", KLEIDUNG)
    I.set_member(d, "eve", ["EBBP Kleid"], True, KLEIDUNG)
    assert "EBBP Kleid" in I.members(d, "eve", KLEIDUNG)


def test_umzug_nur_aus_profil_mit_einem_koerper():
    d = _leer()
    quellen = [("eve", {"eve"}, {"Unbekannt", "Eve Top"}, {"Unbekannt"}),
               ("ebb ( p, rb)  Angel", {"ebb", "ebbp", "angel"}, {"EBBP Kleid", "Schuh"}, {"Schuh"})]
    I.import_profiles(d, quellen, KLEIDUNG)
    # Eve Top passt laut Mod ohnehin -- von Hand nur das Unbekannte
    assert d["ids"]["eve"]["in"] == {"Unbekannt"}
    assert d["ids"]["eve"]["on"] == {"Unbekannt": True, "Eve Top": False}
    assert "ebb" not in d["ids"] and "ebbp" not in d["ids"]
    # Mit dem gemerkten Stand: Eve Top bleibt aus, Unbekannt an; der Schuh
    # (nie gemerkt) bleibt beim ersten Abgleich, wie er ist
    assert I.switch(d, None, "eve", set(), KLEIDUNG) == {"Unbekannt"}


def test_unbekanntes_aus_profil_mit_mehreren_koerpern_wird_gefragt():
    d = _leer()
    kleidung = dict(KLEIDUNG, **{"Raetsel": set()})
    I.import_profiles(d, [("ebb ( p, rb)  Angel", {"ebb", "angel"}, {"Raetsel", "Schuh"}, set())],
                      kleidung)
    assert d["ask"] == {"Raetsel": ["ebb ( p, rb)  Angel"], "Unbekannt": []}
    I.set_member(d, "angel", ["Raetsel"], True, kleidung)
    assert "Raetsel" not in d["ask"]


def test_zusatz_folgt_seiner_haupt_mod():
    kleidung = {"Kleid": {"vanilla"}, "Kleid EBBP": set()}
    zusaetze = {"Kleid EBBP": "Kleid"}
    eigene = {"Kleid EBBP": {"ebbp"}}
    d = _leer()
    # Zusatz passt zu EBBP: Haupt-Mod gehört mit dazu
    assert I.members(d, "ebbp", kleidung, zusaetze, eigene) == {"Kleid", "Kleid EBBP"}
    # bei Vanilla nur die Haupt-Mod
    assert I.members(d, "vanilla", kleidung, zusaetze, eigene) == {"Kleid"}
    # Zusatz ohne eigenen Körper folgt der Haupt-Mod
    assert I.members(d, "vanilla", kleidung, zusaetze, {}) == {"Kleid", "Kleid EBBP"}
    # nie an ohne Haupt-Mod
    d["ids"]["ebbp"] = {"in": set(), "out": set(), "on": {"Kleid": False, "Kleid EBBP": True}}
    assert I.switch(d, None, "ebbp", set(), kleidung, zusaetze, eigene) == set()


def test_speichern_und_laden(tmp_path):
    (tmp_path / "Kleiderschrank").mkdir()
    d = _leer()
    I.import_profiles(d, [("eve", {"eve"}, {"Eve Top"}, {"Eve Top"})], KLEIDUNG)
    d["ask"] = {"Unbekannt": ["x"]}
    d["body"] = "eve"
    assert I.save(tmp_path, d)
    zurueck = I.load(tmp_path)
    assert zurueck == d


def test_kein_koerper_ist_vanilla():
    assert I.id_of("") == "vanilla"
    assert I.id_of("eve") == "eve"


class _E:
    def __init__(self, name, sep=False, sub=False):
        self.name, self.is_separator, self.is_subseparator = name, sep or sub, sub


def test_trenner_ohne_sichtbare_kleidung_verschwindet_leerer_von_anfang_an_bleibt():
    from anvil._mainwindow.wardrobe_ids import _WardrobeIdsMixin
    reihe = [_E("Oberteile_separator", sep=True), _E("Eve Top"), _E("EBBP Top"),
             _E("Hosen_separator", sep=True), _E("EBBP Hose"),
             _E("Kopf_separator", sep=True), _E("Schmuck_subseparator", sub=True), _E("EBBP Kette"),
             _E("Neu_separator", sep=True)]
    sicht = _WardrobeIdsMixin._wi_drop(reihe, {"EBBP Top", "EBBP Hose", "EBBP Kette"})
    assert [e.name for e in sicht] == ["Oberteile_separator", "Eve Top", "Neu_separator"]


def test_erster_abgleich_aendert_nichts_am_an_aus():
    d = _leer()
    kleidung = {"Eve Kleid 1": {"eve"}, "Eve Kleid 2": {"eve"}, "Hut": set()}
    assert I.switch(d, None, "eve", {"Eve Kleid 1"}, kleidung) == {"Eve Kleid 1"}


def test_haupt_mod_mit_passendem_zusatz_geht_beim_ersten_besuch_an():
    kleidung = {"Kleid": {"vanilla"}, "Kleid EBBP": set(), "Kleid Schuh": set()}
    zusaetze = {"Kleid EBBP": "Kleid", "Kleid Schuh": "Kleid"}
    eigene = {"Kleid EBBP": {"ebbp"}}
    d = _leer()
    assert I.members(d, "ebbp", kleidung, zusaetze, eigene) == set(kleidung)
    I.switch(d, None, "vanilla", {"Kleid", "Kleid Schuh"}, kleidung, zusaetze, eigene)
    an = I.switch(d, "vanilla", "ebbp", {"Kleid", "Kleid Schuh"}, kleidung, zusaetze, eigene)
    assert an == {"Kleid", "Kleid EBBP", "Kleid Schuh"}


def test_haupt_mod_heraus_nimmt_ihre_zusaetze_mit():
    kleidung = {"Kleid": {"ebbp"}, "Kleid EBBP": set()}
    zusaetze = {"Kleid EBBP": "Kleid"}
    d = _leer()
    I.set_member(d, "ebbp", ["Kleid"], False, kleidung, zusaetze, {"Kleid EBBP": {"ebbp"}})
    assert I.members(d, "ebbp", kleidung, zusaetze, {"Kleid EBBP": {"ebbp"}}) == set()


def test_umbenennen_und_loeschen_ziehen_mit(tmp_path):
    (tmp_path / "Kleiderschrank").mkdir()
    d = _leer()
    I.set_member(d, "eve", ["Unbekannt"], True, KLEIDUNG)
    d["ids"]["eve"]["on"] = {"Unbekannt": False}
    I.save(tmp_path, d)
    I.rename_mod(tmp_path, "Unbekannt", "Hut")
    d = I.load(tmp_path)
    assert d["ids"]["eve"]["in"] == {"Hut"} and d["ids"]["eve"]["on"] == {"Hut": False}
    I.remove_mod(tmp_path, "Hut")
    d = I.load(tmp_path)
    assert d["ids"]["eve"]["in"] == set() and d["ids"]["eve"]["on"] == {}


def test_spint_verlassen_loest_alle_zeigen():
    from anvil._mainwindow.wardrobe_ids import _WardrobeIdsMixin
    from PySide6.QtWidgets import QApplication, QPushButton
    QApplication.instance() or QApplication([])

    class F(_WardrobeIdsMixin):
        _wi_hidden = 3
        aufrufe = 0

        def _wi_show_all_btn(self):
            return self.knopf

        def _wi_enforce(self):
            F.aufrufe += 1

    f = F()
    f.knopf = QPushButton()
    f.knopf.setCheckable(True)
    f._wp_here = lambda: False
    f._wi_show_all = True
    f.knopf.toggled.connect(f._wi_show_all_toggled)
    f.knopf.setChecked(True)
    f._wi_buttons_refresh(False)
    QApplication.processEvents()
    assert not f.knopf.isChecked() and not f._wi_show_all and F.aufrufe == 1
