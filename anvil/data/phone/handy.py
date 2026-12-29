#!/usr/bin/env python3
"""Mod-Handy neben Cyberpunk. Wird von Anvil gestartet und bei jedem Start aufgefrischt.

handy.py start SPIELORDNER PROTON_ORDNER   ein Spielstart lang mitlaufen
handy.py zurueck                           nur aufräumen (nach einem Absturz)
handy.py pruefen                           0 = das Handy kann hier direkt unter Linux laufen

Zustand für Anvil in status.json: aus | wartet | laeuft | fehler | ende
Der Grund ist ein Kürzel (GRUENDE) oder der Text eines unerwarteten Fehlers."""
import ctypes
import fcntl
import glob
import json
import os
import re
import shutil
import signal
import subprocess as sp
import sys
import time

HIER = os.path.dirname(os.path.abspath(__file__))
HOME = os.path.expanduser("~")
NIRI_CONFIG = os.environ.get("NIRI_CONFIG") or (
    os.environ.get("XDG_CONFIG_HOME") or HOME + "/.config") + "/niri/config.kdl"
RUN = os.environ.get("XDG_RUNTIME_DIR", "/run/user/%d" % os.getuid())
GAMEMODE = HOME + "/.local/bin/gaming-mode.sh"  # eigenes Zusatzprogramm, meist nicht da
GM_CONFIG = os.path.dirname(os.path.dirname(NIRI_CONFIG)) + "/gaming-mode/config"
GM_AN = RUN + "/niri-gaming-mode-state"
GM_DAEMON = RUN + "/niri-gaming-mode-daemon-on"
GM_GESEHEN = RUN + "/niri-gaming-mode-relocated-wids"
MOD = "bin/x64/plugins/cyber_engine_tweaks/mods/VsAPIOverlay"
SPIEL_EXE, SPIEL_APP = "cyberpunk2077.exe", "steam_app_1091500"
WARTEN_S = 180
HANDY_TITEL, HANDY_APP = "V's API Overlay", "steam_proton"
MAUS = HIER + "/maus.txt"
AUF, ZU = "\n// Anvil phone begin (removed after the game)\n", "// Anvil phone end\n"
LAYOUT = "    layout {\n        gaps 0\n        default-column-width { proportion 1.0; }\n    }\n"
REGEL = '''window-rule {
    match app-id=r#"^steam_proton$"# title=r#"^V's API Overlay"#
    open-focused false
    focus-ring { off; }
    border { off; }
    draw-border-with-background false
}
'''
# Für niri ohne „layout“ je Monitor, oder wenn der Nutzer dort schon ein eigenes hat
REGEL_SPIEL = '''window-rule {
    match app-id=r#"^steam_app_1091500$"#
    default-column-width { proportion 1.0; }
}
'''
# Direkt unter Linux: der Nutzer hat es erlaubt / beim letzten Mal ging es schief
ERLAUBT, SCHIEF, GEMALT = (HIER + "/direkt-" + n for n in ("erlaubt", "schief", "gemalt"))
MARKE = "HANDY_DIREKT=" + HIER
GRUENDE = ("mod_off", "no_proton", "not_started", "no_window", "silent", "died", "niri_config", "busy", "sandbox", "not_ready")


def log(*a):
    z = time.strftime("%d.%m. %H:%M:%S ") + " ".join(map(str, a))
    print(z, flush=True)
    with open(HIER + "/handy.log", "a") as f:
        f.write(z + "\n")


def melde(zustand, grund=""):
    log("Zustand:", zustand, grund)
    tmp = HIER + "/status.json.neu"
    with open(tmp, "w") as f:
        json.dump({"zustand": zustand, "grund": grund, "lauf": LAUF, "pid": os.getpid()}, f)
    os.replace(tmp, HIER + "/status.json")


LAUF = os.environ.get("HANDY_LAUF", "")
GM_VON_UNS = False


def lies(p):
    try:
        with open(p, newline="") as f:  # Zeilenenden lassen, wie sie sind
            return f.read()
    except OSError:
        return ""


# ── niri ─────────────────────────────────────────────────────────────

