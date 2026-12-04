"""Das Helferskript, das die Mod-Schicht einhängt.

Eigene Datei, damit overlay_mount.py lesbar bleibt.  Wer am Skript etwas
ändert, erhöht HELPER_VERSION -- sonst bleibt bei eingerichteten Nutzern
die alte Fassung in /usr/local/libexec im Einsatz.

Gestartet wird es als root (pkexec).  Der Python-Teil legt root sofort ab.
Die Schicht selbst baut ein Kindprozess in einem eigenen Benutzer-
Namensraum: Der Kernel merkt sich die Rechte dessen, der eine Schicht baut,
und arbeitet später damit (Kopieren, Aufräumen des Arbeitsordners).  Dort
sind es nur die Rechte des Aufrufers.  Der Helfer hängt die fertige
Schicht dann nur noch an den geprüften Zielordner (move_mount).

Der Python-Teil ist reines ASCII -- er läuft mit LC_ALL=C.
"""

HELPER_VERSION = 4
VERSION_TAG = "# anvil-helper-version:"

HELPER_PY = r'''
import array
import ctypes
import errno
import os
import pwd
import re
import signal
import socket
import stat
import sys
import time

QUELLE = "anvil-overlay"
O_PATH = getattr(os, "O_PATH", 0o10000000)
CAP_DAC_OVERRIDE, CAP_SYS_ADMIN, CAP_SETFCAP = 1, 21, 31
ADMIN, DAC, SETFCAP = 1 << CAP_SYS_ADMIN, 1 << CAP_DAC_OVERRIDE, 1 << CAP_SETFCAP
UMOUNT_NOFOLLOW, MNT_DETACH = 8, 2
CLONE_NEWUSER, CLONE_NEWNS = 0x10000000, 0x20000
SYS_MOVE_MOUNT, SYS_FSOPEN, SYS_FSCONFIG, SYS_FSMOUNT = 429, 430, 431, 432
FSCONFIG_SET_FLAG, FSCONFIG_SET_STRING, FSCONFIG_CMD_CREATE = 0, 1, 6
MOUNT_ATTR_NOSUID, MOUNT_ATTR_NODEV, MOUNT_ATTR_NOEXEC = 2, 4, 8
MOVE_MOUNT_F_EMPTY_PATH, MOVE_MOUNT_T_EMPTY_PATH = 4, 0x40
OVERLAY_MAGIC = 0x794C7630
ST_RDONLY, ST_NOSUID, ST_NODEV, ST_NOEXEC = 1, 2, 4, 8
STATX_ATTR_IMMUTABLE, STATX_ATTR_APPEND = 0x10, 0x20
ARBEIT = re.compile(r"/(\.anvil-work-[^/]+|\.overlay/work)/m[0-9]+$")
SPERRE = ("/etc", "/usr", "/boot", "/root", "/proc", "/sys", "/dev", "/run",
          "/var", "/bin", "/sbin", "/lib", "/lib32", "/lib64")
libc = ctypes.CDLL(None, use_errno=True)
libc.syscall.restype = ctypes.c_long
# Schon angehaengte Schichten -- scheitert danach etwas, kommen sie wieder ab
ANGEHAENGT = []
# Was das Bounding-Set behaelt; SETFCAP nur, wenn root selbst aufruft (s. u.)
ERLAUBT = [ADMIN | DAC]


def fehler(key, pfad=""):
    for fd in ANGEHAENGT:
        # Hat inzwischen jemand darin eingehaengt, nimmt MNT_DETACH das mit
        if not kinder(mnt_id(fd)):
            libc.umount2(("/proc/self/fd/%d" % fd).encode(), MNT_DETACH)
    sys.stderr.write("ANVIL_ERR %s %s\n" % (key, pfad))
    sys.stderr.flush()
    os._exit(1)


class Kopf(ctypes.Structure):
    _fields_ = [("version", ctypes.c_uint32), ("pid", ctypes.c_int)]


class Daten(ctypes.Structure):
    _fields_ = [("effective", ctypes.c_uint32), ("permitted", ctypes.c_uint32),
                ("inheritable", ctypes.c_uint32)]


def rechte(effektiv):
    kopf = Kopf(0x20080522, 0)
    daten = (Daten * 2)()
    daten[0].effective = effektiv
    daten[0].permitted = ERLAUBT[0]
    if libc.capset(ctypes.byref(kopf), daten) != 0:
        fehler("caps")


def werde_nutzer(nutzer):
    """Ab hier mit den Rechten des Aufrufers, dazu nur noch Einhaengen."""
    try:
        gruppe = pwd.getpwuid(nutzer).pw_gid
    except KeyError:
        fehler("bad_caller")
    # Die Zuordnung "0 <uid> 1" verlangt SETFCAP nur, wenn uid 0 ist
    if nutzer == 0:
        ERLAUBT[0] |= SETFCAP
    behalten = [CAP_DAC_OVERRIDE, CAP_SYS_ADMIN] + ([CAP_SETFCAP] if nutzer == 0 else [])
    for cap in range(64):
        if cap not in behalten:
            libc.prctl(24, cap, 0, 0, 0)            # PR_CAPBSET_DROP
    if libc.prctl(8, 1, 0, 0, 0) != 0:              # PR_SET_KEEPCAPS
        fehler("caps")
    try:
        os.setgroups([])
    except PermissionError:
        # Nur im Benutzer-Namensraum (Tests) gesperrt -- echtes root darf es
        with open("/proc/self/setgroups") as datei:
            if datei.read().strip() != "deny":
                fehler("caps")
    os.setresgid(gruppe, gruppe, gruppe)
    os.setresuid(nutzer, nutzer, nutzer)
    libc.prctl(38, 1, 0, 0, 0)                      # PR_SET_NO_NEW_PRIVS
    # DAC_OVERRIDE nur kurz: dem eigenen Kind die Zuordnung schreiben
    rechte(ADMIN)
    return gruppe


def sc(*args):
    ergebnis = libc.syscall(*args)
    if ergebnis < 0:
        nr = ctypes.get_errno()
        raise OSError(nr, os.strerror(nr))
    return ergebnis


def systemordner(pfad):
    if pfad.startswith(("/var/home/", "/run/media/")):
        return False
    if pfad in ("/", "/home", "/mnt", "/media", "/tmp", "/opt", "/srv"):
        return True
    return any(pfad == s or pfad.startswith(s + "/") for s in SPERRE)


def echt(fd):
    try:
        pfad = os.readlink("/proc/self/fd/%d" % fd)
    except OSError:
        pfad = ""
    if not pfad.startswith("/") or pfad.endswith(" (deleted)"):
        fehler("moved", pfad)
    return pfad


def oeffne(pfad, nutzer):
    """Oeffnet einen Ordner ohne Nebenwirkung (O_PATH) und prueft ihn."""
    if not pfad.startswith("/"):
        fehler("bad_conf")
    try:
        fd = os.open(pfad, O_PATH | os.O_DIRECTORY | os.O_CLOEXEC)
    except OSError as exc:
        fehler("not_dir" if exc.errno == errno.ENOTDIR else "missing", pfad)
    if os.fstat(fd).st_uid != nutzer:
        fehler("not_owner", pfad)
    if systemordner(echt(fd)):
        fehler("system_dir", pfad)
    return fd


def entpacke(roh):
    return os.fsdecode(re.sub(rb"\\([0-7]{3})", lambda m: bytes([int(m.group(1), 8)]), roh))


def mounts(quelle="/proc/self/mountinfo"):
    with open(quelle, "rb") as datei:
        for zeile in datei:
            teile = zeile.split()
            trenn = teile.index(b"-")
            yield {"id": int(teile[0]), "eltern": int(teile[1]), "geraet": teile[2],
                   "punkt": entpacke(teile[4]),
                   "typ": teile[trenn + 1], "quelle": teile[trenn + 2],
                   "optionen": teile[trenn + 3] if len(teile) > trenn + 3 else b""}


def kinder(kennung):
    return [m["punkt"] for m in mounts() if m["eltern"] == kennung]


def mnt_id(fd):
    with open("/proc/self/fdinfo/%d" % fd) as datei:
        for zeile in datei:
            if zeile.startswith("mnt_id:"):
                return int(zeile.split()[1])
    return -1


def unser(eintrag):
    return eintrag["typ"] == b"overlay" and (
        eintrag["quelle"] == QUELLE.encode()
        or b"/.overlay/stage/" in eintrag["optionen"])  # aeltere Fassungen


def tiefe(pfad):
    return pfad.rstrip("/").count("/")


def belegt(eintrag):
    """Arbeitet noch ein Prozess in der Schicht (Ordner, offene oder
    eingeblendete Datei)?  Der eigene Griff haelt sie ohnehin fest, also
    wird von Hand nachgesehen statt auf EBUSY gewartet.

    Proton (pressure-vessel) und Flatpak laufen in eigenen Mount-
    Namensraeumen: Dort hat dieselbe Schicht eine andere mnt_id, aber
    dasselbe Geraet.  Offene Dateien werden per O_PATH geoeffnet statt
    fdinfo zu lesen -- fdinfo kann an einer angehaltenen FUSE haengen.
    """
    # Auch im eigenen Namensraum kann es Kopien geben (Bind-Mount des Ordners)
    kennungen = {eintrag["id"]} | {m["id"] for m in mounts() if m["geraet"] == eintrag["geraet"]}
    try:
        gesehen = {os.readlink("/proc/self/ns/mnt")}
    except OSError:
        gesehen = set()
    praefix = eintrag["punkt"].rstrip("/") + "/"

    def unsere(fd):
        try:
            return mnt_id(fd) in kennungen
        finally:
            os.close(fd)

    for name in os.listdir("/proc"):
        if not name.isdigit() or int(name) == os.getpid():
            continue
        basis = "/proc/" + name
        try:
            ns = os.readlink(basis + "/ns/mnt")
        except OSError:
            continue
        if ns not in gesehen:
            gesehen.add(ns)
            try:
                kennungen.update(m["id"] for m in mounts(basis + "/mountinfo")
                                 if m["geraet"] == eintrag["geraet"])
            except (OSError, ValueError):
                pass
        verweise = [basis + "/cwd", basis + "/root"]
        try:
            verweise += [basis + "/fd/" + n for n in os.listdir(basis + "/fd")]
        except OSError:
            pass
        for verweis in verweise:
            try:
                fd = os.open(verweis, O_PATH | os.O_CLOEXEC)
            except OSError:
                continue
            if unsere(fd):
                return True
        try:
            with open(basis + "/maps", "rb") as datei:
                for zeile in datei:
                    teile = zeile.split(None, 5)
                    if len(teile) == 6:
                        pfad = os.fsdecode(teile[5].rstrip(b"\n"))
                        if pfad + "/" == praefix or pfad.startswith(praefix):
                            return True
        except OSError:
            continue
    return False


def haenge_ab(ziel, nutzer):
    """Nimmt nur eigene Overlays ab -- geprueft und abgehaengt am selben Griff."""
    eltern, name = os.path.split(ziel.rstrip("/"))
    if not name:
        fehler("bad_conf")
    try:
        efd = os.open(eltern or "/", O_PATH | os.O_DIRECTORY | os.O_CLOEXEC)
    except OSError:
        return
    for _stapel in range(20):
        try:
            kfd = os.open(name, O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                          dir_fd=efd)
        except OSError:
            break
        eintrag = next((m for m in mounts() if m["id"] == mnt_id(kfd)), None)
        if eintrag is None or not unser(eintrag) or eintrag["punkt"] != echt(kfd):
            os.close(kfd)
            break
        if os.fstat(kfd).st_uid != nutzer:
            fehler("not_owner", ziel)
        for versuch in range(5):
            if not belegt(eintrag):
                break
            if versuch == 4:
                fehler("busy", ziel)
            time.sleep(1)
        # Darin eingehaengtes (etwa von root) nimmt MNT_DETACH sonst mit ab --
        # erst nach der Wartezeit pruefen, direkt vor dem Abhaengen
        innen = kinder(eintrag["id"])
        if innen:
            fehler("submounts", innen[0])
        # Ueber den Griff, nicht den Namen: Was abgehaengt wird, ist genau
        # das gepruefte Overlay.  Der offene Griff haelt es fest -- deshalb
        # MNT_DETACH; ob noch jemand darin arbeitet, hat belegt() geprueft.
        if libc.umount2(("/proc/self/fd/%d" % kfd).encode(), MNT_DETACH) != 0:
            fehler("busy", "%s (%s)" % (ziel, os.strerror(ctypes.get_errno())))
        os.close(kfd)
        print("abgehaengt: %s" % ziel)
    os.close(efd)


# -- Bauen im eigenen Benutzer-Namensraum ------------------------------------

def sende(sock, text, fd=None):
    teile = [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array("i", [fd]))] if fd else []
    sock.sendmsg([text.encode()], teile)


def empfange(sock):
    groesse = socket.CMSG_SPACE(array.array("i").itemsize)
    daten, extra, _, _ = sock.recvmsg(4096, groesse)
    fd = None
    for ebene, art, roh in extra:
        if ebene == socket.SOL_SOCKET and art == socket.SCM_RIGHTS:
            fds = array.array("i")
            fds.frombytes(roh[:len(roh) - len(roh) % fds.itemsize])
            fd = fds[0]
            for rest in fds[1:]:
                os.close(rest)
    return daten.decode(errors="replace"), fd


def baue_eine(e):
    """Laeuft im Kind, im eigenen Namensraum.  Liefert den fertigen Mount-Griff."""
    if not ARBEIT.search(e["WORK"]):
        return "bad_work", e["WORK"]
    griffe = []
    for pfad in e["LOWER"] + [e["UPPER"], e["WORK"]]:
        try:
            griffe.append(os.open(pfad, O_PATH | os.O_DIRECTORY | os.O_CLOEXEC))
        except OSError:
            return "missing", pfad
    for pfad, fd in zip(e["LOWER"] + [e["UPPER"], e["WORK"]], griffe):
        # Erst hier zaehlt es: Der Helfer hat dieselben Namen vorher geprueft,
        # aber dazwischen kann ein anderer Ordner an ihrer Stelle liegen
        if fuse_ohne_allow_other(fd):
            return "fuse_layer", pfad
    lowers, ufd, wfd = griffe[:-2], griffe[-2], griffe[-1]
    if mnt_id(wfd) != mnt_id(ufd):
        return "work_other_fs", e["UPPER"]
    # Die Schicht wird bei jedem Deploy neu gebaut und bekommt neue Inodes.
    # Der Kernel stempelt die Herkunft des Lowers in den Upper -- passt sie
    # nicht mehr, endet der Mount mit ESTALE.
    try:
        os.removexattr("/proc/self/fd/%d" % ufd, "user.overlay.origin")
    except OSError:
        pass
    try:
        fs = sc(SYS_FSOPEN, b"overlay", 1)
    except OSError as exc:
        if exc.errno in (errno.ENOSYS, errno.ENODEV):
            return "kernel_old", e["ZIEL"]
        # EPERM: Kernel vor 5.11 oder gesperrte Namensraeume (Ubuntu/AppArmor)
        return ("userns" if exc.errno == errno.EPERM else "mount_failed"), \
            "%s (%s)" % (e["ZIEL"], exc.strerror)

    def setze(key, wert=None):
        if wert is None:
            sc(SYS_FSCONFIG, fs, FSCONFIG_SET_FLAG, key.encode(), None, 0)
        else:
            sc(SYS_FSCONFIG, fs, FSCONFIG_SET_STRING, key.encode(), wert.encode(), 0)

    try:
        setze("source", QUELLE)
        setze("lowerdir", ":".join("/proc/self/fd/%d" % fd for fd in lowers))
        setze("upperdir", "/proc/self/fd/%d" % ufd)
        setze("workdir", "/proc/self/fd/%d" % wfd)
        setze("userxattr")
        setze("index", "off")
        setze("redirect_dir", "nofollow")
        setze("metacopy", "off")
        sc(SYS_FSCONFIG, fs, FSCONFIG_CMD_CREATE, None, None, 0)
        # noexec am Ziel bleibt noexec -- sonst hoebe die Schicht es auf.
        # Schichten zaehlen nicht: ins Ziel darf der Nutzer ohnehin kopieren.
        noexec = e.get("NOEXEC")
        mfd = sc(SYS_FSMOUNT, fs, 1, MOUNT_ATTR_NOSUID | MOUNT_ATTR_NODEV
                 | (MOUNT_ATTR_NOEXEC if noexec else 0))
    except OSError as exc:
        try:
            meldung = os.read(fs, 512).decode(errors="replace").strip()
        except OSError:
            meldung = ""
        return "mount_failed", "%s (%s%s)" % (
            e["ZIEL"], exc.strerror, ": " + meldung if meldung else "")
    if os.fstatvfs(mfd).f_flag & ST_RDONLY:
        # Fremdes im Arbeitsordner kann der Kernel hier nicht wegraeumen --
        # dann haengt er nur lesend ein.
        return "bad_work", e["WORK"]
    return "ok", mfd


def kind(sock, eintraege):
    try:
        if libc.unshare(CLONE_NEWUSER | CLONE_NEWNS) != 0:
            sende(sock, "userns " + os.strerror(ctypes.get_errno()))
            return
        sende(sock, "bereit")
        if empfange(sock)[0] != "zugeordnet":
            return
        for e in eintraege:
            ergebnis, wert = baue_eine(e)
            if ergebnis != "ok":
                sende(sock, "%s %s" % (ergebnis, wert))
                return
            sende(sock, "ok", wert)
    except Exception as exc:  # noqa -- alles geht als Fehler an den Helfer
        sende(sock, "mount_failed %s" % exc)


def ordne_zu(pid, nutzer, gruppe):
    """Schreibt dem Kind die Zuordnung: im Namensraum root, draussen der Nutzer.

    Das Kind bleibt dabei unberuehrbar (nicht dumpable) -- also schreibt
    der Helfer, nicht das Kind selbst.
    """
    rechte(ERLAUBT[0])
    try:
        for datei, text in (("setgroups", "deny"), ("uid_map", "0 %d 1" % nutzer),
                            ("gid_map", "0 %d 1" % gruppe)):
            fd = os.open("/proc/%d/%s" % (pid, datei), os.O_WRONLY | os.O_CLOEXEC)
            try:
                os.write(fd, text.encode())
            finally:
                os.close(fd)
    except OSError as exc:
        rechte(ADMIN)
        fehler("userns", exc.strerror)
    rechte(ADMIN)


def baue(eintraege, nutzer, gruppe):
    eltern, kinds = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    pid = os.fork()
    if pid == 0:
        eltern.close()
        try:
            kind(kinds, eintraege)
        finally:
            os._exit(0)
    kinds.close()
    eltern.settimeout(120)
    griffe = []
    try:
        antwort, _ = empfange(eltern)
        if antwort != "bereit":
            # Leer: Das Kind ist vorher gestorben
            key, _, rest = antwort.partition(" ")
            fehler(key or "mount_failed", rest or eintraege[0]["ZIEL"])
        ordne_zu(pid, nutzer, gruppe)
        sende(eltern, "zugeordnet")
        for e in eintraege:
            antwort, fd = empfange(eltern)
            if antwort != "ok" or fd is None:
                key, _, rest = antwort.partition(" ")
                fehler(key or "mount_failed", rest or e["ZIEL"])
            griffe.append(fd)
    except (OSError, socket.timeout) as exc:
        fehler("mount_failed", str(exc))
    finally:
        eltern.close()
        os.waitpid(pid, 0)
    return griffe


def statfs_typ(fd):
    puffer = ctypes.create_string_buffer(256)
    if libc.fstatfs(fd, puffer) != 0:
        return -1
    return ctypes.c_long.from_buffer(puffer).value & 0xFFFFFFFF


def pruefe_schicht(mfd, noexec=False):
    """Das Kind koennte manipuliert sein -- also selbst nachsehen."""
    flags = os.fstatvfs(mfd).f_flag
    if statfs_typ(mfd) != OVERLAY_MAGIC or flags & ST_RDONLY \
            or not flags & ST_NOSUID or not flags & ST_NODEV \
            or noexec and not flags & ST_NOEXEC:
        fehler("mount_failed", "layer")
    # Nur ein frisch gebauter, noch nirgends haengender Mount
    if any(m["id"] == mnt_id(mfd) for m in mounts()):
        fehler("mount_failed", "layer")


def fuse_ohne_allow_other(fd):
    """Eine FUSE ohne allow_other erreichte ueber die Schicht sonst jeder.
    Geprueft wird am Griff -- im Kind an dessen eigenem."""
    eintrag = next((m for m in mounts() if m["id"] == mnt_id(fd)), None)
    return eintrag is not None and eintrag["typ"].split(b".")[0] in (b"fuse", b"fuseblk") \
        and b"allow_other" not in eintrag["optionen"].split(b",")


def untermount(zfd):
    """Darunter Eingehaengtes wuerde verdeckt -- an seiner Stelle koennte
    dann etwas ganz anderes liegen."""
    wurzel = echt(zfd).rstrip("/") + "/"
    return next((m["punkt"] for m in mounts() if m["punkt"].startswith(wurzel)), None)


def gesperrt(dirfd, name):
    """chattr +i oder +a -- das darf auch der Besitzer nicht aendern."""
    puffer = ctypes.create_string_buffer(256)
    # AT_SYMLINK_NOFOLLOW | AT_NO_AUTOMOUNT, STATX_BASIC_STATS
    flags = 0x900 | (0 if name else 0x1000)          # leer: AT_EMPTY_PATH
    statx = getattr(libc, "statx", None)
    if statx is None:
        fehler("kernel_old", "statx")
    if statx(dirfd, os.fsencode(name), flags, 0x7FF, puffer) != 0:
        # Nur "schon weg" ist harmlos -- sonst liesse sich die Pruefung per
        # chmod waehrend des Durchlaufs abschalten
        return ctypes.get_errno() != errno.ENOENT
    attribute = int.from_bytes(puffer.raw[8:16], sys.byteorder)
    return bool(attribute & (STATX_ATTR_IMMUTABLE | STATX_ATTR_APPEND))


def schreibbar(zfd, ziel, nutzer):
    """Ueber Schreibgeschuetztem waere die Schicht sonst fuer den Nutzer
    beschreibbar: ro eingebunden, Ziel ohne Schreibrecht, oder irgendwo
    darunter ein Eintrag mit chattr +i/+a (den ersetzte die Schicht)."""
    if os.fstatvfs(zfd).f_flag & ST_RDONLY \
            or not os.access("/proc/self/fd/%d" % zfd, os.W_OK) \
            or gesperrt(zfd, ""):
        fehler("not_writable", ziel)
    try:
        wurzel = os.open("/proc/self/fd/%d" % zfd, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    except OSError:
        fehler("not_writable", ziel)
    # Untermounts sind schon abgelehnt.  Fremde unlesbare Ordner sieht der
    # Nutzer auch durch die Schicht nicht -- ein eigener, der unlesbar ist,
    # hiesse dagegen: per chmod waehrend des Durchlaufs versteckt.
    durchlaufe(wurzel, ziel, nutzer, 0)


def durchlaufe(dfd, pfad, nutzer, tiefe_jetzt):
    """Ein offener Griff je Ebene -- nicht je wartendem Ordner (Limit 1024)."""
    try:
        if tiefe_jetzt > 256:
            fehler("not_writable", pfad)
        try:
            with os.scandir(dfd) as eintraege:
                namen = [(e.name, e.is_dir(follow_symlinks=False)) for e in eintraege]
        except OSError:
            fehler("not_writable", pfad)
        for name, ordner in namen:
            if gesperrt(dfd, name):
                fehler("not_writable", os.path.join(pfad, name))
            if not ordner:
                continue
            try:
                kind_fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
                                  | os.O_CLOEXEC, dir_fd=dfd)
            except OSError:
                try:
                    eigen = os.stat(name, dir_fd=dfd, follow_symlinks=False).st_uid == nutzer
                except OSError:
                    eigen = True
                if eigen:
                    fehler("not_writable", os.path.join(pfad, name))
                continue
            durchlaufe(kind_fd, os.path.join(pfad, name), nutzer, tiefe_jetzt + 1)
    finally:
        os.close(dfd)


def verschachtelt(ziele):
    for i, a in enumerate(ziele):
        for b in ziele[i + 1:]:
            if a == b or b.startswith(a.rstrip("/") + "/") or a.startswith(b.rstrip("/") + "/"):
                fehler("nested", "%s %s" % (a, b))


def haenge_ein(eintraege, nutzer, gruppe):
    verschachtelt([e["ZIEL"].rstrip("/") or "/" for e in eintraege])
    echte = []
    for e in sorted(eintraege, key=lambda e: -tiefe(e["ZIEL"])):
        haenge_ab(e["ZIEL"], nutzer)
    # Vorab pruefen, was der Nutzer angibt -- das Kind sieht es nur mit
    # seinen Rechten, aber eine klare Meldung ist besser als ein EACCES.
    for e in eintraege:
        for pfad in e["LOWER"] + [e["UPPER"], e["WORK"]]:
            os.close(oeffne(pfad, nutzer))
        if not ARBEIT.search(e["WORK"]):
            fehler("bad_work", e["WORK"])
        zfd = oeffne(e["ZIEL"], nutzer)
        # Erst Untermounts: schreibbar() laeuft durch den ganzen Baum
        unter = untermount(zfd)
        if unter is not None:
            fehler("submounts", unter)
        schreibbar(zfd, e["ZIEL"], nutzer)
        if os.fstatvfs(zfd).f_flag & ST_NOEXEC:
            e["NOEXEC"] = True
        echte.append(echt(zfd).rstrip("/") or "/")
        os.close(zfd)
    # Auch ueber Symlinks duerfen Ziele nicht ineinander liegen
    verschachtelt(echte)
    griffe = baue(eintraege, nutzer, gruppe)
    # Scheitert eine Schicht, nimmt fehler() die schon angehaengten wieder
    # ab (ANGEHAENGT) -- halb eingehaengt hilft keinem
    try:
        for e, mfd, vorher in zip(eintraege, griffe, echte):
            pruefe_schicht(mfd, e.get("NOEXEC"))
            zfd = oeffne(e["ZIEL"], nutzer)
            if (echt(zfd).rstrip("/") or "/") != vorher:
                fehler("moved", e["ZIEL"])
            unter = untermount(zfd)
            if unter is not None:
                fehler("submounts", unter)
            schreibbar(zfd, e["ZIEL"], nutzer)
            if os.fstatvfs(zfd).f_flag & ST_NOEXEC and not e.get("NOEXEC"):
                fehler("moved", e["ZIEL"])
            try:
                sc(SYS_MOVE_MOUNT, mfd, b"", zfd, b"",
                   MOVE_MOUNT_F_EMPTY_PATH | MOVE_MOUNT_T_EMPTY_PATH)
            except OSError as exc:
                fehler("mount_failed", "%s (%s)" % (e["ZIEL"], exc.strerror))
            os.close(zfd)
            ANGEHAENGT.append(mfd)
            print("gemountet: %s" % e["ZIEL"])
    except Exception as exc:  # noqa -- auch Unerwartetes nimmt alles ab
        fehler("mount_failed", str(exc))
    del ANGEHAENGT[:]
    for fd in griffe:
        os.close(fd)


def lies_conf(pfad, nutzer, einhaengen):
    try:
        fd = os.open(pfad, O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC)
    except OSError:
        fehler("no_conf", pfad)
    info = os.fstat(fd)
    if not stat.S_ISREG(info.st_mode):
        fehler("no_conf", pfad)
    if info.st_uid != nutzer:
        fehler("not_owner", pfad)
    with open("/proc/self/fd/%d" % fd, "rb") as datei:
        inhalt = os.fsdecode(datei.read(65536))
    os.close(fd)
    eintraege = []
    for zeile in inhalt.split("\n"):
        if not zeile:
            continue
        if zeile == "MOUNT":
            eintraege.append({"ZIEL": "", "LOWER": [], "UPPER": "", "WORK": ""})
            continue
        key, _, wert = zeile.partition("=")
        if not eintraege or key not in ("ZIEL", "LOWER", "UPPER", "WORK") \
                or not wert.startswith("/"):
            fehler("bad_conf")
        if key == "LOWER":
            eintraege[-1]["LOWER"].append(wert)
        else:
            eintraege[-1][key] = wert
    for e in eintraege:
        # Zum Abhaengen reicht das Ziel (Anvil kennt nach einem Absturz
        # manchmal nur noch das)
        if not e["ZIEL"] or einhaengen and not (e["UPPER"] and e["WORK"] and e["LOWER"]):
            fehler("bad_conf")
    return eintraege


def main():
    if len(sys.argv) != 3:
        fehler("usage")
    if os.getuid() != 0:
        fehler("bad_caller")
    try:
        nutzer = int(os.environ.get("PKEXEC_UID", ""))
    except ValueError:
        fehler("bad_caller")
    # Ignoriertes SIGCHLD (geerbt) gaebe die PID des Kindes sofort frei --
    # dann koennte ordne_zu einen fremden Prozess treffen
    signal.signal(signal.SIGCHLD, signal.SIG_DFL)
    gruppe = werde_nutzer(nutzer)
    os.chdir("/")
    aktion = sys.argv[1]
    eintraege = lies_conf(sys.argv[2], nutzer, aktion == "mount")
    if aktion == "mount":
        haenge_ein(eintraege, nutzer, gruppe)
    elif aktion in ("umount", "purge"):
        # Tiefere Ziele zuerst -- liegt eins im anderen, verdeckt es sonst
        for e in sorted(eintraege, key=lambda e: -tiefe(e["ZIEL"])):
            haenge_ab(e["ZIEL"], nutzer)
    else:
        fehler("usage")


if __name__ == "__main__":
    main()
'''

