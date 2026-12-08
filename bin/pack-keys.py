#!/usr/bin/env python3
"""pack-keys.py: put chosen key files into one zip for the owner's password manager, without showing them.

Usage:
    pack-keys.py <out.zip> <file or folder>...

Put the zip in a new folder $SYSADMIN_KIT/secrets/password-manager-<date>-<what>/ so keys-saved.py sees it waiting.
Each file goes in under its path: below $SYSADMIN_KIT as that relative path, anywhere else as its full path without
the leading "/". A folder adds every file under it. Links are refused. The zip must not exist yet; it is made 0600
and must end up at most LIMIT bytes (set it to your password manager's attachment limit). Every entry's CRC is
checked against its source. Prints names and sizes only, never contents. Exit: 0 good; 1 not; 2 usage.
Put a README.txt beside the keys before packing: what each key unlocks, what uses it, what breaks without it, and
how to put it back or make a new one. A key without its context is half saved.
"""
import os
import sys
import zipfile
import zlib

ROOT = os.path.expanduser(os.environ.get("SYSADMIN_KIT", "~/sysadmin-kit"))
LIMIT = int(os.environ.get("PACK_LIMIT_BYTES", "9000000"))


def die(msg, code=2):
    print(msg, file=sys.stderr)
    sys.exit(code)


def arcname(path):
    rel = os.path.relpath(path, ROOT)
    return path.lstrip("/") if rel.startswith("..") else rel


def crc(path):
    c = 0
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            c = zlib.crc32(chunk, c)
    return c


def main():
    if len(sys.argv) < 3:
        die(__doc__.split("\n\n")[1])
    out = os.path.abspath(sys.argv[1])
    if os.path.exists(out) or not out.endswith(".zip"):
        die("the zip must be new and end in .zip: " + out)
    files = []
    for a in sys.argv[2:]:
        a = os.path.abspath(a)
        if os.path.islink(a):
            die("a link, left out on purpose: " + a)
        if os.path.isdir(a):
            for d, _, fs in os.walk(a):
                files += [os.path.join(d, f) for f in sorted(fs) if f != ".DS_Store"]
        elif os.path.isfile(a):
            files.append(a)
        else:
            die("missing: " + a)
    names = [arcname(f) for f in files]
    if len(set(names)) != len(names):
        die("two files would get the same name in the zip")
    old = os.umask(0o077)
    expected = {}
    with zipfile.ZipFile(out, "x", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for f, n in zip(files, names):
            z.write(f, n)
            expected[n] = crc(f)
    os.umask(old)
    os.chmod(out, 0o600)
    with zipfile.ZipFile(out) as z:
        bad = z.testzip()
        seen = {i.filename: i.CRC for i in z.infolist()}
        for i in z.infolist():
            print("%7d bytes  %s" % (i.file_size, i.filename))
    size = os.path.getsize(out)
    ok = bad is None and seen == expected and size <= LIMIT
    print("%s: %d bytes (%s the limit), %d files, test %s, every CRC equal to its source: %s"
          % (os.path.basename(out), size, "under" if size <= LIMIT else "OVER", len(seen),
             "clean" if bad is None else "FAILED", seen == expected))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