def niri_dateien():
    """config.kdl und alles, was sie einbindet, in der Reihenfolge von niri."""
    gefunden, offen = [], [NIRI_CONFIG]
    while offen:
        p = os.path.realpath(offen.pop(0))
        if p in gefunden or not os.path.isfile(p):
            continue
        gefunden.append(p)
        ziele = re.findall(r'^[ \t]*include\b[^"\n]*"([^"\n]+)"', lies(p), re.M)
        offen[:0] = [os.path.join(os.path.dirname(p), os.path.expanduser(z)) for z in ziele]
    return gefunden


def ohne_handy(text):
    return re.sub(re.escape(AUF) + ".*?" + re.escape(ZU), "", text, flags=re.S)


def block(text, i):
    """Inhalt des Blocks, dessen Klammer vor *i* aufging."""
    tiefe, j = 1, i
    while tiefe and j < len(text):
        tiefe += {"{": 1, "}": -1}.get(text[j], 0)
        j += 1
    return text[i:j]


def gueltig(text):
    p = HIER + "/niri-probe.kdl"
    schreibe(p, text)
    try:
        return sp.run(["niri", "validate", "-c", p], capture_output=True).returncode == 0
    finally:
        os.unlink(p)


def mit_handy(texte, namen, breit=True):
    """{Datei: neuer Text}: volle Breite auf dem Monitor des Spiels, kein Rahmen ums Handy."""
    texte = {p: ohne_handy(t) for p, t in texte.items()}
    haupt = next(iter(texte))
    muster = re.compile(r'^[ \t]*output[ \t]+"(?:%s)"[ \t]*\{' % "|".join(map(re.escape, namen)), re.M | re.I)
    neu = {}
    for p, t in texte.items() if breit else ():  # niri nimmt den ersten passenden Block
        treffer = muster.search(t)
        if treffer:
            i = treffer.end()
            if re.search(r"(?:^|[;{}])[ \t]*layout\b", block(t, i), re.M):
                breit = False
                break
            neu[p] = t[:i] + AUF + LAYOUT + ZU + t[i:]
            break
    regel = REGEL
    if not breit:
        regel += REGEL_SPIEL
    elif not neu:
        regel += 'output "%s" {\n%s}\n' % (namen[0], LAYOUT)
    neu[haupt] = neu.get(haupt, texte[haupt]) + AUF + regel + ZU
    return neu


def monitor():
    """Namen des Monitors, auf dem das Spiel aufgeht (Anschluss und Gerätename)."""
    name = ""
    if eigener_gamemode():
        m = re.search(r'^PRIMARY_OUTPUT="?([^"\n]+)', lies(GM_CONFIG), re.M)
        name = m[1].strip() if m else ""
    name = name or next((w["output"] for w in frag("workspaces") if w["is_focused"]), "")
    schirme = frag("outputs") or {}
    if name not in schirme:
        raise RuntimeError("niri_config")
    o = schirme[name]
    return [name, " ".join(str(o.get(k) or "Unknown") for k in ("make", "model", "serial"))]


def schreibe(p, text):
    """Erst daneben schreiben, dann tauschen: so ist die Datei nie halb leer."""
    p = os.path.realpath(p)  # Link bleibt Link
    tmp = p + ".handy-neu"
    with open(tmp, "w", newline="") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    if os.path.exists(p):
        shutil.copymode(p, tmp)
    os.replace(tmp, p)


def niri_an():
    texte = {p: lies(p) for p in niri_dateien()}
    if not texte:
        raise RuntimeError("niri_config")
    breit = gueltig(REGEL + 'output "DP-1" {\n%s}\n' % LAYOUT)
    if not breit and not gueltig(REGEL + REGEL_SPIEL):
        raise RuntimeError("niri_config")
    neu = mit_handy(texte, monitor(), breit)
    os.makedirs(HIER + "/niri-backup", exist_ok=True)
    for p in neu:
        schreibe(HIER + "/niri-backup/" + p.strip("/").replace("/", "__"), ohne_handy(texte[p]))
    schreibe(HIER + "/niri-changed.json", json.dumps(list(neu)))
    for p, t in neu.items():
        schreibe(p, t)
    v = sp.run(["niri", "validate", "-c", NIRI_CONFIG], capture_output=True, text=True)
    if v.returncode:
        log(v.stderr[-500:])
        raise RuntimeError("niri_config")


