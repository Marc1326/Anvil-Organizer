"""Geteilte Mods behalten die Reihenfolge von Default.

Anlass: Eine Übersetzung kam neu in Default, stand dort über ihrem Original
und landete im gekoppelten Profil darunter -- im Spiel gewann die englische
Datei.
"""

import pytest

from anvil.core import shared_mods as sm
from anvil.core.mod_list_io import (
    ensure_profile_modlists, read_profile_modlist, write_active_mods,
    write_global_modlist, write_profile_modlist,
)

DEFAULT = [
    "gameplay_separator", "TWR", "CyberBane", "Deutsch", "DF",
    "optimierung_separator", "Opt",
]


@pytest.fixture
def profiles(tmp_path):
    d = tmp_path / ".profiles"
    for name in ("Default", "Vanilla", "Solo"):
        (d / name).mkdir(parents=True)
    write_global_modlist(d, DEFAULT)
    ensure_profile_modlists(d)
    data = sm.load_shared(d)
    data.set_targets("gameplay_separator", ["Vanilla", "Solo"])
    assert sm.save_shared(d, data)
    return d


def _liste(profiles, name):
    return read_profile_modlist(profiles / name, profiles)


def _sicherung(profiles, name):
    from datetime import date
    return profiles / name / f"{sm.ALIGN_BACKUP}-{date.today().isoformat()}"


def _setze(profiles, name, liste):
    write_profile_modlist(profiles / name, liste, profiles, propagate=False)


# ── follow_order ─────────────────────────────────────────────────────

def test_gemeinsame_mods_folgen_der_quelle():
    ziel = ["g_separator", "DF", "Eigen", "Deutsch"]
    quelle = ["g_separator", "Deutsch", "DF"]
    assert sm.follow_order(ziel, quelle, {"DF", "Deutsch"}) == [
        "g_separator", "Deutsch", "Eigen", "DF"]


def test_eigene_mods_bleiben_auf_ihrem_platz():
    ziel = ["Eigen 1", "B", "Eigen 2", "A", "Eigen 3"]
    neu = sm.follow_order(ziel, ["A", "B"], {"A", "B"})
    assert neu == ["Eigen 1", "A", "Eigen 2", "B", "Eigen 3"]


def test_keine_mod_wechselt_ihren_trenner():
    ziel = ["x_separator", "B", "y_separator", "A"]
    # In der Quelle steht A vor B -- im Ziel liegen sie unter verschiedenen
    # Trennern; ein Wechsel aenderte ihren Zielpfad
    assert sm.follow_order(ziel, ["A", "B"], {"A", "B"}) == ziel


def test_nur_genannte_mods_ruecken():
    ziel = ["B", "A"]
    assert sm.follow_order(ziel, ["A", "B"], {"A"}) == ["B", "A"]


# ── Ausrichten ───────────────────────────────────────────────────────

def test_ausrichten_dreht_die_uebersetzung_im_gekoppelten_profil(profiles):
    """Marcs Fall: in Vanilla stand Dark Future über der Übersetzung."""
    _setze(profiles, "Vanilla", [
        "gameplay_separator", "CyberBane", "DF", "TWR", "Deutsch",
        "optimierung_separator", "Opt"])
    assert sm.align_order(profiles, "Default", "Vanilla", DEFAULT)
    vanilla = _liste(profiles, "Vanilla")
    assert vanilla.index("Deutsch") < vanilla.index("DF")
    assert vanilla == [
        "gameplay_separator", "TWR", "CyberBane", "Deutsch", "DF",
        "optimierung_separator", "Opt"]


def test_ausrichten_legt_vorher_eine_sicherung_an(profiles):
    alt = ["gameplay_separator", "DF", "Deutsch", "TWR", "CyberBane",
           "optimierung_separator", "Opt"]
    _setze(profiles, "Vanilla", alt)
    sm.align_order(profiles, "Default", "Vanilla", DEFAULT, backup=True)
    sicherung = _sicherung(profiles, "Vanilla")
    assert sicherung.is_file()
    assert "+DF\n+Deutsch" in sicherung.read_text(encoding="utf-8")
    # Eine vorhandene Sicherung bleibt -- sie hält den Stand vor dem Umbau
    _setze(profiles, "Vanilla", list(reversed(alt)))
    sm.align_order(profiles, "Default", "Vanilla", DEFAULT, backup=True)
    assert "+DF\n+Deutsch" in sicherung.read_text(encoding="utf-8")


def test_ausrichten_ohne_unterschied_schreibt_nichts(profiles):
    assert not sm.align_order(profiles, "Default", "Vanilla", DEFAULT,
                              backup=True)
    assert not _sicherung(profiles, "Vanilla").exists()


def test_ausrichten_in_die_andere_richtung(profiles):
    """Geschoben im gekoppelten Profil: Default folgt."""
    _setze(profiles, "Vanilla", [
        "gameplay_separator", "TWR", "CyberBane", "DF", "Deutsch",
        "optimierung_separator", "Opt"])
    assert sm.align_order(profiles, "Vanilla", "Default", DEFAULT)
    default = _liste(profiles, "Default")
    assert default.index("DF") < default.index("Deutsch")


