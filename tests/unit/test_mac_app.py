"""The Mac yard app points at the console launcher."""

from pathlib import Path


def test_mac_app_bundle_has_a_launcher():
    root = Path(__file__).resolve().parents[2]
    app = root / "Replicator Yard.app"
    plist = (app / "Contents" / "Info.plist").read_text(encoding="utf-8")
    launcher = app / "Contents" / "MacOS" / "launcher"
    assert "CFBundleExecutable" in plist
    assert "launcher" in plist
    assert "Replicator Yard" in plist
    assert launcher.is_file()
    text = launcher.read_text(encoding="utf-8")
    assert "factory_console.py" in text
    assert "--serve" in text