def niri_zurueck():
    liste = HIER + "/niri-changed.json"
    try:
        dateien = json.loads(lies(liste) or "[]")
    except ValueError:
        dateien = niri_dateien()
    for p in dateien:
        t = lies(p)
        if AUF in t:
            schreibe(p, ohne_handy(t))
            log(os.path.basename(p), "zurückgesetzt")
    if os.path.exists(liste):
        os.unlink(liste)


def aktion(*a):
    sp.run(["niri", "msg", "action", *map(str, a)], capture_output=True)


def frag(was):
    try:
        return json.loads(sp.run(["niri", "msg", "--json", was], capture_output=True, text=True, timeout=5).stdout)
    except (ValueError, OSError, sp.TimeoutExpired):
        return []


# ── X11 (KDE, GNOME und andere) ───────────────────────────────────────

class X11:
    """Fensterliste und Fenster nach vorne holen, ohne Zusatzprogramm."""

    def __init__(self):
        x = self.x = ctypes.CDLL("libX11.so.6")
        lang, zeiger = ctypes.c_ulong, ctypes.c_void_p
        x.XOpenDisplay.restype = zeiger
        self.d = x.XOpenDisplay(None)
        if not self.d:
            raise RuntimeError("no_window")
        x.XDefaultRootWindow.restype = x.XInternAtom.restype = lang
        x.XDefaultRootWindow.argtypes = [zeiger]
        x.XInternAtom.argtypes = [zeiger, ctypes.c_char_p, ctypes.c_int]
        x.XSync.argtypes = [zeiger, ctypes.c_int]
        x.XFree.argtypes = [zeiger]
        x.XSendEvent.argtypes = [zeiger, lang, ctypes.c_int, ctypes.c_long, zeiger]
        x.XGetWindowProperty.argtypes = [zeiger, lang, lang, ctypes.c_long, ctypes.c_long, ctypes.c_int, lang,
                                         zeiger, zeiger, zeiger, zeiger, zeiger]
        # Ein Fenster, das gerade zugeht, darf uns nicht beenden
        self._still = ctypes.CFUNCTYPE(ctypes.c_int, zeiger, zeiger)(lambda *_: 0)
        x.XSetErrorHandler(self._still)
        self.wurzel = x.XDefaultRootWindow(self.d)

    def _atom(self, name):
        return self.x.XInternAtom(self.d, name.encode(), 0)

    def _wert(self, w, name):
        typ, form = ctypes.c_ulong(), ctypes.c_int()
        n, rest, p = ctypes.c_ulong(), ctypes.c_ulong(), ctypes.c_void_p()
        self.x.XGetWindowProperty(self.d, w, self._atom(name), 0, 4096, 0, 0, *map(ctypes.byref, (typ, form, n, rest, p)))
        if not p.value:
            return b"" if form.value == 8 else []
        try:
            if form.value == 32:
                return list(ctypes.cast(p, ctypes.POINTER(ctypes.c_ulong))[:n.value])
            return ctypes.string_at(p, n.value)
        finally:
            self.x.XFree(p)

    def fenster(self):
        aktiv = (self._wert(self.wurzel, "_NET_ACTIVE_WINDOW") or [0])[0]
        liste = []
        for w in self._wert(self.wurzel, "_NET_CLIENT_LIST") or []:
            titel = self._wert(w, "_NET_WM_NAME") or self._wert(w, "WM_NAME") or b""
            klasse = (self._wert(w, "WM_CLASS") or b"").split(b"\0")
            liste.append({"id": w, "title": titel.decode(errors="ignore"), "is_focused": w == aktiv,
                          "app_id": klasse[1].decode(errors="ignore") if len(klasse) > 1 else ""})
        return liste

    def nach_vorne(self, w):
        class Nachricht(ctypes.Structure):
            _fields_ = [("type", ctypes.c_int), ("serial", ctypes.c_ulong), ("send_event", ctypes.c_int),
                        ("display", ctypes.c_void_p), ("window", ctypes.c_ulong), ("message_type", ctypes.c_ulong),
                        ("format", ctypes.c_int), ("data", ctypes.c_long * 5), ("rest", ctypes.c_long * 12)]
        # 2 = Wunsch des Nutzers, sonst verweigert KDE den Fokus
        m = Nachricht(33, 0, 1, self.d, w, self._atom("_NET_ACTIVE_WINDOW"), 32, (ctypes.c_long * 5)(2, 0, 0, 0, 0))
        self.x.XSendEvent(self.d, self.wurzel, 0, 0x180000, ctypes.byref(m))
        self.x.XSync(self.d, 0)