def test_nicht_geteiltes_rueckt_nicht(profiles):
    """Opt ist nicht geteilt -- seine Lage im Zielprofil bleibt."""
    _setze(profiles, "Vanilla", [
        "gameplay_separator", "TWR", "CyberBane", "Deutsch", "DF",
        "optimierung_separator", "Opt", "Eigen"])
    _setze(profiles, "Default", [
        "gameplay_separator", "TWR", "CyberBane", "Deutsch", "DF",
        "optimierung_separator", "Eigen", "Opt"])
    assert not sm.align_order(profiles, "Default", "Vanilla",
                              _liste(profiles, "Default"))


# ── Einzelne Mod nachziehen (nicht gekoppelte Profile) ───────────────

def test_gezogene_mod_rueckt_neben_ihren_nachbarn(profiles):
    _setze(profiles, "Solo", [
        "gameplay_separator", "TWR", "CyberBane", "DF", "Eigen", "Deutsch",
        "optimierung_separator", "Opt"])
    assert sm.follow_moved(profiles, "Default", "Solo", DEFAULT, ["Deutsch"])
    assert _liste(profiles, "Solo") == [
        "gameplay_separator", "TWR", "CyberBane", "Deutsch", "DF", "Eigen",
        "optimierung_separator", "Opt"]


def test_gezogene_mod_ohne_nachbarn_bleibt(profiles):
    _setze(profiles, "Solo", [
        "gameplay_separator", "Deutsch", "optimierung_separator", "Opt",
        "TWR", "CyberBane", "DF"])
    vorher = _liste(profiles, "Solo")
    assert not sm.follow_moved(profiles, "Default", "Solo", DEFAULT,
                               ["Deutsch"])
    assert _liste(profiles, "Solo") == vorher


def test_nur_die_gezogene_mod_rueckt(profiles):
    """Andere geteilte Mods behalten im Zielprofil ihre eigene Reihenfolge."""
    _setze(profiles, "Solo", [
        "gameplay_separator", "CyberBane", "TWR", "DF", "Deutsch",
        "optimierung_separator", "Opt"])
    sm.follow_moved(profiles, "Default", "Solo", DEFAULT, ["Deutsch"])
    assert _liste(profiles, "Solo") == [
        "gameplay_separator", "CyberBane", "TWR", "Deutsch", "DF",
        "optimierung_separator", "Opt"]


# ── Neu geteilte Mod ─────────────────────────────────────────────────

def test_neu_geteilte_mod_landet_ueber_ihrem_nachbarn(profiles):
    """Neu installiert: nicht ans Trennerende, sondern über Dark Future."""
    ohne = [n for n in DEFAULT if n != "Deutsch"]
    for p in ("Default", "Vanilla", "Solo"):
        _setze(profiles, p, ohne)
    write_active_mods(profiles / "Vanilla", {"TWR", "CyberBane", "DF"})
    sm.sync_profiles(profiles, ohne)
    # Vanilla hat Dark Future weiter oben als Default
    _setze(profiles, "Vanilla", [
        "gameplay_separator", "DF", "TWR", "CyberBane",
        "optimierung_separator", "Opt"])
    _setze(profiles, "Default", DEFAULT)
    sm.sync_profiles(profiles, DEFAULT, owners={})
    vanilla = _liste(profiles, "Vanilla")
    assert vanilla.index("Deutsch") == vanilla.index("DF") - 1
    assert vanilla[0] == "gameplay_separator"


def test_neu_geteilte_mod_ohne_nachbarn_kommt_ans_trennerende(profiles):
    reihe = ["gameplay_separator", "TWR", "Neu",
             "optimierung_separator", "Opt"]
    ohne = [n for n in reihe if n != "Neu"]
    for p in ("Default", "Vanilla", "Solo"):
        _setze(profiles, p, ohne)
    sm.sync_profiles(profiles, ohne)
    # Der erste Abgleich zieht den neu geteilten Trenner nach unten
    _setze(profiles, "Vanilla", ohne)
    _setze(profiles, "Default", reihe)
    sm.sync_profiles(profiles, reihe)
    assert _liste(profiles, "Vanilla") == reihe


# ── Im Fenster: gekoppelt, getrennt ──────────────────────────────────

@pytest.fixture
def vorbereitet(profiles):
    """Wie im echten Leben: das Teilen ist laengst abgeglichen."""
    sm.sync_profiles(profiles, DEFAULT)
    for p in ("Vanilla", "Solo"):
        _setze(profiles, p, DEFAULT)
    return profiles


