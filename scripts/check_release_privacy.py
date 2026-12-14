"""Read-only privacy gate for locally built macOS releases (standard library only)."""

import argparse
from collections import Counter
import getpass
import hashlib
import io
import json
import marshal
import os
from pathlib import Path
import re
import stat
import struct
import subprocess
import sys
import unicodedata
from urllib.parse import unquote_to_bytes
import zipfile
import zlib


COOKIE = b"MEI\014\013\012\013\016"
HEADER = struct.Struct("!8sIIII64s")
ENTRY = struct.Struct("!IIIIBc")
# This exact upstream Tk asset has two Inkscape export-filename attributes.
TK_ICON = "f162ed63b30fb300b14ace7723e4473e2b60bdf45dcbb9cbbc56d18869bd361f"
HOME = re.compile(rb"/(?:users|home)/[^/\s\x00\"']+")
SYNC = re.compile(r"(?:^|/)(?:library/cloudstorage|google ?drive|マイドライブ|my drive|"
                  r"dropbox|onedrive|mobile documents|icloud drive)(?![a-z0-9])".encode())
EMAIL = re.compile(rb"(?<![a-z0-9_.+%-])[a-z0-9_.+%-]{1,64}@[a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,63}\b")
# Require a path after the optional authority. A single slash cannot consume
# the start of "//host". Surrogateescape keeps invalid bytes out of the Unicode ranges.
FILE_URL = re.compile(
    r"file:(?://[a-z0-9._~!$&()*+,;=:@%\[\]\-]*/+|/(?!/))"
    r"[a-z0-9._~!$&()*+,;=:@%\-\u0080-\ud7ff\ue000-\U0010ffff]"
)
TOKEN = re.compile(rb"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----|gh[op]_[A-Za-z0-9]{30,}"
                   rb"|github_pat_[A-Za-z0-9_]{40,}|AKIA[A-Z0-9]{16}|xox[baprs]-[\w-]{20,}"
                   rb"|AIza[\w-]{35}")
ESCAPE = re.compile(rb"(?:\\u[\da-fA-F]{4}){1,2}|\\/")
PERCENT = re.compile(rb"(?:%[a-fA-F0-9]{2})+")
DEV = re.compile(rb"(?:^|/)(?:\.git|\.codex|\.claude|tests|sources|[^/]+\.egg-info|"
                 rb"pyvenv\.cfg|(?:\._)?\.ds_store)(?:/|$)")
SECRET_FILE = re.compile(rb"(?:^|/)(?:\.netrc|\.pypirc|\.env[^/]*)(?:/|$)")
# Never interpolate input, exceptions or arbitrary path components into output.
LABELS = {"Contents", "Resources", "Frameworks", "MacOS", "Photo Date Restore.app",
          "Photo Date Restore", "Info.plist", "RECORD", "METADATA", "direct_url.json",
          "base_library.zip", "PYZ.pyz", "__MACOSX", "fileicon.tcl"}
EXCERPTS = {"FILE_URL": "file://<masked>", "HOME_PATH": "/<home>/<masked>",
            "TEMP_PATH": "/var/folders/<masked>", "EMAIL": "<email>", "LOCAL_EMAIL": "<email>",
            "SYNC_PATH": "/<sync-folder>/", "LOGIN_PATH": "/<user>/", "EDITABLE": "<editable-install>"}


def location(parent, index, name):
    parts = [p if p in LABELS else "*" for p in name.split("/") if p]
    return f"{parent}#{index}/" + "/".join(parts)