# ── Prozesse ─────────────────────────────────────────────────────────

def prozesse():
    for p in os.listdir("/proc"):
        if p.isdigit():
            try:
                with open("/proc/%s/cmdline" % p, "rb") as f:
                    yield int(p), f.read().split(b"\0")
            except OSError:
                pass


def spiel_pid():
    return next((p for p, c in prozesse() if c[0].lower().endswith(SPIEL_EXE.encode())), None)


def von_uns(pid):
    """Direkt gestartet: das Handy selbst und die Programme, die es für andere Mods startet."""
    try:
        with open("/proc/%d/environ" % pid, "rb") as f:
            return MARKE.encode() in f.read().split(b"\0")
    except OSError:
        return False


def handy_pids():
    marke = win_pfad(HIER + "/fenster.py").encode()
    return [p for p, c in prozesse() if marke in c or von_uns(p)]


def handy_aus():
    for sig in (signal.SIGTERM, signal.SIGKILL):
        for p in handy_pids():
            try:
                os.kill(p, sig)
            except OSError:
                pass
        for _ in range(10):
            if not handy_pids():
                return
            time.sleep(.1)
    log("ACHTUNG, Handy läuft noch:", handy_pids())


def win_pfad(p):
    return "Z:" + p.replace("/", "\\")


def proton_von(ordner):
    m = re.search(r"^(/.*)/files/share/", lies(ordner + "/config_info"), re.M)
    if not m or not os.path.isfile(m[1] + "/proton"):
        raise RuntimeError("no_proton")
    return m[1] + "/proton"


def umgebung_von(pid):
    try:
        with open("/proc/%d/environ" % pid, "rb") as f:
            zeilen = f.read().decode(errors="ignore").split("\0")
    except OSError:
        return {}
    return dict(z.split("=", 1) for z in zeilen if "=" in z)


def gleicher_rechner(pid):
    """Steam als Flatpak hat ein eigenes /tmp: ein zweites Wine käme dem Spiel dort in die Quere."""
    try:
        return os.path.samestat(os.stat("/proc/%d/root/tmp" % pid), os.stat("/tmp"))
    except OSError:
        return True


