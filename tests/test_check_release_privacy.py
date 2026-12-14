"""Synthetic release archives only. Never include real account details here."""

import io
import marshal
from pathlib import Path
import runpy
import stat
import struct
import subprocess
import sys
from unittest.mock import Mock
import zipfile
import zlib

import pytest

from scripts import check_release_privacy as check


DIRECT = "Contents/Resources/photo_date_restore-1.0.dist-info/direct_url.json"
OTHER = "other-1.dist-info/direct_url.json"
PERSON = "exampleuser"
MAIL = "someone@example.com"


@pytest.fixture(autouse=True)
def identity(monkeypatch):
    monkeypatch.setattr(check.getpass, "getuser", lambda: PERSON)
    monkeypatch.setattr(Path, "home", lambda: Path("/custom/homebase"))
    monkeypatch.setattr(subprocess, "check_output", lambda *a, **kw: MAIL + "\n")


def archive(files):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files:
            z.writestr(name, data)
    return buffer.getvalue()


def run(capsys, code, *args):
    result = check.main([str(a) for a in args])
    captured = capsys.readouterr()
    output = captured.out + captured.err
    for value in (PERSON, MAIL, "example.com", "someone", "hide-me", "secret-folder",
                  "custom/homebase", "ghp_", "マイドライブ"):
        assert value not in output.lower()
    assert result == code, output
    return output


def pkg(data, kind=b"x"):
    packed = zlib.compress(data)
    toc = struct.pack("!IIIIBc", 32, 0, len(packed), len(data), 1, kind) + b"member".ljust(14, b"\0")
    cookie = struct.pack("!8sIIII64s", b"MEI\014\013\012\013\016", len(packed) + len(toc) + 88,
                         len(packed), len(toc), 314, b"libpython")
    return b"bootloader" + packed + toc + cookie + b"signature"


def pyz(data):
    packed = zlib.compress(data)
    return (b"PYZ\0abcd" + struct.pack("!I", 12 + len(packed)) + packed +
            marshal.dumps([("exampleuser", (0, 12, len(packed)))]))


@pytest.mark.parametrize("name, data, rules", [
    ("log", b"/Users/exampleuser/secret-folder", ["HOME_PATH", "LOGIN_PATH"]),
    ("log", b"/home/another/private", ["HOME_PATH"]),
    ("log", b"someone%40example.com", ["LOCAL_EMAIL", "SENSITIVE"]),
    ("log", b"/opt/author%40example.com/x", ["LOCAL_EMAIL"]),
    ("log", b"/private/var/folders/x", ["TEMP_PATH"]),
    ("log", b"GoogleDrive-author@example.com/path", ["SYNC_PATH"]),
    ("log", rb"\u002fUsers\/exampleuser\/file", ["HOME_PATH"]),
    ("log", "file:///tmp/secret-folder".encode("utf-16le"), ["FILE_URL"]),
    ("log", b"%2F%E3%83%9E%E3%82%A4%E3%83%89%E3%83%A9%E3%82%A4%E3%83%96%2F", ["SYNC_PATH"]),
    ("log", b"Library/CloudStorage/GoogleDrive-someone%40example.com/x", ["SYNC_PATH", "LOCAL_EMAIL"]),
    ("log", b"/custom/homebase", ["SENSITIVE"]),
    (DIRECT, b'{"dir_info":{"editable": true},"url":"file:///Users/exampleuser/a"}',
     ["EDITABLE", "DIRECT_URL", "FILE_URL"]),
    (DIRECT, b'{"dir_info":{},"url":"file:///private/var/folders/secret-folder"}',
     ["DIRECT_URL", "TEMP_PATH", "FILE_URL"]),
    (DIRECT, b"{}", ["DIRECT_URL"]),
    (OTHER, b'{"url":"/opt/package"}', ["LOCAL_DIRECT_URL"]),
    ("__editable___exampleuser_finder.py", b"", ["EDITABLE"]),
    ("exampleuser.egg-link", b"", ["EDITABLE"]),
    ("exampleuser/.env.local", b"", ["CREDENTIAL"]),
    ("tests/secret-folder", b"", ["DEV_FILE"]),
    ("__MACOSX/._x", b"ghp_" + b"A" * 36, ["CREDENTIAL"]),
    ("lib", b"-----BEGIN OPENSSH PRIVATE KEY-----", ["CREDENTIAL"]),
    ("lib", b"AKIA" + b"X" * 16, ["CREDENTIAL"]),
    ("lib", b"gho_" + b"x" * 36, ["CREDENTIAL"]),
    ("lib", b"github_pat_" + b"X" * 82, ["CREDENTIAL"]),
    ("lib", b"xoxb-" + b"1" * 35, ["CREDENTIAL"]),
    ("lib", b"AIza" + b"x" * 35, ["CREDENTIAL"]),
    ("exe", pkg(b"file:///tmp/secret-folder"), ["FILE_URL"]),
])
def test_findings(tmp_path, capsys, name, data, rules):
    path = tmp_path / "exampleuser.zip"
    path.write_bytes(archive([(name, data)]))
    before = path.read_bytes(), path.stat().st_mtime_ns
    out = run(capsys, 1, path)
    for rule in rules:
        assert f"ERROR {rule} target#1!ZIP#1" in out
    assert (path.read_bytes(), path.stat().st_mtime_ns) == before


