"""Offline regression for the local manager. Never launches the game or writes real saves."""

from pathlib import Path
from unittest.mock import patch, Mock
import time, sys, os, runpy, tempfile
from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import Qt
import atlas_coop as c, atlas_win
from atlas_live import Run
from atlas_tide import tide

r = Run()
assert not r.toggle_pause(4)
r.setday(0, 10, "横幅")
for n in range(20):
    t = 278.9 + 30.25 * n
    assert r.toggle_pause(t)
    assert tide(r, t + 28).remaining == 2 and tide(r, t + 28).paused
    r.toggle_pause(t + 30.25)
    assert not tide(r, t + 30.25).paused
assert r.elapsed(10 + 270 + 20 * 30.25) == 270 and tide(r, 885).phase == 1
r.toggle_pause(885)
r.calibrate(-25, 995)
assert r.elapsed(996) == 245
r.setday(1, 1100, "横幅")
assert r.pause_at is None and tide(r, 1100).remaining == 270
print("20 fractional pauses, calibration and day switch OK")
app = QApplication([])
api = runpy.run_path(str(Path(__file__).with_name("atlas.pyw")))
app.setStyle("Fusion")
app.setStyleSheet(api["STYLE"])
scope = api["Panel"].tick.__globals__
scope["foreground"] = lambda: None
atlas_win.foreground = lambda: None
atlas_win.Keys.register = lambda self, keys: []
w = api["Panel"](app, True)
w.scan.suspend.set()


def wait():
    end = time.monotonic() + 5
    while time.monotonic() < end and w.coop.job:
        app.processEvents()
        time.sleep(0.01)
    assert not w.coop.job


try:
    assert {s.split("+")[-1] for s in w.keys.values()}.isdisjoint({"F2", "F3", "F4"})
    assert {s.split("+")[-1] for s in api["CHOICES"]}.isdisjoint({"F2", "F3", "F4"})
    assert len(set(w.keys.values())) == len(w.keys) == len(api["ACTIONS"])
    assert w.keys["voice"] == "Ctrl+F7" and w.keys["wallet"] == "Ctrl+F9"
    print("Migrated", w.keys)
    w.coop.check()
    print("Read-only observed mode", w.coop.mode)
    w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    w.resize(1200, 920)
    w.show()
    w.coop.mode = "无缝联机"
    now = time.monotonic()
    w.run.setday(0, now - 245, "横幅")
    u = Mock()
    held = set()
    u.GetAsyncKeyState.side_effect = lambda k: 0x8000 if k in held else 0
    with patch.dict(scope, u=u, foreground=lambda: True):
        held.update([0x73, 0x12])
        w.follow_pause()
        held.clear()
        w.follow_pause()
        assert w.run.pause_at is None
        held.add(0x73)
        with patch.dict(scope, foreground=lambda: False):
            w.follow_pause()
        w.follow_pause()
        assert w.run.pause_at is None
        held.clear()
        w.follow_pause()
        held.add(0x73)
        for _ in range(5):
            w.follow_pause()
        assert w.run.pause_at is not None and "已暂停" in w.tide_label.text()
        before = tide(w.run, time.monotonic() + 299)
        with patch.object(w.cues, "poll") as poll:
            w.tick()
            assert not poll.called
        assert before.remaining == 25
        app.processEvents()
        assert w.tide_label.width() >= w.tide_label.sizeHint().width(), (
            w.tide_label.width(),
            w.tide_label.sizeHint().width(),
        )
        if len(sys.argv) > 1:
            w.grab().scaledToWidth(
                1050, Qt.TransformationMode.SmoothTransformation
            ).save(str(Path(sys.argv[1]) / "panel-paused.png"))
        held.clear()
        w.follow_pause()
        held.add(0x73)
        w.follow_pause()
        assert w.run.pause_at is None
        for mode in ["官方版", "游戏运行中 · 待确认", "未启动"]:
            w.coop.mode = mode
            w.follow_pause()
            assert w.run.pause_at is None
        w.action("sync")
        assert w.run.pause_at is not None
        w.action("sync")
        assert w.run.pause_at is None
    print("Host edge, hold, modifiers, other apps, guest controls and speech OK")
    w.coop.check()
    dlg = c.Manager(w.coop)
    dlg.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    dlg.show()
    if len(sys.argv) > 1:
        dlg.grab().scaledToWidth(670, Qt.TransformationMode.SmoothTransformation).save(
            str(Path(sys.argv[1]) / "manager.png")
        )
    assert dlg.coop.isEnabled() == (not w.coop.active and w.coop.store.ready() and dlg.raw is not None)
    dlg.close()
    with (
        tempfile.TemporaryDirectory() as tmp,
        patch.object(c, "process_start", return_value=None),
    ):
        p = Path(tmp)
        store = c.Store(p / "Game", p / "saves", p / "backup")
        w.coop.store = store
        w.coop.check()
        store.ini.parent.mkdir(parents=True)
        for file in (
            store.launcher,
            store.game / "nightreign.exe",
            store.game / "SeamlessCoop/nrsc.dll",
        ):
            file.touch()
        raw = b"[SCALING]\r\nhealth_scaling = 80\r\ndamage_scaling = 100 ; keep\r\nposture_scaling = 100\r\n[SAVE]\r\nsave_file_extension = co2\r\nextra = 1\r\n"
        store.ini.write_bytes(raw)
        assert store.settings()[1] == (80, 100, 100)
        dlg = c.Manager(w.coop)
        w.coop.dialog = dlg
        dlg.presets["休闲"].click()
        assert dlg.values() == (60, 80, 80) and dlg.write()
        assert (
            b"80 ; keep\r\n" in store.ini.read_bytes()
            and b"extra = 1" in store.ini.read_bytes()
        )
        assert next(store.backups.glob("设置/*")).read_bytes() == raw
        dlg.sliders[0].setValue(75)
        assert dlg.values() == (75, 80, 80)
        dlg.reset.click()
        dlg.close()
        w.coop.dialog = None
        try:
            store.update(raw, (1, 1, 1))
            assert False
        except ValueError:
            pass
        store.ini.write_bytes(raw.replace(b"co2", b"sl2"))
        try:
            store.settings()
            assert False
        except ValueError:
            pass
        store.ini.write_bytes(raw)
        saves = store.saves / "123"
        saves.mkdir(parents=True)
        (saves / "NR0000.sl2").write_bytes(b"original")
        stamp = time.time() + 3
        assert store.mode(stamp).endswith("待确认")
        coop = saves / "NR0000.co2"
        coop.write_bytes(b"coop")
        os.utime(coop, (stamp + 1, stamp + 1))
        assert store.mode(stamp) == "无缝联机"
        with patch.object(c.subprocess, "Popen") as call:
            w.coop.start("coop")
            wait()
            call.assert_called_once()
            assert call.call_args.args[0] == [str(store.launcher)]
            store.launch(False)
            assert call.call_args.args[0][-1] == "2622380"
        a = store.backup()
        assert (
            a == store.backup() and (a / "123/NR0000.sl2").read_bytes() == b"original"
        )
        coop.write_bytes(b"changed")
        assert a != store.backup()
        with patch.object(c, "process_start", return_value=stamp):
            for fn in (store.backup, lambda: store.launch(True)):
                try:
                    fn()
                    assert False
                except RuntimeError:
                    pass
        print(
            "Configuration, external changes, separate saves, backup, simulated launches and duplicate launch prevention OK"
        )
finally:
    w.stop()