def handy_an(pid, ordner, comp, x11=False):
    if not gleicher_rechner(pid):
        raise RuntimeError("sandbox")
    with open(HIER + "/handy_config.json", "w") as f:
        json.dump({"allow_helpers": False}, f)
    e = {k: v for k, v in os.environ.items()
         if k not in ("SteamAppId", "SteamGameId", "SteamOverlayGameId", "LD_PRELOAD", "HANDY_LAUF")}
    for k, v in umgebung_von(pid).items():  # gleiche Proton-Schalter wie das Spiel
        if k.startswith("PROTON_") or k in ("WINEFSYNC", "WINEESYNC", "WINENTSYNC"):
            e[k] = v
    steam = next((p for p in lies(ordner + "/config_info").splitlines()
                  if os.path.isfile(p + "/steam.sh")), HOME + "/.local/share/Steam")
    e.update(STEAM_COMPAT_DATA_PATH=ordner, STEAM_COMPAT_CLIENT_INSTALL_PATH=steam,
             PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1", HANDY_FENSTER_NEU="1" if x11 else "")
    with open(HIER + "/proton.log", "w") as aus:
        return sp.Popen([proton_von(ordner), "runinprefix", HIER + "/python/pythonw.exe",
                         win_pfad(HIER + "/fenster.py"), win_pfad(comp),
                         "--no-webengine", "--no-tray"],
                        cwd=HIER, env=e, stdout=aus, stderr=sp.STDOUT, start_new_session=True)


def direkt_moeglich():
    """Braucht niri, PyQt6 und LayerShellQt vom System."""
    try:
        return sp.run([sys.executable, HIER + "/nativ.py", "--pruefen"], stdout=sp.DEVNULL, stderr=sp.DEVNULL,
                      timeout=20).returncode == 0
    except (OSError, sp.TimeoutExpired):
        return False


def handy_direkt(comp):
    if os.path.exists(GEMALT):
        os.unlink(GEMALT)
    with open(HIER + "/nativ_config.json", "w") as f:
        json.dump({"allow_helpers": True, "exit_with_game": True}, f)
    k, _, v = MARKE.partition("=")
    e = {**os.environ, k: v, "PYTHONDONTWRITEBYTECODE": "1"}
    with open(HIER + "/nativ.log", "w") as aus:
        return sp.Popen([sys.executable, HIER + "/nativ.py", comp, "--no-webengine", "--no-tray"],
                        cwd=HIER, env=e, stdout=aus, stderr=sp.STDOUT, start_new_session=True)


def eigener_gamemode():
    return "niri-gaming-mode-state" in lies(GAMEMODE)


def gamemode(*a):
    sp.run([GAMEMODE, *a], stdin=sp.DEVNULL, stdout=sp.DEVNULL, stderr=sp.DEVNULL)


def wartenden_abloesen():
    """Ein früherer Lauf wartet noch auf sein Spiel: der neue Start übernimmt."""
    try:
        d = json.loads(lies(HIER + "/status.json"))
        pid = int(d["pid"])
        with open("/proc/%d/cmdline" % pid, "rb") as f:
            unser = os.path.abspath(__file__).encode() in f.read().split(b"\0")
        if d["zustand"] == "wartet" and unser and pid != os.getpid():
            os.kill(pid, signal.SIGTERM)
    except (ValueError, KeyError, TypeError, OSError):
        pass


def mit_niri():
    """Aus dem Flatpak gestartet fehlen manchmal die Adressen von niri und dem Bildschirm."""
    namen = ("NIRI_SOCKET", "WAYLAND_DISPLAY", "DISPLAY", "XAUTHORITY")
    if not all(os.environ.get(k) for k in namen):
        try:
            aus = sp.run(["systemctl", "--user", "show-environment"], capture_output=True, text=True).stdout
        except OSError:
            aus = ""
        for z in aus.splitlines():
            k, _, v = z.partition("=")
            if k in namen:
                os.environ.setdefault(k, v)
    if os.environ.get("HANDY_X11") or not shutil.which("niri"):
        return False
    if not os.path.exists(os.environ.get("NIRI_SOCKET", "")):
        s = sorted(glob.glob(RUN + "/niri.*.sock"), key=os.path.getmtime)
        if s:
            os.environ["NIRI_SOCKET"] = s[-1]
    return bool(frag("outputs"))  # antwortet es auch wirklich?


# ── Ablauf ───────────────────────────────────────────────────────────

class Lauf:
    """KDE, GNOME und andere: Fenster über X11, an den Einstellungen wird nichts geändert."""

    def __init__(self, ordner, comp, app=SPIEL_APP):
        self.ordner, self.comp, self.app = ordner, comp, app
        self.handy = None
        self.gestartet = 0
        self.laeuft = False
        self.erst = 0
        self.maus = "0"
        self.beginn = time.time()
        self.x11 = None

    def spielfenster(self, fenster):
        return next((w for w in fenster if w["app_id"] == self.app and "Cyberpunk" in (w["title"] or "")), None)

    def fenster(self):
        if self.x11 is None:
            self.x11 = X11()
        return self.x11.fenster()

    def nach_vorne(self, w):
        self.x11.nach_vorne(w["id"])

    def handyfenster(self, fenster):
        return next((w for w in fenster if w["app_id"] == HANDY_APP
                     and (w["title"] or "").startswith(HANDY_TITEL)), None)

    def spiel_bereit(self, w, jetzt):
        return jetzt - self.erst > 10

    def handy_sichtbar(self, w, spiel):
        pass

    def starten(self, pid):
        return handy_an(pid, self.ordner, self.comp, x11=not isinstance(self, NiriLauf))

    def runde(self, pid):
        fenster, jetzt = self.fenster(), time.time()
        spiel = self.spielfenster(fenster)
        if spiel:
            self.erst = self.erst or jetzt
            if self.handy is None and self.spiel_bereit(spiel, jetzt):
                self.gestartet = time.time()
                self.handy = self.starten(pid)
                log("Handy-Programm gestartet")
            w = self.handyfenster(fenster)
            if w:
                self.handy_sichtbar(w, spiel)
        elif not self.erst and jetzt - self.beginn > WARTEN_S:
            raise RuntimeError("no_window")
        if self.handy and not self.laeuft and self.handy.poll() is None:
            try:
                lebt = os.path.getmtime(self.comp + "/../ipc/heartbeat.txt") >= self.gestartet
            except OSError:
                lebt = False
            if lebt and jetzt - self.gestartet > 3:
                self.laeuft = True
                melde("laeuft")
            elif jetzt - self.gestartet > 45:
                raise RuntimeError("silent")
        if self.handy and self.handy.poll() is not None:
            if not spiel and self.handy.poll() == 0:
                return  # das Spiel geht gerade zu, das Handy war nur schneller
            raise RuntimeError("died")

    def maus_geben(self):
        """Nur wenn das Handy die Maus will (F10), bekommt es sie; danach wieder das Spiel."""
        will = lies(MAUS).strip()
        if will == self.maus or will not in ("0", "1"):
            return
        fenster = self.fenster()
        ziel = self.spielfenster(fenster) if will == "0" else self.handyfenster(fenster)
        if ziel is None:
            return  # Fenster kommt gleich, nächste Runde
        self.maus = will
        vorne = next((w for w in fenster if w["is_focused"]), None)
        # nie aus einem anderen Programm herausreißen
        if self.darf_holen(vorne, will):
            self.nach_vorne(ziel)
            log("Maus an", "Handy" if will == "1" else "Spiel")

    def darf_holen(self, vorne, will):
        # Wayland-Programme sind über X11 unsichtbar: „nichts vorne“ kann der Browser sein
        return will == "1" if vorne is None else vorne["app_id"] in (self.app, HANDY_APP)


class NiriLauf(Lauf):
    def __init__(self, *a):
        super().__init__(*a)
        self.gross = {}

    def fenster(self):
        return frag("windows")

    def nach_vorne(self, w):
        aktion("focus-window", "--id", w["id"])

    def darf_holen(self, vorne, will):
        return vorne is None or super().darf_holen(vorne, will)

    def spiel_bereit(self, w, jetzt):
        i = w["id"]
        self.gross.setdefault(i, jetzt)
        if self.gross[i]:
            # erst wenn der GameMode das Fenster auf seine Arbeitsfläche gelegt hat
            if ("wm:%d" % i) in lies(GM_GESEHEN).split() or jetzt - self.gross[i] > 6:
                time.sleep(1)
                aktion("toggle-windowed-fullscreen", "--id", i)
                self.gross[i] = 0
            return False
        return super().spiel_bereit(w, jetzt)

    def handy_sichtbar(self, w, spiel):
        if w["workspace_id"] != spiel["workspace_id"]:
            ws = {x["id"]: x for x in frag("workspaces")}
            ziel, hier = ws.get(spiel["workspace_id"]), ws.get(w["workspace_id"])
            if ziel:
                idx = ziel["idx"]  # die Nummer gilt nur auf ihrem Monitor
                if hier and hier["output"] != ziel["output"]:
                    aktion("move-window-to-monitor", "--id", w["id"], ziel["output"])
                aktion("move-window-to-workspace", "--window-id", w["id"], "--focus", "false", idx)


class DirektLauf(Lauf):
    """niri: das Handy liegt als eigene Ebene über dem Spiel, an den Einstellungen wird nichts geändert."""

    def fenster(self):
        return frag("windows")

    def handyfenster(self, fenster):
        return None

    def starten(self, pid):
        return handy_direkt(self.comp)

    def maus_geben(self):
        pass  # das Handy holt und gibt sie selbst


def start(spielordner, ordner):
    comp = os.path.join(spielordner, MOD, "companion")
    if not os.path.isfile(comp + "/vao_companion.py"):
        return melde("aus", "mod_off")
    niri = mit_niri()
    direkt = niri and os.path.exists(ERLAUBT) and not os.path.exists(SCHIEF) and direkt_moeglich()
    if not direkt:
        if not os.path.isfile(HIER + "/python/pythonw.exe"):
            raise RuntimeError("not_ready")
        proton_von(ordner)
        schreibe(MAUS, "0")
    if niri and not direkt:
        if eigener_gamemode() and os.path.exists(GM_AN):
            gamemode("off", "--from-daemon")  # sonst wirft die neue niri-Datei seine Monitor-Werte um
        niri_an()
    melde("wartet")
    ende = time.time() + WARTEN_S
    while not (pid := spiel_pid()):
        if time.time() > ende:
            return melde("fehler", "not_started")
        time.sleep(.5)
    log("Spiel gestartet", pid)
    if not niri:  # derselbe Bildschirm wie das Spiel
        vom_spiel = umgebung_von(pid)
        if vom_spiel.get("DISPLAY"):
            os.environ["DISPLAY"] = vom_spiel["DISPLAY"]
        # Im Container von Steam zeigt es auf eine Datei, die es hier draußen nicht gibt
        if os.path.isfile(vom_spiel.get("XAUTHORITY", "")):
            os.environ["XAUTHORITY"] = vom_spiel["XAUTHORITY"]
    if niri and not direkt and eigener_gamemode() and not os.path.exists(GM_AN):
        global GM_VON_UNS
        GM_VON_UNS = True
        gamemode("on")
    lauf, naechste, fehler = (DirektLauf if direkt else NiriLauf if niri else Lauf)(ordner, comp), 0, ""
    while spiel_pid():
        if not fehler:
            try:
                if time.time() >= naechste:
                    lauf.runde(pid)
                    naechste = time.time() + .5
                lauf.maus_geben()
            except RuntimeError as x:
                fehler = str(x)
                if direkt and not os.path.exists(GEMALT) and fehler in ("died", "silent"):
                    schreibe(SCHIEF, fehler)  # beim nächsten Mal der alte Weg
                handy_aus()
                melde("fehler", fehler)
        time.sleep(.15 if lauf.laeuft and not fehler else .5)
    handy_aus()
    if not fehler:
        melde("ende")


def main():
    if sys.argv[1:] == ["pruefen"]:
        return 0 if mit_niri() and direkt_moeglich() else 1
    sperre = open(HIER + "/.sperre", "w")
    for _ in range(50 if sys.argv[1:2] == ["start"] else 1):
        try:
            fcntl.flock(sperre, fcntl.LOCK_EX | fcntl.LOCK_NB)
            break
        except OSError:
            if sys.argv[1:2] == ["start"]:
                wartenden_abloesen()
            time.sleep(.1)
    else:
        if sys.argv[1:2] == ["start"]:
            melde("fehler", "busy")
        return 0  # läuft schon, der andere räumt selbst auf
    for s in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
        signal.signal(s, lambda *_: sys.exit(1))
    if sys.argv[1:] == ["zurueck"]:
        handy_aus()
        niri_zurueck()
        return 0
    if len(sys.argv) != 4 or sys.argv[1] != "start":
        print(__doc__)
        return 2
    if os.path.exists(HIER + "/handy.log") and os.path.getsize(HIER + "/handy.log") > 300000:
        os.replace(HIER + "/handy.log", HIER + "/handy.alt.log")
    try:
        start(*sys.argv[2:])
    except Exception as x:
        melde("fehler", str(x))
        log(repr(x))
    finally:
        for s in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
            signal.signal(s, signal.SIG_IGN)  # das Aufräumen nicht unterbrechen
        handy_aus()
        niri_zurueck()
        # Stürzt das Spiel vor seinem Fenster ab, sieht der GameMode-Dienst es nie und schaltet nie ab
        if GM_VON_UNS and not spiel_pid() and os.path.exists(GM_AN) and not os.path.exists(GM_DAEMON):
            gamemode("off", "--from-daemon")
    return 0


if __name__ == "__main__":
    sys.exit(main())