def _fenster(profiles, profil="Default", kopplung="Vanilla", getrennt=True):
    from anvil.core.mod_entry import ModEntry
    from tests.test_geteilte_mods import _Fenster

    class _F(_Fenster):
        def _get_profile_list(self):
            return ["Default", "Vanilla", "Solo"]

    eintraege = [ModEntry(name=n, is_separator=n.endswith("_separator"),
                          enabled=True, priority=i)
                 for i, n in enumerate(_liste(profiles, profil))]
    w = _F(None, profiles, profil, eintraege)
    w.getrennt = getrennt
    w.kopplung = kopplung
    w.log = []

    class _Log:
        def add_log(self, stufe, text):
            w.log.append((stufe, text))

    w._log_panel = _Log()
    return w


VANILLA_ALT = ["gameplay_separator", "CyberBane", "DF", "TWR", "Deutsch",
               "optimierung_separator", "Opt"]


@pytest.mark.usefixtures("vorbereitet")
def test_abgleich_richtet_das_gekoppelte_profil_aus(profiles):
    _setze(profiles, "Vanilla", VANILLA_ALT)
    w = _fenster(profiles)
    assert "Vanilla" in w._sync_all_profiles()
    vanilla = _liste(profiles, "Vanilla")
    assert vanilla.index("Deutsch") < vanilla.index("DF")
    assert _sicherung(profiles, "Vanilla").is_file()
    from anvil.core.translator import tr
    assert w.log == [("info", tr("log.order_aligned_backup", profile="Vanilla"))]
    # Nichts mehr zu tun: keine weitere Zeile
    w._sync_all_profiles()
    assert len(w.log) == 1
    # Solo ist nicht gekoppelt -- bleibt, wie es ist
    assert _liste(profiles, "Solo") == DEFAULT


@pytest.mark.usefixtures("vorbereitet")
def test_ohne_trennung_bleibt_vanilla(profiles):
    _setze(profiles, "Vanilla", VANILLA_ALT)
    w = _fenster(profiles, getrennt=False)
    w._sync_all_profiles()
    w._follow_shared_order(["Deutsch"])
    assert _liste(profiles, "Vanilla") == VANILLA_ALT


@pytest.mark.usefixtures("vorbereitet")
def test_ohne_kopplung_rueckt_nur_die_geschobene_mod(profiles):
    _setze(profiles, "Vanilla", VANILLA_ALT)
    w = _fenster(profiles, kopplung="")
    w._sync_all_profiles()
    assert _liste(profiles, "Vanilla") == VANILLA_ALT
    w._follow_shared_order(["Deutsch"])
    assert _liste(profiles, "Vanilla") == [
        "gameplay_separator", "CyberBane", "Deutsch", "DF", "TWR",
        "optimierung_separator", "Opt"]


@pytest.mark.usefixtures("vorbereitet")
def test_geschoben_in_vanilla_default_folgt(profiles):
    w = _fenster(profiles, profil="Vanilla")
    # Gezogen: Dark Future über die Übersetzung
    _setze(profiles, "Vanilla", ["gameplay_separator", "TWR", "CyberBane",
                                 "DF", "Deutsch", "optimierung_separator", "Opt"])
    w._follow_shared_order(["DF"])
    default = _liste(profiles, "Default")
    assert default.index("DF") < default.index("Deutsch")
    # Der Abgleich danach zieht den Zug nicht zurück
    w._sync_all_profiles()
    vanilla = _liste(profiles, "Vanilla")
    assert vanilla.index("DF") < vanilla.index("Deutsch")


@pytest.mark.usefixtures("vorbereitet")
def test_geschoben_in_default_beide_folgen(profiles):
    _setze(profiles, "Solo", ["gameplay_separator", "CyberBane", "TWR",
                              "Deutsch", "DF", "optimierung_separator", "Opt"])
    w = _fenster(profiles)
    neu = ["gameplay_separator", "TWR", "CyberBane", "DF", "Deutsch",
           "optimierung_separator", "Opt"]
    _setze(profiles, "Default", neu)
    w._follow_shared_order(["DF"])
    w._sync_all_profiles()
    assert _liste(profiles, "Vanilla") == neu
    # Solo: nur Dark Future rückt, CyberBane/TWR behalten ihre Reihenfolge
    assert _liste(profiles, "Solo") == [
        "gameplay_separator", "CyberBane", "TWR", "DF", "Deutsch",
        "optimierung_separator", "Opt"]


@pytest.mark.usefixtures("vorbereitet")
def test_geschoben_in_solo_aendert_sonst_nichts(profiles):
    w = _fenster(profiles, profil="Solo")
    _setze(profiles, "Solo", ["gameplay_separator", "DF", "TWR", "CyberBane",
                              "Deutsch", "optimierung_separator", "Opt"])
    w._follow_shared_order(["DF"])
    assert _liste(profiles, "Default") == DEFAULT
    assert _liste(profiles, "Vanilla") == DEFAULT


# ── Grenzen: Trenner ─────────────────────────────────────────────────

