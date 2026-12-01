"""Application controller and entry point."""

from __future__ import annotations

import argparse
import signal
import sys
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtGui import QAction, QActionGroup, QIcon, QPixmap
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from . import __version__
from .camera import MODE_LABELS, MODES, CameraModeController
from .dynamic import InputHooks, SpreadController
from .macros import AimReleaseScroller
from .model import Crosshair
from .overlay import OverlayWindow
from .presets import builtin_presets
from .render import render_icon_image
from .settings import APP_NAME, AppSettings, SettingsStore

INSTANCE_KEY = f"{APP_NAME}-single-instance"
NUDGES = {"nudge_left": (-1, 0), "nudge_right": (1, 0), "nudge_up": (0, -1), "nudge_down": (0, 1)}


class Controller(QObject):
    """Owns the settings and wires the overlay, editor, tray and hotkeys."""

    crosshair_replaced = Signal()
    visibility_changed = Signal(bool)
    presets_changed = Signal()
    status = Signal(str)
    offsets_changed = Signal()  # overlay / camera offsets changed outside the editor

    def __init__(self, store: SettingsStore, settings: AppSettings, enable_hooks: bool = True):
        super().__init__()
        self.store = store
        self.settings = settings
        self._builtins = builtin_presets()
        self._enable_hooks = enable_hooks
        self._quitting = False
        self.tray: QSystemTrayIcon | None = None

        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(500)
        self._save_timer.timeout.connect(self.save_now)

        self._tray_icon_timer = QTimer(self)
        self._tray_icon_timer.setSingleShot(True)
        self._tray_icon_timer.setInterval(300)
        self._tray_icon_timer.timeout.connect(self._update_tray_icon)

        self.overlay = OverlayWindow()
        self.spread = SpreadController(self)
        self.spread.configure(settings.dynamic)
        self.spread.spread_changed.connect(self.overlay.set_spread)
        self.spread.aiming_changed.connect(self.overlay.set_suppressed)

        self.hooks = InputHooks(self)
        self.hooks.hotkey.connect(self._on_hotkey)
        self.hooks.firing.connect(self.spread.set_firing)
        self.hooks.moving.connect(self.spread.set_moving)
        self.hooks.aiming.connect(self.spread.set_aiming)

        self.camera = CameraModeController(self)
        self.camera.offset_changed.connect(self.overlay.set_mode_offset)
        self.camera.mode_changed.connect(self._camera_mode_changed)
        self.camera.configure(settings.camera, reset_mode=True)
        self.hooks.game_input.connect(self.camera.on_trigger)
        self.hooks.aiming.connect(self.camera.set_aiming)

        self.aim_scroll = AimReleaseScroller(self)
        self.aim_scroll.configure(settings.aim_scroll)
        self.hooks.aiming.connect(self.aim_scroll.on_right_button)
        self._configure_hooks()

        self._apply_overlay()

        from .editor import EditorWindow  # local import keeps start-up lean

        self.editor = EditorWindow(self)
        self._setup_tray()

    # -- presets ------------------------------------------------------------

    def preset_names(self) -> list[tuple[str, bool]]:
        return [(p.name, True) for p in self._builtins] + [
            (p.name, False) for p in self.settings.user_presets
        ]

    def is_builtin_name(self, name: str) -> bool:
        return any(p.name == name for p in self._builtins)

    def has_user_preset(self, name: str) -> bool:
        return any(p.name == name for p in self.settings.user_presets)

    def has_preset(self, name: str) -> bool:
        return self.is_builtin_name(name) or self.has_user_preset(name)

    def _find_preset(self, name: str) -> Crosshair | None:
        for p in self.settings.user_presets:
            if p.name == name:
                return p
        for p in self._builtins:
            if p.name == name:
                return p
        return None

    def load_preset(self, name: str) -> None:
        p = self._find_preset(name)
        if p is not None:
            self.set_crosshair(p.copy())
            self.status.emit(f"Loaded “{name}”")

    def cycle_preset(self, delta: int) -> None:
        names = [n for n, _ in self.preset_names()]
        if not names:
            return
        try:
            i = names.index(self.settings.crosshair.name)
        except ValueError:
            i = -1 if delta > 0 else 0
        self.load_preset(names[(i + delta) % len(names)])

    def save_user_preset(self, xh: Crosshair) -> None:
        presets = self.settings.user_presets
        for i, p in enumerate(presets):
            if p.name == xh.name:
                presets[i] = xh
                break
        else:
            presets.append(xh)
        self.presets_changed.emit()
        self._rebuild_tray_menu()
        self.schedule_save()

    def delete_user_preset(self, name: str) -> None:
        self.settings.user_presets = [p for p in self.settings.user_presets if p.name != name]
        self.presets_changed.emit()
        self._rebuild_tray_menu()
        self.schedule_save()

    def set_crosshair(self, xh: Crosshair) -> None:
        self.settings.crosshair = xh
        self._apply_overlay()
        self.crosshair_replaced.emit()
        self._tray_icon_timer.start()
        self._rebuild_tray_menu()
        self.schedule_save()

    def crosshair_edited(self) -> None:
        """The editor changed the current crosshair in place."""
        self._apply_overlay()
        self._tray_icon_timer.start()
        self.schedule_save()

    # -- overlay / dynamic / hotkeys -----------------------------------------

    def _apply_overlay(self) -> None:
        self.overlay.configure(self.settings.crosshair, self.settings.overlay,
                               self.spread.max_spread())

    def overlay_settings_changed(self) -> None:
        self._apply_overlay()
        self.schedule_save()

    def dynamic_settings_changed(self) -> None:
        self.spread.configure(self.settings.dynamic)
        self._configure_hooks()
        self._apply_overlay()
        self.schedule_save()

    def hotkeys_changed(self) -> None:
        self._configure_hooks()
        self.schedule_save()

    def camera_settings_changed(self) -> None:
        self.camera.configure(self.settings.camera)
        self._configure_hooks()
        self._rebuild_tray_menu()
        self.schedule_save()

    def _camera_mode_changed(self, mode: str) -> None:
        if self.settings.camera.enabled:
            self.status.emit(f"Camera: {MODE_LABELS[mode]}")
        self._rebuild_tray_menu()
        self.schedule_save()  # remembers the mode for next time

    def set_camera_mode(self, mode: str) -> None:
        self.camera.set_mode(mode)

    def nudge(self, dx: int, dy: int) -> None:
        """Move the crosshair 1 px. In a third-person mode this calibrates
        that mode's aim point; otherwise it moves the whole overlay."""
        if self.camera.nudge(dx, dy):
            x, y = self.camera.offset()
            self.status.emit(f"{MODE_LABELS[self.camera.effective_mode]} aim point: "
                             f"{x:+d}, {y:+d} px from the centre")
        else:
            o = self.settings.overlay
            o.offset_x += dx
            o.offset_y += dy
            self._apply_overlay()
            self.status.emit(f"Crosshair position: {o.offset_x:+d}, {o.offset_y:+d} px")
        self.offsets_changed.emit()
        self.schedule_save()

    def aim_scroll_settings_changed(self) -> None:
        self.aim_scroll.configure(self.settings.aim_scroll)
        self._configure_hooks()
        self._rebuild_tray_menu()
        self.schedule_save()

    def set_aim_scroll_enabled(self, on: bool) -> None:
        self.settings.aim_scroll.enabled = bool(on)
        self.aim_scroll_settings_changed()
        self.offsets_changed.emit()  # refresh the editor
        self.status.emit("Scroll after aiming: " + ("ON" if on else "OFF"))

    def _configure_hooks(self) -> None:
        if not self._enable_hooks:
            self.hooks.stop()
            return
        cam = self.settings.camera
        self.hooks.configure(self.settings.hotkeys, self.settings.dynamic,
                             triggers=self.camera.triggers(),
                             need_aim=(cam.enabled and cam.aim_first_person)
                             or self.settings.aim_scroll.enabled)

    def set_visible(self, visible: bool) -> None:
        visible = bool(visible)
        if self.settings.overlay.visible == visible:
            self.visibility_changed.emit(visible)
            return
        self.settings.overlay.visible = visible
        self._apply_overlay()
        self.visibility_changed.emit(visible)
        if self.tray is not None:
            self._toggle_action.setChecked(visible)
        self.schedule_save()

    def toggle_visible(self) -> None:
        self.set_visible(not self.settings.overlay.visible)

    def _on_hotkey(self, action: str) -> None:
        if action == "toggle":
            self.toggle_visible()
        elif action == "next_preset":
            self.cycle_preset(+1)
        elif action == "prev_preset":
            self.cycle_preset(-1)
        elif action == "editor":
            self.show_editor()
        elif action == "camera_cycle":
            self.camera.cycle()
        elif action in NUDGES:
            self.nudge(*NUDGES[action])
        elif action == "aim_scroll_toggle":
            self.set_aim_scroll_enabled(not self.settings.aim_scroll.enabled)

    # -- persistence ------------------------------------------------------------

    def schedule_save(self) -> None:
        self._save_timer.start()

    def save_now(self) -> None:
        self._save_timer.stop()
        try:
            self.store.save(self.settings)
        except OSError as exc:
            self.status.emit(f"Could not save settings: {exc}")

    # -- windows / tray -----------------------------------------------------------

    def show_editor(self) -> None:
        self.editor.showNormal()
        self.editor.raise_()
        self.editor.activateWindow()

    def editor_closing(self) -> bool:
        """Return True to hide the editor to the tray instead of quitting."""
        if self._quitting or self.tray is None:
            self.quit()
            return False
        if not self.settings.first_close_hint_shown:
            self.settings.first_close_hint_shown = True
            self.tray.showMessage(
                "Crosshair still running",
                "The crosshair keeps running here. Right-click this icon for options or to quit.",
                QSystemTrayIcon.MessageIcon.Information, 4000)
            self.schedule_save()
        return True

    def _setup_tray(self) -> None:
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.tray = QSystemTrayIcon(self)
        self.tray.setToolTip("Dynamic Crosshair Overlay")
        self.tray.activated.connect(self._tray_activated)
        self._tray_menu = QMenu()
        self._toggle_action = QAction("Show crosshair", self)  # survives menu.clear()
        self._toggle_action.setCheckable(True)
        self._toggle_action.setChecked(self.settings.overlay.visible)
        self._toggle_action.toggled.connect(self.set_visible)
        self._rebuild_tray_menu()
        self.tray.setContextMenu(self._tray_menu)
        self._update_tray_icon()
        self.tray.show()

    def _rebuild_tray_menu(self) -> None:
        if self.tray is None:
            return
        m = self._tray_menu
        m.clear()
        m.addAction("Open editor", self.show_editor)
        m.addAction(self._toggle_action)
        presets = m.addMenu("Presets")
        group = QActionGroup(presets)
        current = self.settings.crosshair.name
        for i, (name, builtin) in enumerate(self.preset_names()):
            if i == len(self._builtins) and not builtin:
                presets.addSeparator()
            a = presets.addAction(name if builtin else f"★ {name}")
            a.setCheckable(True)
            a.setChecked(name == current)
            group.addAction(a)
            a.triggered.connect(lambda _=False, n=name: self.load_preset(n))
        if self.settings.camera.enabled:
            cam = m.addMenu("Camera mode")
            cam_group = QActionGroup(cam)
            for mode in MODES:
                a = cam.addAction(MODE_LABELS[mode])
                a.setCheckable(True)
                a.setChecked(mode == self.camera.mode)
                cam_group.addAction(a)
                a.triggered.connect(lambda _=False, md=mode: self.set_camera_mode(md))
        scroll_action = m.addAction("Scroll after aiming")
        scroll_action.setCheckable(True)
        scroll_action.setChecked(self.settings.aim_scroll.enabled)
        scroll_action.triggered.connect(self.set_aim_scroll_enabled)
        m.addSeparator()
        m.addAction("Quit", self.quit)

    def _update_tray_icon(self) -> None:
        if self.tray is None:
            return
        icon = QIcon(QPixmap.fromImage(render_icon_image(self.settings.crosshair, 64)))
        self.tray.setIcon(icon)

    def _tray_activated(self, reason) -> None:
        if reason in (QSystemTrayIcon.ActivationReason.Trigger,
                      QSystemTrayIcon.ActivationReason.DoubleClick):
            self.show_editor()

    def quit(self) -> None:
        if self._quitting:
            return
        self._quitting = True
        self.hooks.stop()
        self.save_now()
        if self.tray is not None:
            self.tray.hide()
        self.overlay.close()
        QApplication.instance().quit()