def variants(data):
    yield from decoded(data)
    # Also handle unaligned UTF-16 strings embedded in executables.
    if b"\x00" in data:
        for match in re.finditer(rb"[ -~]\0(?:[ -~]\0){3,}", data):
            yield from decoded(match[0][::2])
        if data.startswith(b"\xff\xfe") or (data and data[1::2].count(0) > len(data) // 5):
            yield from decoded(data.decode("utf-16le", "replace").encode())


def decoded(data):
    yield data
    for _ in range(2):
        before = data
        if b"\\u" in data or b"\\/" in data:
            data = ESCAPE.sub(lambda m: json.loads(b'"' + m[0] + b'"').encode("utf8", "replace"), data)
        if b"%" in data:
            data = PERCENT.sub(lambda m: unquote_to_bytes(m[0]), data)
        if data == before:
            break
        yield data


def sensitive_terms(args):
    terms = list(args.sensitive)
    if args.sensitive_file:
        terms.extend(Path(args.sensitive_file).read_text(encoding="utf-8-sig").splitlines())
    terms.append(str(Path.home()))
    try:
        email = subprocess.check_output(["git", "config", "user.email"], stderr=subprocess.DEVNULL,
                                        text=True, timeout=5).strip()
    except (OSError, subprocess.SubprocessError, UnicodeError):
        email = ""
    if not email:
        print("INFO git email unavailable")
    terms.append(email)
    return [t.encode().lower().replace(b"\\", b"/") for t in terms if t], getpass.getuser().encode().lower()


def unsafe_link(name, target):
    # Resolve lexically inside the enclosing app (or the ZIP root). Never follow links.
    if target.startswith("/") or re.match(r"^[A-Za-z]:", target):
        return True
    stack = []
    for part in name.split("/")[:-1]:
        if part.lower().endswith(".app"):
            stack.clear()
        elif part and part != ".":
            stack.append(part)
    for part in target.split("/"):
        if part == "..":
            if not stack:
                return True
            stack.pop()
        elif part not in ("", "."):
            stack.append(part)
    return False


def inflate(data):
    stream = zlib.decompressobj()
    result = stream.decompress(data)
    if not stream.eof or stream.unused_data:
        raise ValueError
    return result


def pkg_entries(data):
    # Signed Mach-O executables have more bytes after the cookie.
    pos = data.rfind(COOKIE)
    _, size, offset, length, _, _ = HEADER.unpack_from(data, pos)
    start = pos + HEADER.size - size
    cursor = start + offset
    if start < 0 or not length or cursor + length != pos:
        raise ValueError
    while cursor < pos:
        n, off, stored, original, flag, kind = ENTRY.unpack_from(data, cursor)
        if n <= ENTRY.size or cursor + n > pos or off + stored > offset or flag not in (0, 1):
            raise ValueError
        name = data[cursor + ENTRY.size:cursor + n].rstrip(b"\0").decode()
        payload = data[start + off:start + off + stored]
        if flag:
            payload = inflate(payload)
        if not name or len(payload) != original:
            raise ValueError
        yield name, payload, flag, kind
        cursor += n


def pyz_entries(data):
    offset, = struct.unpack_from("!I", data, 8)
    if not data.startswith(b"PYZ\0") or not 12 <= offset < len(data):
        raise ValueError
    # Only unmarshal the table of contents. Inspect module bytes without loading code.
    source = io.BytesIO(data[offset:])
    toc = marshal.load(source, allow_code=False) if sys.version_info >= (3, 13) else marshal.load(source)
    if source.read(1) or not isinstance(toc, (list, dict, tuple)):
        raise ValueError
    for name, (kind, off, size) in toc.items() if isinstance(toc, dict) else toc:
        if not isinstance(name, str) or kind not in (0, 1, 2, 3) or off < 12 or size < 0 or off + size > offset:
            raise ValueError
        if kind == 3 and size == 0:  # namespace package
            yield name, b"", 0, None
        else:
            yield name, inflate(data[off:off + size]), 1, None


class Scanner:
    def __init__(self, terms, login):
        self.terms = terms
        user = re.escape(login)
        self.login = re.compile(rb"/" + user + rb"(?=[/.\s\x00\"']|$)|\b" + user + rb"/")
        self.counts = Counter()
        self.archives = Counter()
        self.members = self.decompressed = 0
        self.current = ""

    def scan(self, data, rules, *, tk=False, path=False):
        for raw in variants(data):
            lower = raw.lower()
            # Check URL syntax before path normalization turns escapes such as
            # "File:\t" into paths. variants() already decodes JSON slashes.
            if b"file:/" in lower and FILE_URL.search(lower.decode("utf8", "surrogateescape")):
                rules.add("FILE_URL")
            value = lower.replace(b"\\", b"/")
            if b"\xe3\x82\x99" in value:
                value = unicodedata.normalize("NFC", value.decode("utf8", "surrogateescape")).encode(
                    "utf8", "surrogateescape")
            if any(t in value for t in self.terms):
                rules.add("SENSITIVE")
            if b"/" in value and self.login.search(value):
                rules.add("LOGIN_PATH")
            if HOME.search(value):
                rules.add("TK_EXPORT" if tk else "HOME_PATH")
            if b"/var/folders/" in value:
                rules.add("TEMP_PATH")
            if b"/" in value and SYNC.search(value):
                rules.add("SYNC_PATH")
            if b"__editable__" in value or (b"editable" in value and re.search(rb'"editable"\s*:\s*true', value)):
                rules.add("EDITABLE")
            if TOKEN.search(raw):
                rules.add("CREDENTIAL")
            if b"@" in value:
                for match in EMAIL.finditer(value):
                    prefix = value[max(0, match.start() - 512):match.start()]
                    prefix = re.split(rb'[\x00\r\n"<>]', prefix)[-1]
                    local = path or re.search(rb"file://|/(?:users|home|var|tmp)/|(?:^|[\s=])(?:[a-z]:)?/"
                                              rb"|(?:^|\s)[^:\s]+/[^:\s]*$", prefix)
                    sensitive = any(t in match[0] for t in self.terms)
                    rules.add("LOCAL_EMAIL" if local or sensitive else "EMAIL")

    def member(self, name, data, loc, *, link=False, kind=None, extra=b""):
        self.current = loc
        self.members += 1
        rules = set()
        path = name.encode("utf8", "surrogateescape")
        self.scan(path, rules, path=True)
        if extra:
            self.scan(extra, rules)
        own_url = other_url = False
        for v in decoded(path):
            v = v.lower().replace(b"\\", b"/")
            if DEV.search(v):
                rules.add("DEV_FILE")
            if SECRET_FILE.search(v):
                rules.add("CREDENTIAL")
            if v.endswith(b".egg-link"):
                rules.add("EDITABLE")
            if re.search(rb"(?:^|/)(?:__macosx(?:/|$)|\._)", v):
                rules.add("APPLEDOUBLE")
            if re.search(rb"(^|/)photo_date_restore-[^/]+\.dist-info/direct_url\.json$", v):
                own_url = True
            elif v.endswith(b".dist-info/direct_url.json"):
                other_url = True
        tk = name.endswith("/_tk_data/fileicon.tcl") and hashlib.sha256(data).hexdigest() == TK_ICON
        self.scan(data, rules, tk=tk, path=link)
        if link:
            target = os.fsdecode(data).replace("\\", "/")
            if unsafe_link(name, target):
                rules.add("UNSAFE_LINK")
        if own_url:
            rules.add("DIRECT_URL")
        elif other_url:
            local = any(re.search(rb'"url"\s*:\s*"(?:/|[a-z]:[\\/]|[.~][.]*[/\\]|file:)', d.lower())
                        for d in variants(data))
            rules.add("LOCAL_DIRECT_URL" if local or rules & {"FILE_URL", "HOME_PATH", "TEMP_PATH"}
                      else "THIRD_PARTY_URL")
        for rule in sorted(rules):
            level = "WARNING" if rule in {"EMAIL", "APPLEDOUBLE", "TK_EXPORT", "THIRD_PARTY_URL"} else "ERROR"
            self.counts[level, rule] += 1
            print(level, rule, loc, EXCERPTS.get(rule, "<masked>"))
        if link:
            return
        lower = name.lower()
        apple = lower.split("/")[-1].startswith("._")
        is_zip = kind == b"Z" or (not apple and lower.endswith(".zip"))
        if is_zip or data.startswith((b"PK\x03\x04", b"PK\x05\x06")):
            self.archives["ZIP"] += 1
            self.zip(io.BytesIO(data), loc + "!ZIP")
        elif kind == b"z" or (not apple and lower.endswith(".pyz")) or data.startswith(b"PYZ\0"):
            self.embedded(pyz_entries(data), loc, "PYZ")
        elif COOKIE in data:
            self.embedded(pkg_entries(data), loc, "PKG")

    def embedded(self, entries, parent, fmt):
        self.archives[fmt] += 1
        for i, (name, data, compressed, kind) in enumerate(entries, 1):
            self.decompressed += compressed
            self.member(name, data, location(parent + "!" + fmt, i, name), kind=kind)
            self.current = parent

    def zip(self, source, parent):
        with zipfile.ZipFile(source) as z:
            if z.comment:
                self.member("comment", z.comment, parent + "/comment")
            for i, entry in enumerate(z.infolist(), 1):
                name = entry.orig_filename
                self.current = location(parent, i, name)
                self.member(name, z.read(entry), self.current, link=stat.S_ISLNK(entry.external_attr >> 16),
                            extra=entry.comment + entry.extra)
                self.current = parent

    def app(self, root, parent):
        def walk(folder):
            for path in sorted(folder.iterdir()):
                mode = path.lstat().st_mode
                yield path, mode
                if stat.S_ISDIR(mode):
                    yield from walk(path)
        for i, (path, mode) in enumerate(walk(root), 1):
            name = path.relative_to(root).as_posix()
            self.current = location(parent, i, name)
            link = stat.S_ISLNK(mode)
            if link:
                data = os.fsencode(os.readlink(path))
            elif stat.S_ISREG(mode):
                data = path.read_bytes()
            elif stat.S_ISDIR(mode):
                data = b""
                name += "/"
            else:
                raise ValueError
            self.member(name, data, self.current, link=link)

    def run(self, targets):
        failed = False
        for i, path in enumerate(targets, 1):
            self.current = f"target#{i}"
            try:
                if path.suffix.lower() == ".app" and path.is_dir() and not path.is_symlink():
                    self.app(path, self.current + "!APP")
                elif path.suffix.lower() == ".zip" and path.is_file():
                    self.zip(path, self.current + "!ZIP")
                else:
                    raise ValueError
            except Exception:
                failed = True
                print("FAILURE INSPECTION", self.current, "<masked>")
        print(f"inspected {self.members} members, {sum(self.archives.values())} embedded archives "
              f"(ZIP={self.archives['ZIP']} PKG={self.archives['PKG']} PYZ={self.archives['PYZ']}), "
              f"{self.decompressed} decompressed entries")
        for (level, rule), n in sorted(self.counts.items()):
            print(f"total {level} {rule} {n}")
        if failed:
            return 2
        return int(any(level == "ERROR" for level, _ in self.counts))


class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "Invalid arguments. See --help.\n")


def main(argv=None):
    parser = Parser(prog="check_release_privacy.py", description=__doc__, allow_abbrev=False)
    parser.add_argument("--sensitive", action="append", default=[], metavar="TERM")
    parser.add_argument("--sensitive-file", metavar="PATH")
    parser.add_argument("targets", type=Path, nargs="+")
    args = parser.parse_args(argv)
    try:
        return Scanner(*sensitive_terms(args)).run(args.targets)
    except Exception:
        print("FAILURE INSPECTION setup <masked>")
        return 2


if __name__ == "__main__":
    sys.exit(main())