def test_mod_unter_anderem_trenner_wird_nicht_abgeglichen(profiles):
    """In Vanilla steht DF unter einem anderen Trenner als in Default -- ein
    Zug dort darf der Abgleich nicht zurückdrehen."""
    _setze(profiles, "Vanilla", [
        "gameplay_separator", "TWR", "CyberBane", "Deutsch",
        "optimierung_separator", "DF", "Opt"])
    vorher = _liste(profiles, "Vanilla")
    assert not sm.align_order(profiles, "Default", "Vanilla", DEFAULT)
    assert not sm.align_order(profiles, "Vanilla", "Default", DEFAULT)
    assert _liste(profiles, "Vanilla") == vorher
    assert _liste(profiles, "Default") == DEFAULT


def test_nicht_geteilter_trenner_wandert_nicht(profiles):
    """„optimierung“ ist hier nicht geteilt: sein Block bleibt in Vanilla
    stehen, auch wenn er in Default nach oben wandert."""
    neu = ["optimierung_separator", "Opt", "gameplay_separator", "TWR",
           "CyberBane", "Deutsch", "DF"]
    _setze(profiles, "Default", neu)
    assert not sm.align_order(profiles, "Default", "Vanilla", neu)
    assert _liste(profiles, "Vanilla") == DEFAULT


@pytest.mark.usefixtures("vorbereitet")
def test_zug_im_gekoppelten_profil_ueber_den_trenner_bleibt(profiles):
    """DF steht in Default unter einem anderen (auch geteilten) Trenner als
    in Vanilla. Der Zug in Vanilla bleibt -- der Abgleich holt ihn nicht
    nach Default-Lage zurück."""
    data = sm.load_shared(profiles)
    data.set_targets("optimierung_separator", ["Vanilla", "Solo"])
    assert sm.save_shared(profiles, data)
    _setze(profiles, "Default", ["gameplay_separator", "TWR", "CyberBane",
                                 "Deutsch", "optimierung_separator", "Opt",
                                 "DF"])
    w = _fenster(profiles, profil="Vanilla")
    gezogen = ["gameplay_separator", "DF", "TWR", "CyberBane", "Deutsch",
               "optimierung_separator", "Opt"]
    _setze(profiles, "Vanilla", gezogen)
    w._follow_shared_order(["DF"])
    w._sync_all_profiles()
    assert _liste(profiles, "Vanilla") == gezogen


def test_mehrere_gezogene_mods_behalten_ihre_reihenfolge(profiles):
    reihe = ["gameplay_separator", "TWR", "CyberBane", "Deutsch", "DF",
             "optimierung_separator", "Opt"]
    _setze(profiles, "Solo", ["gameplay_separator", "DF", "Eigen", "TWR",
                              "CyberBane", "Deutsch",
                              "optimierung_separator", "Opt"])
    assert sm.follow_moved(profiles, "Default", "Solo", reihe,
                           ["TWR", "CyberBane", "Deutsch"])
    assert _liste(profiles, "Solo") == [
        "gameplay_separator", "TWR", "CyberBane", "Deutsch", "DF", "Eigen",
        "optimierung_separator", "Opt"]


def test_nachbar_unter_trenner_mit_zielpfad_wird_nicht_genommen(profiles):
    """Eine einzeln geteilte Mod rutscht nicht unter einen Trenner mit
    eigenem Zielpfad, nur weil ihr Nachbar dort steht."""
    reihe = ["frei_separator", "Neu", "Nachbar", "pfad_separator", "P"]
    data = sm.load_shared(profiles)
    data.separators.clear()
    data.set_targets("Neu", ["Vanilla"])
    data.set_targets("Nachbar", ["Vanilla"])
    assert sm.save_shared(profiles, data)
    ohne = [n for n in reihe if n != "Neu"]
    for p in ("Default", "Vanilla"):
        _setze(profiles, p, ohne)
    sm.sync_profiles(profiles, ohne)
    _setze(profiles, "Vanilla", ["frei_separator", "pfad_separator",
                                 "Nachbar", "P"])
    _setze(profiles, "Default", reihe)
    sm.sync_profiles(profiles, reihe, pinned={"pfad_separator"}, owners={})
    vanilla = _liste(profiles, "Vanilla")
    assert sm.separator_of("Neu", vanilla) != "pfad_separator"


def test_nachbar_unter_unsichtbarem_trenner_wird_nicht_genommen(profiles):
    reihe = ["frei_separator", "Neu", "Nachbar"]
    data = sm.load_shared(profiles)
    data.separators.clear()
    data.set_targets("Neu", ["Vanilla"])
    data.set_targets("Nachbar", ["Vanilla"])
    assert sm.save_shared(profiles, data)
    ohne = [n for n in reihe if n != "Neu"]
    for p in ("Default", "Vanilla"):
        _setze(profiles, p, ohne)
    sm.sync_profiles(profiles, ohne)
    _setze(profiles, "Vanilla", ["frei_separator", "solo_separator",
                                 "Nachbar"])
    _setze(profiles, "Default", reihe)
    sm.sync_profiles(profiles, reihe, owners={"solo_separator": "Solo"})
    vanilla = _liste(profiles, "Vanilla")
    assert sm.separator_of("Neu", vanilla) != "solo_separator"


