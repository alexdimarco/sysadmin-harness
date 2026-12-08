#!/usr/bin/env python3
"""keys-saved.py: which keys on this computer are not yet in the owner's password manager. Never shows a value.

    keys-saved.py status            the keys not in the password manager (exit 1 if any)
    keys-saved.py record <zip>      after the owner says they uploaded <zip>: adds its files to the ledger
    keys-saved.py record-before "<YYYY-MM-DD HH:MM>" "<label>"
          for a bulk upload whose zips are gone: adds every key file last changed before that time

Keys: every file in a secrets/ folder anywhere under $SYSADMIN_KIT (not deleted/, not the secrets/password-manager-*
output folders, not the ledger) and the private SSH keys in ~/.ssh. Paths matching method/keys-left-out.txt (lines
"local:<glob><TAB>reason<TAB>whose word") are left out on purpose, with the reason written down.
A key "waiting" is in a zip still in a secrets/password-manager-* folder, not yet confirmed uploaded.
The ledger, secrets/password-manager-ledger.tsv (0600), holds sha256, path, zip, date per file uploaded. Matching is
by content: a key changed since its upload counts as not saved; the same bytes under two names count once.
`status --hook` prints machine lines for the turn-end hook: "UNPACKED<TAB>path" and "WAITING<TAB>zip<TAB>hours".

Why: a key that exists in one place is one damaged file away from a machine nobody can open. The rule "save every
key the same day, with what it unlocks" was missed in practice until a machine checked it.
"""
import datetime
import fnmatch
import hashlib
import os
import sys
import time
import zipfile
import zlib

ROOT = os.path.expanduser(os.environ.get("SYSADMIN_KIT", "~/sysadmin-kit"))
SSH = os.path.expanduser("~/.ssh")
LEDGER = os.path.join(ROOT, "secrets", "password-manager-ledger.tsv")
LEFT_OUT = os.path.join(ROOT, "method", "keys-left-out.txt")
SSH_NOT_KEYS = ("known_hosts", "config", "authorized_keys", "agent")


def show(path):
    return "~/.ssh/" + os.path.relpath(path, SSH) if path.startswith(SSH + "/") else os.path.relpath(path, ROOT)


def arcname(path):
    rel = os.path.relpath(path, ROOT)
    return path.lstrip("/") if rel.startswith("..") else rel


def left_out():
    pats = []
    try:
        for line in open(LEFT_OUT, encoding="utf-8"):
            if line.startswith("local:"):
                pats.append(line.split("\t", 1)[0][len("local:"):].strip())
    except OSError:
        pass
    return pats


def key_files():
    pats = left_out()
    for d, dirs, files in os.walk(ROOT):
        parts = os.path.relpath(d, ROOT).split(os.sep)
        if parts[0] in ("deleted", ".git") or any(p.startswith("password-manager-") for p in parts):
            dirs[:] = []
            continue
        if "secrets" not in parts:
            continue
        for f in files:
            p = os.path.join(d, f)
            if f == ".DS_Store" or p == LEDGER or os.path.islink(p):
                continue
            if not any(fnmatch.fnmatch(show(p), pat) for pat in pats):
                yield p
    if os.path.isdir(SSH):
        for f in sorted(os.listdir(SSH)):
            p = os.path.join(SSH, f)
            if os.path.isfile(p) and not os.path.islink(p) and not f.endswith(".pub") and not f.startswith(SSH_NOT_KEYS):
                if not any(fnmatch.fnmatch(show(p), pat) for pat in pats):
                    yield p


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def crc(path):
    c = 0
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            c = zlib.crc32(chunk, c)
    return c


def ledger():
    try:
        return {line.split("\t", 1)[0] for line in open(LEDGER, encoding="utf-8") if "\t" in line}
    except OSError:
        return set()


def add(rows):
    os.makedirs(os.path.dirname(LEDGER), mode=0o700, exist_ok=True)
    old = os.umask(0o077)
    with open(LEDGER, "a", encoding="utf-8") as f:
        for r in rows:
            f.write("\t".join(r) + "\n")
    os.umask(old)
    os.chmod(LEDGER, 0o600)


def pending():
    """(zip path, {arcname: (crc, size)}) for each zip still waiting in a secrets/password-manager-* folder."""
    out = []
    top = os.path.join(ROOT, "secrets")
    if not os.path.isdir(top):
        return out
    for d in sorted(os.listdir(top)):
        folder = os.path.join(top, d)
        if d.startswith("password-manager-") and os.path.isdir(folder):
            for f in sorted(os.listdir(folder)):
                if f.endswith(".zip"):
                    z = os.path.join(folder, f)
                    with zipfile.ZipFile(z) as zf:
                        out.append((z, {i.filename: (i.CRC, i.file_size) for i in zf.infolist()}))
    return out


def status(hook):
    saved, waiting, unpacked = ledger(), {}, []
    zips = pending()
    n = 0
    for p in key_files():
        n += 1
        if sha(p) in saved:
            continue
        entry = (crc(p), os.path.getsize(p))
        z = next((z for z, entries in zips if entries.get(arcname(p)) == entry), None)
        if z:
            waiting.setdefault(z, []).append(p)
        else:
            unpacked.append(p)
    if hook:
        for p in unpacked:
            print("UNPACKED\t" + show(p))
        for z in waiting:
            print("WAITING\t%s\t%.1f" % (os.path.relpath(z, ROOT), (time.time() - os.path.getmtime(z)) / 3600))
    else:
        print("%d key files here; %d not in the password manager" % (n, len(unpacked) + sum(map(len, waiting.values()))))
        for z, ps in waiting.items():
            print("  waiting for the owner's upload, in %s: %d" % (os.path.relpath(z, ROOT), len(ps)))
        for p in unpacked:
            print("  in no zip yet: " + show(p))
    return 1 if unpacked or waiting else 0


def record(zpath):
    when = time.strftime("%Y-%m-%d %H:%M")
    rows, bad = [], []
    with zipfile.ZipFile(zpath) as zf:
        for i in zf.infolist():
            src = os.path.join(ROOT, i.filename)
            if not os.path.isfile(src):
                src = "/" + i.filename
            if os.path.isfile(src) and crc(src) == i.CRC:
                rows.append((sha(src), show(src), os.path.basename(zpath), when))
            else:
                bad.append(i.filename)
    add(rows)
    print("recorded %d files of %s as uploaded" % (len(rows), os.path.basename(zpath)))
    for b in bad:
        print("  NOT recorded (source changed or gone since packing): " + b)
    return 1 if bad else 0


def record_before(cutoff, label):
    t = datetime.datetime.strptime(cutoff, "%Y-%m-%d %H:%M").timestamp()
    when = time.strftime("%Y-%m-%d %H:%M")
    rows = [(sha(p), show(p), label, when) for p in key_files() if p.startswith(ROOT + "/") and os.path.getmtime(p) < t]
    add(rows)
    print("recorded %d key files last changed before %s as %s" % (len(rows), cutoff, label))
    return 0


def main():
    a = sys.argv[1:]
    if a[:1] == ["status"]:
        return status("--hook" in a)
    if len(a) == 2 and a[0] == "record":
        return record(os.path.abspath(a[1]))
    if len(a) == 3 and a[0] == "record-before":
        return record_before(a[1], a[2])
    print(__doc__.split("\n\n")[1], file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
