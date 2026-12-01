import json

from crosshair_overlay.model import Crosshair, Layer
from crosshair_overlay.settings import AppSettings, SettingsStore


def test_settings_save_and_load(tmp_path):
    store = SettingsStore(tmp_path)
    s = AppSettings()
    s.crosshair = Crosshair(name="Mine", layers=[Layer("dot", params={"size": 5})])
    s.user_presets.append(s.crosshair.copy())
    s.overlay.offset_x = 7
    s.dynamic.enabled = True
    s.hotkeys.toggle = "<f8>"
    store.save(s)
    loaded = store.load()
    assert loaded.to_dict() == s.to_dict()


def test_missing_file_gives_defaults(tmp_path):
    s = SettingsStore(tmp_path / "nope").load()
    assert s.crosshair.layers


def test_corrupt_file_is_backed_up(tmp_path):
    store = SettingsStore(tmp_path)
    store.path.write_text("{ not json", encoding="utf-8")
    s = store.load()
    assert s.crosshair.layers
    assert (tmp_path / "settings.broken.json").exists()


def test_unknown_and_bad_fields_ignored(tmp_path):
    store = SettingsStore(tmp_path)
    store.path.write_text(json.dumps({
        "overlay": {"offset_x": "abc", "offset_y": 3, "future": True},
        "hotkeys": {"toggle": "<f9>"},
    }), encoding="utf-8")
    s = store.load()
    assert s.overlay.offset_x == 0
    assert s.overlay.offset_y == 3
    assert s.hotkeys.toggle == "<f9>"