def test_mod_unter_geteiltem_trenner_bleibt_bei_ihm(profiles):
    """Deutsch steht in Default unter dem geteilten „gameplay“. Steht DF in
    Vanilla unter einem eigenen Trenner, bleibt Deutsch trotzdem bei
    „gameplay“."""
    ohne = [n for n in DEFAULT if n != "Deutsch"]
    for p in ("Default", "Vanilla", "Solo"):
        _setze(profiles, p, ohne)
    sm.sync_profiles(profiles, ohne)
    _setze(profiles, "Vanilla", ["gameplay_separator", "TWR", "CyberBane",
                                 "eigen_separator", "DF",
                                 "optimierung_separator", "Opt"])
    _setze(profiles, "Default", DEFAULT)
    sm.sync_profiles(profiles, DEFAULT, owners={})
    assert sm.separator_of("Deutsch", _liste(profiles, "Vanilla")) == (
        "gameplay_separator")


def test_ohne_getrennte_profile_kein_nachbar(profiles):
    """Die Nachbar-Regel gilt nur bei „Profile getrennt“."""
    ohne = [n for n in DEFAULT if n != "Deutsch"]
    for p in ("Default", "Vanilla", "Solo"):
        _setze(profiles, p, ohne)
    sm.sync_profiles(profiles, ohne)
    _setze(profiles, "Vanilla", ["gameplay_separator", "DF", "TWR",
                                 "CyberBane", "optimierung_separator", "Opt"])
    _setze(profiles, "Default", DEFAULT)
    sm.sync_profiles(profiles, DEFAULT)
    vanilla = _liste(profiles, "Vanilla")
    assert vanilla.index("Deutsch") == vanilla.index("optimierung_separator") - 1


@pytest.mark.usefixtures("vorbereitet")
def test_gesichert_wird_nur_beim_ersten_ausrichten(profiles):
    w = _fenster(profiles)
    _setze(profiles, "Vanilla", VANILLA_ALT)
    w._sync_all_profiles()
    sicherung = _sicherung(profiles, "Vanilla")
    assert sicherung.is_file()
    sicherung.rename(sicherung.with_name(sm.ALIGN_BACKUP + "-2026-01-01"))
    _setze(profiles, "Vanilla", VANILLA_ALT)
    w._sync_all_profiles()
    assert not sicherung.exists()
    # Beim Koppeln wird gesichert
    _setze(profiles, "Vanilla", VANILLA_ALT)
    w._align_coupled(backup=True)
    assert sicherung.is_file()


# ── Trenner-Reihenfolge und Trennerwechsel (Marc, 05.12.) ────────────

ZWEI = ["gameplay_separator", "TWR", "CyberBane", "Deutsch", "DF",
        "optimierung_separator", "Opt", "Opt 2"]


@pytest.fixture
def zwei(profiles):
    """gameplay und optimierung sind beide nach Vanilla geteilt."""
    for p in ("Default", "Vanilla", "Solo"):
        _setze(profiles, p, ZWEI)
    data = sm.load_shared(profiles)
    data.set_targets("optimierung_separator", ["Vanilla"])
    assert sm.save_shared(profiles, data)
    return profiles


def test_geteilte_trenner_tauschen_ihre_plaetze(zwei):
    """In Vanilla steht „optimierung“ unten, in Default oben."""
    profiles = zwei
    default = ["optimierung_separator", "Opt", "Opt 2", "gameplay_separator",
               "TWR", "CyberBane", "Deutsch", "DF"]
    _setze(profiles, "Default", default)
    assert sm.align_order(profiles, "Default", "Vanilla", default)
    assert _liste(profiles, "Vanilla") == default


def test_eigene_trenner_bleiben_auf_ihrem_platz(zwei):
    profiles = zwei
    _setze(profiles, "Vanilla", [
        "eigen_separator", "E1", "gameplay_separator", "TWR", "CyberBane",
        "Deutsch", "DF", "mein_separator", "E2", "optimierung_separator",
        "Opt", "Opt 2"])
    default = ["optimierung_separator", "Opt", "Opt 2", "gameplay_separator",
               "TWR", "CyberBane", "Deutsch", "DF"]
    _setze(profiles, "Default", default)
    sm.align_order(profiles, "Default", "Vanilla", default)
    # Der kleinere Block wandert, direkt vor den grösseren
    assert _liste(profiles, "Vanilla") == [
        "eigen_separator", "E1", "optimierung_separator", "Opt", "Opt 2",
        "gameplay_separator", "TWR", "CyberBane", "Deutsch", "DF",
        "mein_separator", "E2"]


def test_mod_wechselt_zwischen_gemeinsamen_trennern(zwei):
    """DF steht in Default unter „optimierung“: in Vanilla wandert es mit."""
    profiles = zwei
    default = ["gameplay_separator", "TWR", "CyberBane", "Deutsch",
               "optimierung_separator", "Opt", "DF", "Opt 2"]
    _setze(profiles, "Default", default)
    sm.align_order(profiles, "Default", "Vanilla", default)
    assert _liste(profiles, "Vanilla") == default