# --------------------------------------------------------------------------
# Single instance: a second launch just opens the editor of the first one.
# --------------------------------------------------------------------------


def _notify_running_instance() -> bool:
    sock = QLocalSocket()
    sock.connectToServer(INSTANCE_KEY)
    if sock.waitForConnected(300):
        sock.write(b"show")
        sock.flush()
        sock.waitForBytesWritten(300)
        sock.disconnectFromServer()
        return True
    return False


def _start_instance_server(ctl: Controller) -> QLocalServer:
    server = QLocalServer(ctl)
    QLocalServer.removeServer(INSTANCE_KEY)  # clean up after a crash
    server.listen(INSTANCE_KEY)

    def on_connection() -> None:
        conn = server.nextPendingConnection()
        if conn is not None:
            conn.readyRead.connect(lambda: (conn.readAll(), ctl.show_editor()))
            conn.disconnected.connect(conn.deleteLater)

    server.newConnection.connect(on_connection)
    return server


def parse_args(argv: list[str]) -> argparse.Namespace:
    ap = argparse.ArgumentParser(prog="crosshair-overlay",
                                 description="Customisable crosshair overlay.")
    ap.add_argument("--hidden", action="store_true", help="start minimised to the tray")
    ap.add_argument("--preset", help="load this preset on start")
    ap.add_argument("--config-dir", type=Path, help="folder for settings.json")
    ap.add_argument("--no-hooks", action="store_true",
                    help="disable global hotkeys and mouse/keyboard listening")
    ap.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return ap.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    app = QApplication(sys.argv[:1])
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName("Dynamic Crosshair Overlay")
    app.setQuitOnLastWindowClosed(False)

    from .widgets import app_icon

    app.setWindowIcon(app_icon())

    if _notify_running_instance():
        return 0

    store = SettingsStore(args.config_dir)
    settings = store.load()
    ctl = Controller(store, settings, enable_hooks=not args.no_hooks)
    _server = _start_instance_server(ctl)  # noqa: F841 - must stay alive
    if args.preset:
        ctl.load_preset(args.preset)

    if not (args.hidden or settings.start_in_tray) or ctl.tray is None:
        ctl.show_editor()

    # Let Ctrl+C in a terminal quit cleanly.
    signal.signal(signal.SIGINT, lambda *_: ctl.quit())
    pulse = QTimer()
    pulse.start(250)
    pulse.timeout.connect(lambda: None)

    app.aboutToQuit.connect(ctl.hooks.stop)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