HELPER = (
    "#!/bin/bash\n"
    f"{VERSION_TAG} {HELPER_VERSION}\n"
    """# Von Anvil erzeugt. Handaenderungen gehen beim naechsten Einrichten verloren.
# Aufruf: <mount|umount|purge> <mount.conf>
#
# Laeuft als root -- nach der Einrichtung sogar ohne Passwort. Der Python-Teil
# legt root sofort ab: Er arbeitet mit den Rechten des Aufrufers, nur das
# Recht zum Einhaengen bleibt. Jede Angabe aus der mount.conf wird geprueft:
# nur Ordner des Aufrufers, keine Systemordner, nur eigene Overlays abhaengen.
set -u
PATH=/usr/sbin:/usr/bin:/sbin:/bin
# pkexec setzt PKEXEC_UID selbst; der Aufrufer kann es nicht vorgeben.
NUTZER="${PKEXEC_UID:-$(id -u)}"
case "$NUTZER" in ''|*[!0-9]*) echo "ANVIL_ERR bad_caller" >&2; exit 1 ;; esac
command -v python3 >/dev/null 2>&1 || { echo "ANVIL_ERR no_python" >&2; exit 1; }
IFS= read -r -d '' PROGRAMM <<'ANVIL_PY'
"""
    + HELPER_PY.lstrip("\n")
    + """ANVIL_PY
exec env -i PATH="$PATH" LC_ALL=C PKEXEC_UID="$NUTZER" python3 -I -S -c "$PROGRAMM" "$@"
"""
)