def test_mod_unter_eigenem_trenner_bleibt(zwei):
    """In Vanilla unter einem eigenen Trenner: dahin kann Default nicht
    folgen -- also bleibt sie, sonst holte der Abgleich den Zug zurück."""
    profiles = zwei
    vanilla = ["gameplay_separator", "TWR", "CyberBane", "Deutsch",
               "eigen_separator", "DF", "optimierung_separator", "Opt",
               "Opt 2"]
    _setze(profiles, "Vanilla", vanilla)
    assert not sm.align_order(profiles, "Vanilla", "Default", ZWEI)
    assert not sm.align_order(profiles, "Default", "Vanilla", ZWEI)
    assert _liste(profiles, "Vanilla") == vanilla


def test_mod_wandert_nicht_in_einen_nur_dort_vorhandenen_trenner(zwei):
    """DF steht in Default unter „frei“, das nicht geteilt ist."""
    profiles = zwei
    default = ["gameplay_separator", "TWR", "CyberBane", "Deutsch",
               "frei_separator", "DF", "optimierung_separator", "Opt", "Opt 2"]
    _setze(profiles, "Default", default)
    vorher = _liste(profiles, "Vanilla")
    sm.align_order(profiles, "Default", "Vanilla", default)
    assert sm.separator_of("DF", _liste(profiles, "Vanilla")) == (
        sm.separator_of("DF", vorher))


@pytest.mark.usefixtures("vorbereitet")
def test_trenner_geschoben_in_vanilla_default_folgt(profiles):
    data = sm.load_shared(profiles)
    data.set_targets("optimierung_separator", ["Vanilla"])
    assert sm.save_shared(profiles, data)
    sm.sync_profiles(profiles, DEFAULT)
    for p in ("Default", "Vanilla"):
        _setze(profiles, p, DEFAULT)
    w = _fenster(profiles, profil="Vanilla")
    gezogen = ["optimierung_separator", "Opt", "gameplay_separator", "TWR",
               "CyberBane", "Deutsch", "DF"]
    _setze(profiles, "Vanilla", gezogen)
    w._follow_shared_order(["optimierung_separator", "Opt"])
    assert _liste(profiles, "Default") == gezogen
    w._sync_all_profiles()
    assert _liste(profiles, "Vanilla") == gezogen
    assert w.log == []      # das hat der Nutzer selbst gezogen


def test_neu_geteilter_trenner_zieht_keinen_block_unter_eigene_mods(zwei):
    """Neu geteiltes „neu“ steht in Vanilla noch ganz unten. Es kommt hinter
    seinen Vorgänger aus Default; „optimierung“ bleibt über den eigenen Mods."""
    profiles = zwei
    data = sm.load_shared(profiles)
    data.set_targets("neu_separator", ["Vanilla"])
    assert sm.save_shared(profiles, data)
    _setze(profiles, "Vanilla", [
        "gameplay_separator", "TWR", "CyberBane", "Deutsch", "DF",
        "optimierung_separator", "Opt", "Opt 2", "eigen_separator", "E1",
        "neu_separator", "N1"])
    default = ["gameplay_separator", "TWR", "CyberBane", "Deutsch", "DF",
               "neu_separator", "N1", "optimierung_separator", "Opt", "Opt 2"]
    _setze(profiles, "Default", default)
    sm.align_order(profiles, "Default", "Vanilla", default)
    assert _liste(profiles, "Vanilla") == default + ["eigen_separator", "E1"]


def test_der_untere_block_wandert(zwei):
    """Stehen zwei geteilte Blöcke falsch herum, bleibt der obere stehen --
    „gameplay“ kommt vor „optimierung“, egal wie gross es ist."""
    profiles = zwei
    _setze(profiles, "Vanilla", [
        "optimierung_separator", "Opt", "eigen_separator", "E1",
        "gameplay_separator", "TWR", "CyberBane", "Deutsch", "DF"])
    default = ["gameplay_separator", "TWR", "CyberBane", "Deutsch", "DF",
               "optimierung_separator", "Opt", "Opt 2"]
    _setze(profiles, "Default", default)
    sm.align_order(profiles, "Default", "Vanilla", default)
    assert _liste(profiles, "Vanilla") == [
        "gameplay_separator", "TWR", "CyberBane", "Deutsch", "DF",
        "optimierung_separator", "Opt", "eigen_separator", "E1"]


@pytest.mark.parametrize("wo", ["Vanilla", "Default"])
def test_doppelte_namen_werden_nicht_angefasst(zwei, wo):
    profiles = zwei
    liste = ZWEI + ["optimierung_separator"]
    _setze(profiles, wo, liste)
    anders = "Default" if wo == "Vanilla" else "Vanilla"
    _setze(profiles, anders, list(reversed(ZWEI)))
    vorher = _liste(profiles, "Vanilla")
    assert sm.align_order(profiles, "Default", "Vanilla", ZWEI) == ""
    assert _liste(profiles, "Vanilla") == vorher