@pytest.mark.parametrize("data", [
    b"file:/Users/exampleuser/a",
    b"file:///Users/exampleuser/My%20Drive%EF%BC%88someone%40example.com%EF%BC%89/a",
    rb"file:\/\/\/Users\/exampleuser\/a",
    b"file%3A%2F%2F%2Ftmp%2Fa",
    b"file://localhost/a",
    b"file://host.example/share",
    b"FILE:///%20",
    b"file:///.",
    "file:///é".encode(),
    "file:///写真".encode(),
    "file:///📷".encode(),
])
def test_file_url_reference(tmp_path, capsys, data):
    path = tmp_path / "reference.zip"
    path.write_bytes(archive([("log", data)]))
    assert "total ERROR FILE_URL 1" in run(capsys, 1, path)


@pytest.mark.parametrize("data", [
    b"file:/", b"file://", b"file://host", b"file://host/", b"file:///",
    b"file://\0", b"file://" + marshal.dumps(()), rb"File:\t",
    b"file:// scheme is supported", b"file:/// path to posix file",
    b"file:///\0", b"file:///\t", b'file:///"', b"file:///'", b"file:///<", b"file:///>",
    b"file:///\x80", b"file:///\xe3\x81", b"file:///\xc0\xaf", b"file:///\xed\xa0\x80",
    b"file:///\xf4\x90\x80\x80",
])
def test_file_url_without_path(tmp_path, capsys, data):
    path = tmp_path / "constant.zip"
    path.write_bytes(archive([("log", data)]))
    assert "FILE_URL" not in run(capsys, 0, path)


def test_clean_and_warning_only(tmp_path, capsys):
    app = tmp_path / "clean.app"
    app.mkdir()
    (app / "Info.plist").write_text("Exampleuser (c) MIT / License")
    (app / "link").symlink_to("Info.plist")
    path = tmp_path / "clean.zip"
    path.write_bytes(archive([("Info.plist", b"public")]))
    assert "WARNING" not in run(capsys, 0, app, path)
    path.write_bytes(archive([("METADATA", b"Author: Third Party <author@example.com>"),
                              ("example", b"    # http://user:author@example.com/path"),
                              (OTHER, b'{"url":"https://example.org/pkg"}'),
                              ("__MACOSX/._icon", b"attribute")]))
    out = run(capsys, 0, path)
    for rule in ("EMAIL", "THIRD_PARTY_URL", "APPLEDOUBLE"):
        assert f"WARNING {rule}" in out


def test_terms_and_missing_git(tmp_path, monkeypatch, capsys):
    def unavailable(*a, **kw):
        raise FileNotFoundError("exampleuser")

    monkeypatch.setattr(subprocess, "check_output", unavailable)
    terms = tmp_path / "terms"
    terms.write_text("secret-folder\n")
    path = tmp_path / "test.zip"
    path.write_bytes(archive([("secret-folder", b""), ("a", b"hide-me"), ("b", b"second")]))
    out = run(capsys, 1, "--sensitive", "hide-me", "--sensitive", "second",
              "--sensitive-file", terms, path)
    assert "INFO" in out and "total ERROR SENSITIVE 3" in out