def test_nicht_schreibbar_meldet_nichts(zwei, monkeypatch):
    profiles = zwei
    _setze(profiles, "Default", ["gameplay_separator", "TWR", "CyberBane", "DF",
                                 "Deutsch", "optimierung_separator", "Opt",
                                 "Opt 2"])
    monkeypatch.setattr(sm, "write_profile_modlist", lambda *a, **k: False)
    assert sm.align_order(profiles, "Default", "Vanilla", ZWEI) == ""


@pytest.mark.usefixtures("vorbereitet")
def test_zug_in_vanilla_ohne_wirkung_laesst_solo_in_ruhe(profiles):
    """Default hat nichts übernommen: dann ziehen andere Profile auch nicht nach."""
    w = _fenster(profiles, profil="Vanilla")
    solo = ["gameplay_separator", "CyberBane", "TWR", "Deutsch", "DF",
            "optimierung_separator", "Opt"]
    _setze(profiles, "Solo", solo)
    w._follow_shared_order(["CyberBane"])
    assert _liste(profiles, "Default") == DEFAULT
    assert _liste(profiles, "Solo") == solo


@pytest.mark.usefixtures("vorbereitet")
def test_koppeln_meldet_sich_in_der_log_leiste(profiles):
    from anvil.core.translator import tr
    w = _fenster(profiles)
    _setze(profiles, "Vanilla", ["gameplay_separator", "DF", "Deutsch", "TWR",
                                 "CyberBane", "optimierung_separator", "Opt"])
    assert w._align_coupled(backup=True) == "Vanilla"
    assert w.log == [("info", tr("log.order_aligned_backup", profile="Vanilla"))]
    _setze(profiles, "Vanilla", ["gameplay_separator", "DF", "Deutsch", "TWR",
                                 "CyberBane", "optimierung_separator", "Opt"])
    assert w._align_coupled(backup=True) == "Vanilla"
    assert w.log[-1] == ("info", tr("log.order_aligned", profile="Vanilla"))


def test_neu_geteilter_trenner_kommt_hinter_seinen_vorgaenger(zwei):
    """Der neue Block ist grösser als „optimierung“: stünde er unten, bliebe
    er beim Abgleich stehen und „optimierung“ rutschte unter die eigenen Mods."""
    profiles = zwei
    vanilla = ZWEI + ["eigen_separator", "E1"]
    _setze(profiles, "Vanilla", vanilla)
    write_active_mods(profiles / "Vanilla", set(vanilla))
    default = ["gameplay_separator", "TWR", "CyberBane", "Deutsch", "DF",
               "neu_separator", "N1", "N2", "N3", "N4", "N5",
               "optimierung_separator", "Opt", "Opt 2"]
    _setze(profiles, "Default", default)
    data = sm.load_shared(profiles)
    data.set_targets("neu_separator", ["Vanilla"])
    assert sm.save_shared(profiles, data)
    sm.sync_profiles(profiles, default, owners={})
    assert _liste(profiles, "Vanilla") == default + ["eigen_separator", "E1"]
    assert not sm.align_order(profiles, "Default", "Vanilla", default)


def test_trennerwechsel_kommt_ueber_den_nachbarn(zwei):
    """DF wechselt nach „optimierung“, direkt über Opt -- Opt bleibt über
    der eigenen Mod E1."""
    profiles = zwei
    _setze(profiles, "Vanilla", [
        "gameplay_separator", "TWR", "CyberBane", "Deutsch", "DF",
        "optimierung_separator", "Opt", "E1"])
    default = ["gameplay_separator", "TWR", "CyberBane", "Deutsch",
               "optimierung_separator", "DF", "Opt", "Opt 2"]
    _setze(profiles, "Default", default)
    sm.align_order(profiles, "Default", "Vanilla", default)
    assert _liste(profiles, "Vanilla") == [
        "gameplay_separator", "TWR", "CyberBane", "Deutsch",
        "optimierung_separator", "DF", "Opt", "E1"]


def test_eigenes_unter_wanderndem_block_wandert_mit(zwei):
    """Ein Preset oder Framework nur dieses Profils bleibt unter seinem
    Trenner, an seinem Platz zwischen den geteilten Mods."""
    profiles = zwei
    _setze(profiles, "Vanilla", [
        "optimierung_separator", "Opt", "Preset", "Opt 2",
        "gameplay_separator", "TWR", "CyberBane", "Deutsch", "DF"])
    default = ["gameplay_separator", "TWR", "CyberBane", "Deutsch", "DF",
               "optimierung_separator", "Opt", "Opt 2"]
    _setze(profiles, "Default", default)
    sm.align_order(profiles, "Default", "Vanilla", default)
    assert _liste(profiles, "Vanilla") == [
        "gameplay_separator", "TWR", "CyberBane", "Deutsch", "DF",
        "optimierung_separator", "Opt", "Preset", "Opt 2"]


def test_grosser_neuer_block_ohne_vorgaenger_wandert_selbst(zwei):
    """Der neue Block steht unten und ist grösser als alle alten: trotzdem
    wandert er nach oben, die alten bleiben über den eigenen Mods."""
    profiles = zwei
    neu = ["neu_separator", "N1", "N2", "N3", "N4", "N5", "N6", "N7", "N8",
           "N9"]
    _setze(profiles, "Vanilla", ZWEI + ["eigen_separator", "E1"] + neu)
    default = neu + ZWEI
    _setze(profiles, "Default", default)
    data = sm.load_shared(profiles)
    data.set_targets("neu_separator", ["Vanilla"])
    assert sm.save_shared(profiles, data)
    sm.align_order(profiles, "Default", "Vanilla", default)
    assert _liste(profiles, "Vanilla") == default + ["eigen_separator", "E1"]


def test_leerer_neuer_trenner_unten_kommt_an_seinen_platz(zwei):
    """Seine Mods waren schon da (einzeln geteilt) -- er selbst steht noch
    unten, wo er beim Anlegen hinkam."""
    profiles = zwei
    _setze(profiles, "Vanilla", ZWEI + ["eigen_separator", "E1", "neu_separator"])
    default = ZWEI[:5] + ["neu_separator"] + ZWEI[5:]
    _setze(profiles, "Default", default)
    data = sm.load_shared(profiles)
    data.set_targets("neu_separator", ["Vanilla"])
    assert sm.save_shared(profiles, data)
    sm.align_order(profiles, "Default", "Vanilla", default)
    assert _liste(profiles, "Vanilla") == default + ["eigen_separator", "E1"]


def test_ohne_trennung_kommt_neuer_trenner_ans_ende(zwei):
    profiles = zwei
    vanilla = ZWEI + ["eigen_separator", "E1"]
    _setze(profiles, "Vanilla", vanilla)
    write_active_mods(profiles / "Vanilla", set(vanilla))
    default = ZWEI[:5] + ["neu_separator", "N1"] + ZWEI[5:]
    _setze(profiles, "Default", default)
    data = sm.load_shared(profiles)
    data.set_targets("neu_separator", ["Vanilla"])
    assert sm.save_shared(profiles, data)
    sm.sync_profiles(profiles, default)
    assert _liste(profiles, "Vanilla") == vanilla + ["neu_separator", "N1"]


EIGEN = ["gameplay_separator", "TWR", "E1", "CyberBane", "Deutsch", "DF",
         "optimierung_separator", "Opt"]


@pytest.mark.usefixtures("vorbereitet")
def test_zug_in_default_zieht_nur_die_gezogene_mod(profiles):
    """CyberBane über TWR gezogen: TWR bleibt in Vanilla über der eigenen
    Mod E1, nur CyberBane rückt."""
    _setze(profiles, "Vanilla", EIGEN)
    w = _fenster(profiles)
    gezogen = ["gameplay_separator", "CyberBane", "TWR", "Deutsch", "DF",
               "optimierung_separator", "Opt"]
    _setze(profiles, "Default", gezogen)
    w._follow_shared_order(["CyberBane"])
    soll = ["gameplay_separator", "CyberBane", "TWR", "E1", "Deutsch", "DF",
            "optimierung_separator", "Opt"]
    assert _liste(profiles, "Vanilla") == soll
    w._sync_all_profiles()
    assert _liste(profiles, "Vanilla") == soll
    assert w.log == []


@pytest.mark.usefixtures("vorbereitet")
def test_zug_in_vanilla_zieht_in_default_nur_die_gezogene_mod(profiles):
    """Gegenrichtung: Default hat eine Mod, die Vanilla nicht hat."""
    _setze(profiles, "Default", EIGEN)
    w = _fenster(profiles, profil="Vanilla")
    _setze(profiles, "Vanilla", ["gameplay_separator", "CyberBane", "TWR",
                                 "Deutsch", "DF", "optimierung_separator",
                                 "Opt"])
    w._follow_shared_order(["CyberBane"])
    assert _liste(profiles, "Default") == [
        "gameplay_separator", "CyberBane", "TWR", "E1", "Deutsch", "DF",
        "optimierung_separator", "Opt"]


def test_trennerwechsel_richtet_sich_nur_nach_geteilten_nachbarn():
    """E1 gehört nur Vanilla und steht in Default unsichtbar über Opt: DF
    kommt trotzdem direkt über Opt, nicht über E1."""
    ziel = ["S1", "DF", "S2", "E1", "Opt"]
    quelle = ["S1", "S2", "DF", "E1", "Opt"]
    ziel = [n + "_separator" if n.startswith("S") else n for n in ziel]
    quelle = [n + "_separator" if n.startswith("S") else n for n in quelle]
    neu = sm.align_blocks(ziel, quelle, {"DF", "Opt"},
                          {"S1_separator", "S2_separator"})
    assert neu == ["S1_separator", "S2_separator", "E1", "DF", "Opt"]