def test_nested_code(tmp_path, capsys):
    module = marshal.dumps(compile("pass", "/Users/exampleuser/fake.py", "exec"))
    path = tmp_path / "test.zip"
    path.write_bytes(archive([("exe", pkg(pyz(module), b"z")),
                              ("base_library.zip", archive([("code.pyc", module)]))]))
    out = run(capsys, 1, path)
    assert "!PKG#1/*!PYZ#1" in out and "base_library.zip!ZIP#1" in out
    assert "ZIP=1 PKG=1 PYZ=1" in out and "2 decompressed entries" in out


@pytest.mark.parametrize("data", [
    None, b"not zip", archive([("broken.zip", b"bad")]),
    archive([("exe", b"MEI\014\013\012\013\016bad")]),
    archive([("exe", pkg(b"invalid", b"z"))]),
    archive([("exe", pkg(b"test").replace(b"bootloaderx", b"bootloader!"))]),
    archive([("broken.pyz", b"PYZ\0abc")]),
])
def test_incomplete_inspection_wins(tmp_path, capsys, data):
    path = tmp_path / "exampleuser.zip"
    if data is not None:
        path.write_bytes(data)
    assert "FAILURE INSPECTION" in run(capsys, 2, path)
    bad = tmp_path / "other.zip"
    bad.write_bytes(archive([(DIRECT, b"{}")]))
    assert "ERROR DIRECT_URL" in run(capsys, 2, path, bad)


def test_unexpected_exception_is_masked(tmp_path, monkeypatch, capsys):
    def fail(*args):
        raise RuntimeError("exampleuser someone@example.com")

    path = tmp_path / "test.zip"
    path.write_bytes(archive([("a", b"")]))
    monkeypatch.setattr(check.Scanner, "zip", fail)
    assert "FAILURE INSPECTION" in run(capsys, 2, path)


def test_symlinks_and_app_unchanged(tmp_path, capsys):
    app = tmp_path / "test.app"
    app.mkdir()
    file = app / "regular"
    file.write_bytes(b"hello")
    link = app / "link"
    link.symlink_to("/Users/exampleuser/secret-folder")
    before = file.read_bytes(), file.stat().st_mtime_ns, link.lstat().st_mtime_ns
    out = run(capsys, 1, app)
    assert "ERROR UNSAFE_LINK" in out and "ERROR HOME_PATH" in out
    assert (file.read_bytes(), file.stat().st_mtime_ns, link.lstat().st_mtime_ns) == before
    info = zipfile.ZipInfo("test.app/Contents/link")
    info.external_attr = (stat.S_IFLNK | 0o777) << 16
    path = tmp_path / "link.zip"
    path.write_bytes(archive([(info, b"../../secret-folder")]))
    assert "ERROR UNSAFE_LINK" in run(capsys, 1, path)


def test_spec_filters_combined_analysis_data(monkeypatch):
    spec = Path(__file__).resolve().parents[1] / "packaging/photo-date-restore-gui.spec"
    hooks = Mock()
    monkeypatch.setitem(sys.modules, "PyInstaller.utils.hooks", hooks)
    monkeypatch.setattr("importlib.metadata.version", lambda name: "1.0")
    keep = [
        ("example-1.dist-info/METADATA", "direct_url.json", "DATA"),
        ("example-1.dist-info/licenses/LICENSE", "license", "DATA"),
        ("assets/direct_url.json", "asset", "DATA"),
    ]
    analysis = Mock(datas=keep + [
        ("example-1.dist-info/direct_url.json", "explicit", "DATA"),
        ("lib/other-2.dist-info/direct_url.json", "automatic", "DATA"),
    ])
    collect = Mock()
    runpy.run_path(str(spec), init_globals={
        "SPECPATH": str(spec.parent), "Analysis": Mock(return_value=analysis),
        "PYZ": Mock(), "EXE": Mock(), "COLLECT": collect, "BUNDLE": Mock(),
    })
    assert collect.call_args.args[3] == keep
