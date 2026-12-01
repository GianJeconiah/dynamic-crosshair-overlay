"""The editor window: design crosshairs and configure the overlay."""

from __future__ import annotations

import base64
import json
from typing import TYPE_CHECKING, Any, Callable

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QSignalBlocker, QSize, Qt
from PySide6.QtGui import QAction, QGuiApplication, QImage, QKeySequence
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QSplitter,
    QTabWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .camera import MODE_LABELS, MODES
from .dynamic import pynput_status, validate_hotkey
from .model import LAYER_TYPES, Crosshair, Layer, layer_params
from .widgets import (
    BACKGROUNDS,
    ColorButton,
    GameKeyEdit,
    HotkeyEdit,
    PixelEditorDialog,
    PreviewWidget,
    ValueEdit,
    layer_thumbnail,
    pretty_hotkey,
)
from .settings import HotkeySettings

if TYPE_CHECKING:
    from .app import Controller

GROUP_ORDER = ("Shape", "Appearance", "Outline", "Transform")
MAX_IMAGE_SIDE = 256

# (layer type or None for any, key) -> predicate on the layer's params.
ENABLE_RULES: dict[tuple[str | None, str], Callable[[dict[str, Any]], bool]] = {
    (None, "outline_color"): lambda v: v["outline"],
    (None, "outline_thickness"): lambda v: v["outline"],
    ("circle", "thickness"): lambda v: not v["filled"],
    ("circle", "segments"): lambda v: not v["filled"],
    ("circle", "segment_gap"): lambda v: not v["filled"] and v["segments"] > 0,
    ("box", "thickness"): lambda v: v["style"] != "filled",
    ("box", "corner_length"): lambda v: v["style"] == "corners",
    ("box", "corner_radius"): lambda v: v["style"] != "corners",
    ("polygon", "thickness"): lambda v: not v["filled"],
    ("cross", "taper"): lambda v: v["length"] > 0,
}


def _hline() -> QFrame:
    f = QFrame()
    f.setFrameShape(QFrame.Shape.HLine)
    f.setFrameShadow(QFrame.Shadow.Sunken)
    return f


def _hint(text: str) -> QLabel:
    lbl = QLabel(text)
    lbl.setWordWrap(True)
    lbl.setStyleSheet("color: palette(placeholder-text);")
    return lbl


# --------------------------------------------------------------------------
# Layer property form
# --------------------------------------------------------------------------


class LayerForm(QWidget):
    """Auto-generated controls for the selected layer."""

    def __init__(self, on_change: Callable[[], None], on_rename: Callable[[], None],
                 parent: QWidget | None = None):
        super().__init__(parent)
        self._on_change = on_change
        self._on_rename = on_rename
        self._layer: Layer | None = None
        self._widgets: dict[str, QWidget] = {}
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self.set_layer(None)

    def set_layer(self, layer: Layer | None) -> None:
        self._layer = layer
        self._widgets = {}
        while self._layout.count():
            item = self._layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
        if layer is None:
            self._layout.addWidget(_hint("Select a layer above, or add one with “+ Add layer”."))
            self._layout.addStretch(1)
            return

        head = QGroupBox(f"Layer: {LAYER_TYPES[layer.type].label}")
        form = QFormLayout(head)
        name = QLineEdit(layer.name)
        name.textEdited.connect(self._rename)
        form.addRow("Name", name)
        self._layout.addWidget(head)

        groups: dict[str, list] = {g: [] for g in GROUP_ORDER}
        for p in layer_params(layer.type):
            groups.setdefault(p.group, []).append(p)
        for gname in groups:
            params = groups[gname]
            if not params:
                continue
            box = QGroupBox(gname)
            form = QFormLayout(box)
            form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
            for p in params:
                w = self._make_widget(p)
                if w is None:
                    continue
                if p.tooltip:
                    w.setToolTip(p.tooltip)
                self._widgets[p.key] = w
                if p.kind in ("bool",):
                    form.addRow("", w)
                else:
                    form.addRow(p.label, w)
            self._layout.addWidget(box)
        self._layout.addStretch(1)
        self._update_enabled()

    def _rename(self, text: str) -> None:
        if self._layer is not None:
            self._layer.name = text.strip() or LAYER_TYPES[self._layer.type].label
            self._on_rename()

    def _make_widget(self, p) -> QWidget | None:
        layer = self._layer
        assert layer is not None
        val = layer[p.key]
        if p.kind in ("float", "int"):
            w = ValueEdit(p.min, p.max, p.step, p.decimals if p.kind == "float" else 0, val)
            w.valueChanged.connect(lambda v, k=p.key, w=w: self._set(k, v, w))
            return w
        if p.kind == "bool":
            w = QCheckBox(p.label)
            w.setChecked(bool(val))
            w.toggled.connect(lambda v, k=p.key: self._set(k, v))
            return w
        if p.kind == "choice":
            w = QComboBox()
            for c in p.choices:
                w.addItem(c.capitalize(), c)
            w.setCurrentIndex(max(0, list(p.choices).index(val)))
            w.currentIndexChanged.connect(lambda i, k=p.key, w=w: self._set(k, w.itemData(i)))
            return w
        if p.kind == "color":
            w = ColorButton(val)
            w.colorChanged.connect(lambda c, k=p.key: self._set(k, c))
            return w
        if p.kind == "pixels":
            w = QPushButton("✏  Draw pixels…")
            w.clicked.connect(self._edit_pixels)
            return w
        if p.kind == "image":
            return self._image_widget()
        return None

    def _image_widget(self) -> QWidget:
        layer = self._layer
        assert layer is not None
        box = QWidget()
        lay = QHBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 0)
        load = QPushButton("Load image…")
        load.clicked.connect(self._load_image)
        info = QLabel(self._image_info())
        lay.addWidget(load)
        lay.addWidget(info, 1)
        return box

    def _image_info(self) -> str:
        from .render import decode_image

        layer = self._layer
        if layer is None or not layer["image"]:
            return "No image loaded"
        img = decode_image(layer["image"])
        return f"{img.width()}×{img.height()} px" if not img.isNull() else "Invalid image"

    def _load_image(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Load crosshair image", "", "Images (*.png *.gif *.bmp *.jpg *.jpeg *.webp *.svg)")
        if not path or self._layer is None:
            return
        img = QImage(path)
        if img.isNull():
            QMessageBox.warning(self, "Load image", "Could not read that image.")
            return
        if max(img.width(), img.height()) > MAX_IMAGE_SIDE:
            img = img.scaled(MAX_IMAGE_SIDE, MAX_IMAGE_SIDE, Qt.AspectRatioMode.KeepAspectRatio,
                             Qt.TransformationMode.SmoothTransformation)
        ba = QByteArray()
        buf = QBuffer(ba)
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        img.save(buf, "PNG")
        buf.close()
        self._layer.set("image", base64.b64encode(bytes(ba)).decode("ascii"))
        self._on_change()
        self.set_layer(self._layer)

    def _edit_pixels(self) -> None:
        if self._layer is None:
            return
        dlg = PixelEditorDialog(self._layer, self._on_change, self.window())
        dlg.exec()
        self._on_change()

    def _set(self, key: str, value: Any, widget: QWidget | None = None) -> None:
        layer = self._layer
        if layer is None:
            return
        layer.set(key, value)
        actual = layer[key]
        if isinstance(widget, ValueEdit) and abs(widget.value() - actual) > 1e-9:
            widget.setValue(actual)  # value was coerced (e.g. even grid -> odd)
        self._update_enabled()
        self._on_change()

    def _update_enabled(self) -> None:
        layer = self._layer
        if layer is None:
            return
        for key, w in self._widgets.items():
            rule = ENABLE_RULES.get((layer.type, key)) or ENABLE_RULES.get((None, key))
            w.setEnabled(rule(layer.params) if rule else True)

    def refresh_color(self) -> None:
        w = self._widgets.get("color")
        if isinstance(w, ColorButton) and self._layer is not None:
            w.setColor(self._layer["color"])


# --------------------------------------------------------------------------
# Main window
# --------------------------------------------------------------------------


class EditorWindow(QMainWindow):
    def __init__(self, ctl: "Controller"):
        super().__init__()
        self.ctl = ctl
        self._dirty = False
        self._loading = False
        self.setWindowTitle("Dynamic Crosshair Overlay")
        self.resize(1080, 760)

        self.preview = PreviewWidget()
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(self._build_preview_panel())
        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_crosshair_tab(), "Crosshair")
        self.tabs.addTab(self._build_overlay_tab(), "Position")
        self.tabs.addTab(self._build_camera_tab(), "Camera")
        self.tabs.addTab(self._build_dynamic_tab(), "Dynamic")
        self.tabs.addTab(self._build_hotkeys_tab(), "Hotkeys")
        self.tabs.setMinimumWidth(440)
        splitter.addWidget(self.tabs)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 0)
        splitter.setSizes([600, 480])
        self.setCentralWidget(splitter)

        self.status_label = QLabel()
        self.statusBar().addWidget(self.status_label, 1)
        self.show_btn = QPushButton()
        self.show_btn.setCheckable(True)
        self.show_btn.setMinimumWidth(170)
        self.show_btn.toggled.connect(self.ctl.set_visible)
        self.statusBar().addPermanentWidget(self.show_btn)

        ctl.crosshair_replaced.connect(self.load_from_settings)
        ctl.visibility_changed.connect(self._sync_visible)
        ctl.presets_changed.connect(self._refresh_presets)
        ctl.status.connect(self.show_status)
        ctl.offsets_changed.connect(self._offsets_changed_elsewhere)
        ctl.camera.mode_changed.connect(self._sync_camera_mode)
        ctl.spread.spread_changed.connect(self._update_preview_spread)

        self.load_from_settings()
        self._sync_visible(ctl.settings.overlay.visible)
        self._show_hook_status()

    # ------------------------------------------------------------------
    # Preview panel
    # ------------------------------------------------------------------

    def _build_preview_panel(self) -> QWidget:
        panel = QWidget()
        lay = QVBoxLayout(panel)
        lay.setContentsMargins(6, 6, 6, 6)

        bar = QHBoxLayout()
        bg = QComboBox()
        bg.addItems(list(BACKGROUNDS))
        bg.currentTextChanged.connect(self.preview.set_background)
        bar.addWidget(QLabel("Background"))
        bar.addWidget(bg)

        bar.addSpacing(10)
        bar.addWidget(QLabel("Zoom"))
        zoom = QSlider(Qt.Orientation.Horizontal)
        zoom.setRange(1, 16)
        zoom.setValue(self.preview.zoom())
        zoom.setFixedWidth(120)
        zoom.valueChanged.connect(self.preview.set_zoom)
        self.preview.zoomChanged.connect(zoom.setValue)
        bar.addWidget(zoom)

        grid = QCheckBox("Pixel grid")
        grid.setChecked(True)
        grid.toggled.connect(self.preview.set_grid)
        bar.addWidget(grid)
        bar.addStretch(1)
        lay.addLayout(bar)

        lay.addWidget(self.preview, 1)

        bar2 = QHBoxLayout()
        bar2.addWidget(QLabel("Preview spread"))
        self.spread_slider = QSlider(Qt.Orientation.Horizontal)
        self.spread_slider.setRange(0, 40)
        self.spread_slider.setToolTip("See how the crosshair opens up when firing / moving")
        self.spread_slider.valueChanged.connect(lambda _: self._update_preview_spread())
        bar2.addWidget(self.spread_slider, 1)
        lay.addLayout(bar2)
        return panel

    def _update_preview_spread(self, *_: Any) -> None:
        self.preview.set_spread(max(float(self.spread_slider.value()), self.ctl.spread.spread))

    # ------------------------------------------------------------------
    # Crosshair tab
    # ------------------------------------------------------------------

    def _build_crosshair_tab(self) -> QWidget:
        inner = QWidget()
        lay = QVBoxLayout(inner)

        # Presets row
        row = QHBoxLayout()
        self.preset_combo = QComboBox()
        self.preset_combo.setMinimumWidth(160)
        self.preset_combo.activated.connect(self._preset_chosen)
        row.addWidget(self.preset_combo, 1)
        save = QPushButton("Save")
        save.setToolTip("Save to “My presets” (Ctrl+S)")
        save.clicked.connect(self._save_preset)
        row.addWidget(save)
        save_as = QPushButton("Save as…")
        save_as.clicked.connect(self._save_preset_as)
        row.addWidget(save_as)
        more = QToolButton()
        more.setText("More ▾")
        more.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(more)
        menu.addAction("Copy share code", self._copy_share_code)
        menu.addAction("Import share code…", self._import_share_code)
        menu.addSeparator()
        menu.addAction("Export to file…", self._export_file)
        menu.addAction("Import from file…", self._import_file)
        menu.addSeparator()
        menu.addAction("Delete this preset", self._delete_preset)
        menu.addAction("Revert unsaved changes", self._revert)
        more.setMenu(menu)
        row.addWidget(more)
        lay.addLayout(row)

        save_sc = QAction(self)
        save_sc.setShortcut(QKeySequence.StandardKey.Save)
        save_sc.triggered.connect(self._save_preset)
        self.addAction(save_sc)

        # Global settings
        gbox = QGroupBox("Whole crosshair")
        gform = QFormLayout(gbox)
        self.name_edit = QLineEdit()
        self.name_edit.textEdited.connect(self._rename_crosshair)
        gform.addRow("Name", self.name_edit)
        self.scale_edit = ValueEdit(0.1, 10.0, 0.1, 1, 1.0)
        self.scale_edit.setToolTip("Scales every layer at once")
        self.scale_edit.valueChanged.connect(lambda v: self._set_global("scale", v))
        gform.addRow("Scale", self.scale_edit)
        self.opacity_edit = ValueEdit(0.05, 1.0, 0.05, 2, 1.0)
        self.opacity_edit.valueChanged.connect(lambda v: self._set_global("opacity", v))
        gform.addRow("Opacity", self.opacity_edit)
        flags = QHBoxLayout()
        self.aa_check = QCheckBox("Smooth edges")
        self.aa_check.setToolTip("Anti-aliasing for circles and diagonal lines")
        self.aa_check.toggled.connect(lambda v: self._set_global("antialias", v))
        self.snap_check = QCheckBox("Pixel snap")
        self.snap_check.setToolTip("Align straight lines to whole screen pixels (sharpest result)")
        self.snap_check.toggled.connect(lambda v: self._set_global("pixel_snap", v))
        flags.addWidget(self.aa_check)
        flags.addWidget(self.snap_check)
        flags.addStretch(1)
        gform.addRow("", flags)
        lay.addWidget(gbox)

        # Layers
        lbox = QGroupBox("Layers (top of the list is drawn on top)")
        llay = QVBoxLayout(lbox)
        self.layer_list = QListWidget()
        self.layer_list.setIconSize(QSize(28, 28))
        self.layer_list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.layer_list.setMinimumHeight(140)
        self.layer_list.setMaximumHeight(200)
        self.layer_list.currentRowChanged.connect(self._layer_selected)
        self.layer_list.itemChanged.connect(self._layer_item_changed)
        llay.addWidget(self.layer_list)

        btns = QHBoxLayout()
        add = QToolButton()
        add.setText("+ Add layer")
        add.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        add_menu = QMenu(add)
        for t in LAYER_TYPES.values():
            add_menu.addAction(t.label, lambda tid=t.id: self._add_layer(tid))
        add.setMenu(add_menu)
        btns.addWidget(add)
        for text, tip, fn in (
            ("Duplicate", "Duplicate the selected layer", self._duplicate_layer),
            ("Delete", "Delete the selected layer", self._delete_layer),
            ("▲", "Move up (draw later / on top)", lambda: self._move_layer(+1)),
            ("▼", "Move down", lambda: self._move_layer(-1)),
        ):
            b = QToolButton()
            b.setText(text)
            b.setToolTip(tip)
            b.clicked.connect(fn)
            btns.addWidget(b)
        btns.addStretch(1)
        llay.addLayout(btns)
        lay.addWidget(lbox)

        self.layer_form = LayerForm(self._crosshair_edited, self._layer_renamed)
        lay.addWidget(self.layer_form)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(inner)
        return scroll

    # -- syncing with the controller ----------------------------------------

    @property
    def xh(self) -> Crosshair:
        return self.ctl.settings.crosshair

    def load_from_settings(self) -> None:
        """Refresh every control from the controller's current crosshair."""
        self._loading = True
        try:
            xh = self.xh
            self.name_edit.setText(xh.name)
            self.scale_edit.setValue(xh.scale)
            self.opacity_edit.setValue(xh.opacity)
            with QSignalBlocker(self.aa_check):
                self.aa_check.setChecked(xh.antialias)
            with QSignalBlocker(self.snap_check):
                self.snap_check.setChecked(xh.pixel_snap)
            self._refresh_presets()
            self._rebuild_layer_list(select=len(xh.layers) - 1)
            self.preview.set_crosshair(xh)
            self._dirty = False
            self._update_title()
        finally:
            self._loading = False
        self._load_overlay_controls()
        self._load_dynamic_controls()
        self._load_hotkey_controls()
        self._load_camera_controls()

    def _refresh_presets(self) -> None:
        combo = self.preset_combo
        with QSignalBlocker(combo):
            combo.clear()
            current = -1
            for heading, builtin in (("Built-in", True), ("My presets", False)):
                names = [n for n, b in self.ctl.preset_names() if b == builtin]
                if not names:
                    continue
                combo.addItem(f"── {heading} ──")
                combo.model().item(combo.count() - 1).setEnabled(False)
                for n in names:
                    combo.addItem(("★ " if not builtin else "") + n, (n, builtin))
                    if n == self.xh.name and current < 0:
                        current = combo.count() - 1
            combo.setPlaceholderText(f"Unsaved: {self.xh.name}")
            combo.setCurrentIndex(current)

    def _preset_chosen(self, index: int) -> None:
        data = self.preset_combo.itemData(index)
        if not data:
            return
        if self._dirty and not self._confirm_discard():
            self._refresh_presets()
            return
        self.ctl.load_preset(data[0])

    def _confirm_discard(self) -> bool:
        r = QMessageBox.question(
            self, "Unsaved changes",
            f"“{self.xh.name}” has unsaved changes. Discard them?",
            QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel)
        return r == QMessageBox.StandardButton.Discard

    def _update_title(self) -> None:
        mark = " •" if self._dirty else ""
        self.setWindowTitle(f"{self.xh.name}{mark} — Dynamic Crosshair Overlay")

    def _crosshair_edited(self) -> None:
        """Called after any in-place edit of the current crosshair."""
        if self._loading:
            return
        self._dirty = True
        self._update_title()
        self.preview.update()
        self._refresh_layer_icons()
        self.ctl.crosshair_edited()

    # -- global crosshair fields ---------------------------------------------

    def _set_global(self, attr: str, value: Any) -> None:
        if self._loading:
            return
        setattr(self.xh, attr, value)
        self._crosshair_edited()

    def _rename_crosshair(self, text: str) -> None:
        self.xh.name = text.strip() or "Untitled"
        self._crosshair_edited()
        self._refresh_presets()

    # -- layers ---------------------------------------------------------------

    def _row_to_index(self, row: int) -> int:
        return len(self.xh.layers) - 1 - row

    def _selected_index(self) -> int:
        row = self.layer_list.currentRow()
        return self._row_to_index(row) if row >= 0 else -1

    def _rebuild_layer_list(self, select: int = -1) -> None:
        lst = self.layer_list
        with QSignalBlocker(lst):
            lst.clear()
            for layer in reversed(self.xh.layers):
                item = QListWidgetItem(layer_thumbnail(layer), self._layer_text(layer))
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(Qt.CheckState.Checked if layer.enabled else Qt.CheckState.Unchecked)
                lst.addItem(item)
            if 0 <= select < len(self.xh.layers):
                lst.setCurrentRow(len(self.xh.layers) - 1 - select)
        idx = self._selected_index()
        self.layer_form.set_layer(self.xh.layers[idx] if idx >= 0 else None)

    @staticmethod
    def _layer_text(layer: Layer) -> str:
        label = LAYER_TYPES[layer.type].label.split(" (")[0]
        return layer.name if layer.name == label else f"{layer.name}  ·  {label}"

    def _refresh_layer_icons(self) -> None:
        lst = self.layer_list
        with QSignalBlocker(lst):
            for row in range(lst.count()):
                layer = self.xh.layers[self._row_to_index(row)]
                item = lst.item(row)
                item.setIcon(layer_thumbnail(layer))
                item.setText(self._layer_text(layer))

    def _layer_selected(self, row: int) -> None:
        idx = self._row_to_index(row) if row >= 0 else -1
        self.layer_form.set_layer(self.xh.layers[idx] if 0 <= idx < len(self.xh.layers) else None)

    def _layer_item_changed(self, item: QListWidgetItem) -> None:
        idx = self._row_to_index(self.layer_list.row(item))
        if 0 <= idx < len(self.xh.layers):
            self.xh.layers[idx].enabled = item.checkState() == Qt.CheckState.Checked
            self._crosshair_edited()

    def _layer_renamed(self) -> None:
        self._refresh_layer_icons()
        self._dirty = True
        self._update_title()
        self.ctl.crosshair_edited()

    def _add_layer(self, type_id: str) -> None:
        params: dict[str, Any] = {}
        sel = self._selected_index()
        if sel >= 0:
            src = self.xh.layers[sel]
            for k in ("color", "outline", "outline_color"):
                if k in src.params:
                    params[k] = src.params[k]
        layer = Layer(type_id, params=params)
        insert_at = sel + 1 if sel >= 0 else len(self.xh.layers)
        self.xh.layers.insert(insert_at, layer)
        self._rebuild_layer_list(select=insert_at)
        self._crosshair_edited()
        if type_id == "pixels":
            self.layer_form._edit_pixels()
        elif type_id == "image":
            self.layer_form._load_image()

    def _duplicate_layer(self) -> None:
        idx = self._selected_index()
        if idx < 0:
            return
        dup = self.xh.layers[idx].copy()
        self.xh.layers.insert(idx + 1, dup)
        self._rebuild_layer_list(select=idx + 1)
        self._crosshair_edited()

    def _delete_layer(self) -> None:
        idx = self._selected_index()
        if idx < 0:
            return
        del self.xh.layers[idx]
        self._rebuild_layer_list(select=min(idx, len(self.xh.layers) - 1))
        self._crosshair_edited()

    def _move_layer(self, delta: int) -> None:
        idx = self._selected_index()
        new = idx + delta
        if idx < 0 or not 0 <= new < len(self.xh.layers):
            return
        layers = self.xh.layers
        layers[idx], layers[new] = layers[new], layers[idx]
        self._rebuild_layer_list(select=new)
        self._crosshair_edited()

    # -- presets / sharing -----------------------------------------------------

    def _save_preset(self) -> None:
        name = self.xh.name
        if self.ctl.is_builtin_name(name):
            self._save_preset_as(suggest=f"{name} (custom)")
            return
        self.ctl.save_user_preset(self.xh.copy())
        self._dirty = False
        self._update_title()
        self.show_status(f"Saved “{name}” to My presets")

    def _save_preset_as(self, *_: Any, suggest: str | None = None) -> None:
        name, ok = QInputDialog.getText(self, "Save preset as", "Preset name:",
                                        text=suggest or self.xh.name)
        name = name.strip()
        if not ok or not name:
            return
        if self.ctl.is_builtin_name(name):
            QMessageBox.warning(self, "Save preset", "That name is used by a built-in preset. "
                                                     "Please pick another name.")
            return
        if self.ctl.has_user_preset(name) and name != self.xh.name:
            r = QMessageBox.question(self, "Save preset", f"Replace your preset “{name}”?")
            if r != QMessageBox.StandardButton.Yes:
                return
        self.xh.name = name
        self.name_edit.setText(name)
        self.ctl.save_user_preset(self.xh.copy())
        self._dirty = False
        self._update_title()
        self.show_status(f"Saved “{name}” to My presets")

    def _delete_preset(self) -> None:
        name = self.xh.name
        if not self.ctl.has_user_preset(name):
            QMessageBox.information(self, "Delete preset",
                                    "Only presets under “My presets” can be deleted.")
            return
        r = QMessageBox.question(self, "Delete preset", f"Delete your preset “{name}”?")
        if r == QMessageBox.StandardButton.Yes:
            self.ctl.delete_user_preset(name)
            self.show_status(f"Deleted “{name}”")

    def _revert(self) -> None:
        name = self.xh.name
        if self.ctl.has_preset(name):
            self.ctl.load_preset(name)
            self.show_status(f"Reverted to the saved “{name}”")
        else:
            self.show_status("This crosshair has not been saved yet — nothing to revert to")

    def _copy_share_code(self) -> None:
        QGuiApplication.clipboard().setText(self.xh.to_share_code())
        self.show_status("Share code copied to the clipboard")

    def _import_share_code(self) -> None:
        clip = QGuiApplication.clipboard().text().strip()
        default = clip if clip.startswith("DXH1:") else ""
        code, ok = QInputDialog.getMultiLineText(self, "Import share code",
                                                 "Paste a crosshair code (starts with DXH1:)",
                                                 default)
        if not ok or not code.strip():
            return
        try:
            xh = Crosshair.from_share_code(code)
        except ValueError as exc:
            QMessageBox.warning(self, "Import share code", str(exc))
            return
        self._replace_crosshair(xh)

    def _export_file(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Export crosshair", f"{self.xh.name}.json",
                                              "Crosshair (*.json)")
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(self.xh.to_dict(), fh, indent=2)
        except OSError as exc:
            QMessageBox.warning(self, "Export crosshair", f"Could not save the file:\n{exc}")
            return
        self.show_status(f"Exported to {path}")

    def _import_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Import crosshair", "", "Crosshair (*.json)")
        if not path:
            return
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
            if not isinstance(data, dict):
                raise ValueError("not a crosshair file")
            xh = Crosshair.from_dict(data)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Import crosshair", f"Could not read that file:\n{exc}")
            return
        self._replace_crosshair(xh)

    def _replace_crosshair(self, xh: Crosshair) -> None:
        if self._dirty and not self._confirm_discard():
            return
        self.ctl.set_crosshair(xh)
        self._dirty = True  # imported, not yet saved as a preset
        self._update_title()
        self.show_status(f"Imported “{xh.name}” — press Save to keep it in My presets")

    # ------------------------------------------------------------------
    # Position tab
    # ------------------------------------------------------------------

    def _build_overlay_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)

        box = QGroupBox("Overlay")
        form = QFormLayout(box)
        self.visible_check = QCheckBox("Show the crosshair on screen")
        self.visible_check.toggled.connect(self.ctl.set_visible)
        form.addRow("", self.visible_check)
        self.screen_combo = QComboBox()
        self.screen_combo.currentIndexChanged.connect(self._overlay_changed)
        form.addRow("Monitor", self.screen_combo)
        self.ontop_check = QCheckBox("Keep forcing it on top (helps with some games)")
        self.ontop_check.toggled.connect(self._overlay_changed)
        form.addRow("", self.ontop_check)
        lay.addWidget(box)

        pbox = QGroupBox("Fine-tune position")
        pform = QFormLayout(pbox)
        self.off_x = QSpinBox()
        self.off_y = QSpinBox()
        for sb in (self.off_x, self.off_y):
            sb.setRange(-4000, 4000)
            sb.setSuffix(" px")
            sb.valueChanged.connect(self._overlay_changed)
        pform.addRow("Horizontal offset", self.off_x)
        pform.addRow("Vertical offset", self.off_y)
        nudge = QHBoxLayout()
        for label, dx, dy in (("◀", -1, 0), ("▲", 0, -1), ("▼", 0, 1), ("▶", 1, 0)):
            b = QToolButton()
            b.setText(label)
            b.setAutoRepeat(True)
            b.clicked.connect(lambda _=False, dx=dx, dy=dy: self._nudge(dx, dy))
            nudge.addWidget(b)
        reset = QPushButton("Centre")
        reset.clicked.connect(lambda: (self.off_x.setValue(0), self.off_y.setValue(0)))
        nudge.addWidget(reset)
        nudge.addStretch(1)
        pform.addRow("Nudge", nudge)
        lay.addWidget(pbox)

        sbox = QGroupBox("Start-up")
        sform = QVBoxLayout(sbox)
        self.tray_check = QCheckBox("Start minimised to the system tray")
        self.tray_check.toggled.connect(self._startup_changed)
        sform.addWidget(self.tray_check)
        lay.addWidget(sbox)

        lay.addWidget(_hint(
            "Tip: games must run in <b>borderless</b> or <b>windowed</b> mode — exclusive "
            "full-screen draws over every other window, including this overlay.<br><br>"
            "Closing this window keeps the crosshair running in the system tray."))
        lay.addStretch(1)
        return w

    def _load_overlay_controls(self) -> None:
        o = self.ctl.settings.overlay
        self._loading = True
        try:
            with QSignalBlocker(self.screen_combo):
                self.screen_combo.clear()
                self.screen_combo.addItem("Primary monitor", -1)
                for i, s in enumerate(QGuiApplication.screens()):
                    g = s.geometry()
                    dpr = s.devicePixelRatio()
                    self.screen_combo.addItem(
                        f"{i + 1}: {s.name()} ({round(g.width() * dpr)}×{round(g.height() * dpr)})", i)
                idx = self.screen_combo.findData(o.screen)
                self.screen_combo.setCurrentIndex(max(0, idx))
            for wdg, val in ((self.off_x, o.offset_x), (self.off_y, o.offset_y)):
                with QSignalBlocker(wdg):
                    wdg.setValue(val)
            with QSignalBlocker(self.ontop_check):
                self.ontop_check.setChecked(o.keep_on_top)
            with QSignalBlocker(self.tray_check):
                self.tray_check.setChecked(self.ctl.settings.start_in_tray)
        finally:
            self._loading = False

    def _overlay_changed(self, *_: Any) -> None:
        if self._loading:
            return
        o = self.ctl.settings.overlay
        o.screen = int(self.screen_combo.currentData() if self.screen_combo.currentData() is not None else -1)
        o.offset_x = self.off_x.value()
        o.offset_y = self.off_y.value()
        o.keep_on_top = self.ontop_check.isChecked()
        self.ctl.overlay_settings_changed()

    def _nudge(self, dx: int, dy: int) -> None:
        self.off_x.setValue(self.off_x.value() + dx)
        self.off_y.setValue(self.off_y.value() + dy)

    def _startup_changed(self, on: bool) -> None:
        if not self._loading:
            self.ctl.settings.start_in_tray = on
            self.ctl.schedule_save()

    def _sync_visible(self, visible: bool) -> None:
        for w in (self.show_btn, self.visible_check):
            with QSignalBlocker(w):
                w.setChecked(visible)
        self.show_btn.setText("● Crosshair ON" if visible else "○ Crosshair OFF")

    # ------------------------------------------------------------------
    # Dynamic tab
    # ------------------------------------------------------------------

    def _build_dynamic_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(_hint(
            "A dynamic crosshair opens up while you shoot (hold the left mouse button) or move, "
            "then settles back — like in-game spread. Choose which layers react with "
            "“Reacts to spread” on each layer."))

        box = QGroupBox("Dynamic spread")
        form = QFormLayout(box)
        self.dyn_enabled = QCheckBox("Enable dynamic crosshair")
        self.dyn_enabled.toggled.connect(self._dynamic_changed)
        form.addRow("", self.dyn_enabled)
        self.dyn_fire = ValueEdit(0, 60, 1, 0, 6)
        self.dyn_fire.valueChanged.connect(self._dynamic_changed)
        form.addRow("Spread when firing", self.dyn_fire)
        self.dyn_move = ValueEdit(0, 60, 1, 0, 4)
        self.dyn_move.valueChanged.connect(self._dynamic_changed)
        form.addRow("Spread when moving", self.dyn_move)
        self.dyn_keys = QLineEdit()
        self.dyn_keys.setPlaceholderText("w,a,s,d")
        self.dyn_keys.setToolTip("Comma separated. Letters, or names such as space, shift, up, left")
        self.dyn_keys.editingFinished.connect(self._dynamic_changed)
        form.addRow("Movement keys", self.dyn_keys)
        self.dyn_expand = ValueEdit(1, 600, 1, 0, 60)
        self.dyn_expand.valueChanged.connect(self._dynamic_changed)
        form.addRow("Open speed (px/s)", self.dyn_expand)
        self.dyn_recover = ValueEdit(1, 600, 1, 0, 40)
        self.dyn_recover.valueChanged.connect(self._dynamic_changed)
        form.addRow("Recover speed (px/s)", self.dyn_recover)
        self.dyn_aim = QCheckBox("Hide while aiming (right mouse button held)")
        self.dyn_aim.toggled.connect(self._dynamic_changed)
        form.addRow("", self.dyn_aim)
        test = QPushButton("Test: simulate a burst of fire")
        test.clicked.connect(lambda: self.ctl.spread.pulse())
        form.addRow("", test)
        lay.addWidget(box)

        self.dyn_status = _hint("")
        lay.addWidget(self.dyn_status)
        lay.addStretch(1)
        return w

    def _load_dynamic_controls(self) -> None:
        d = self.ctl.settings.dynamic
        self._loading = True
        try:
            with QSignalBlocker(self.dyn_enabled):
                self.dyn_enabled.setChecked(d.enabled)
            self.dyn_fire.setValue(d.fire_spread)
            self.dyn_move.setValue(d.move_spread)
            self.dyn_keys.setText(d.movement_keys)
            self.dyn_expand.setValue(d.expand_speed)
            self.dyn_recover.setValue(d.recover_speed)
            with QSignalBlocker(self.dyn_aim):
                self.dyn_aim.setChecked(d.hide_while_aiming)
        finally:
            self._loading = False

    def _dynamic_changed(self, *_: Any) -> None:
        if self._loading:
            return
        d = self.ctl.settings.dynamic
        d.enabled = self.dyn_enabled.isChecked()
        d.fire_spread = self.dyn_fire.value()
        d.move_spread = self.dyn_move.value()
        d.movement_keys = self.dyn_keys.text().strip() or "w,a,s,d"
        d.expand_speed = self.dyn_expand.value()
        d.recover_speed = self.dyn_recover.value()
        d.hide_while_aiming = self.dyn_aim.isChecked()
        self.ctl.dynamic_settings_changed()
        self._show_hook_status()

    # ------------------------------------------------------------------
    # Camera tab (third-person aim point)
    # ------------------------------------------------------------------

    def _build_camera_tab(self) -> QWidget:
        inner = QWidget()
        lay = QVBoxLayout(inner)
        lay.addWidget(_hint(
            "In first person your shots go to the middle of the screen. In third person many "
            "games fire from the gun barrel instead, so shots land beside the centre — and on "
            "the other side when the camera swaps shoulders. Set where they land, and the "
            "crosshair moves there whenever the game's camera changes."))
        self.cam_enabled = QCheckBox("Move the crosshair for the third-person camera")
        self.cam_enabled.toggled.connect(self._camera_changed)
        lay.addWidget(self.cam_enabled)

        mbox = QGroupBox("Camera mode right now")
        mlay = QVBoxLayout(mbox)
        self.cam_mode_group = QButtonGroup(mbox)
        self.cam_mode_buttons: dict[str, QRadioButton] = {}
        for mode in MODES:
            rb = QRadioButton(MODE_LABELS[mode])
            self.cam_mode_group.addButton(rb)
            rb.clicked.connect(lambda _=False, m=mode: self.ctl.set_camera_mode(m))
            self.cam_mode_buttons[mode] = rb
            mlay.addWidget(rb)
        self.cam_cycle_hint = _hint("")
        mlay.addWidget(self.cam_cycle_hint)
        lay.addWidget(mbox)

        abox = QGroupBox("Where third-person shots land (pixels from the centre)")
        aform = QFormLayout(abox)

        def spin_pair() -> tuple[QSpinBox, QSpinBox, QWidget]:
            row = QWidget()
            rl = QHBoxLayout(row)
            rl.setContentsMargins(0, 0, 0, 0)
            boxes = []
            for axis in ("X", "Y"):
                sb = QSpinBox()
                sb.setRange(-2000, 2000)
                sb.setSuffix(" px")
                sb.valueChanged.connect(self._camera_changed)
                rl.addWidget(QLabel(axis))
                rl.addWidget(sb, 1)
                boxes.append(sb)
            return boxes[0], boxes[1], row

        self.cam_right_x, self.cam_right_y, row = spin_pair()
        aform.addRow("Character on the left", row)
        self.cam_mirror = QCheckBox("Character on the right is the mirror image")
        self.cam_mirror.toggled.connect(self._camera_changed)
        aform.addRow(self.cam_mirror)
        self.cam_left_x, self.cam_left_y, row = spin_pair()
        aform.addRow("Character on the right", row)
        aform.addRow(_hint("X: negative = left of centre. Y: positive = below centre."))
        lay.addWidget(abox)

        kbox = QGroupBox("Follow the game's camera controls")
        kform = QFormLayout(kbox)
        kform.addRow(_hint("Set these to the same keys or mouse buttons you use in the game. "
                           "Leave any you don't need on “(not set)”."))
        self.cam_keys: dict[str, GameKeyEdit] = {}
        for attr, label in (("key_toggle_view", "Switch first / third person"),
                            ("key_swap_shoulder", "Swap shoulder"),
                            ("key_first", "Go to first person"),
                            ("key_third", "Go to third person")):
            e = GameKeyEdit()
            e.keyChanged.connect(self._camera_changed)
            self.cam_keys[attr] = e
            kform.addRow(label, e)
        self.cam_aim = QCheckBox("Right mouse held (aiming) = first person")
        self.cam_aim.setToolTip("While you hold the right mouse button the crosshair goes to "
                                "the centre, for games where aiming switches to first person")
        self.cam_aim.toggled.connect(self._camera_changed)
        kform.addRow(self.cam_aim)
        kform.addRow(_hint("If the game zooms with the mouse wheel, use “Mouse wheel up” for "
                           "“Go to first person” and “Mouse wheel down” for “Go to third "
                           "person”."))
        lay.addWidget(kbox)

        sbox = QGroupBox("Zoom back out after aiming")
        sform = QFormLayout(sbox)
        sform.addRow(_hint("When you let go of the right mouse button after holding it, the "
                           "mouse wheel is scrolled for you — handy when aiming zooms the game "
                           "into first person and you scroll to get back to third person."))
        self.as_enabled = QCheckBox("Scroll after releasing the right mouse button")
        self.as_enabled.toggled.connect(self._aim_scroll_changed)
        sform.addRow(self.as_enabled)
        srow = QWidget()
        srl = QHBoxLayout(srow)
        srl.setContentsMargins(0, 0, 0, 0)
        self.as_notches = QSpinBox()
        self.as_notches.setRange(1, 30)
        self.as_notches.valueChanged.connect(self._aim_scroll_changed)
        self.as_direction = QComboBox()
        self.as_direction.addItem("down", "down")
        self.as_direction.addItem("up", "up")
        self.as_direction.currentIndexChanged.connect(self._aim_scroll_changed)
        srl.addWidget(self.as_notches)
        srl.addWidget(QLabel("notch(es)"))
        srl.addWidget(self.as_direction)
        srl.addStretch(1)
        sform.addRow("Scroll", srow)
        self.as_hold = QSpinBox()
        self.as_hold.setRange(0, 3000)
        self.as_hold.setSingleStep(50)
        self.as_hold.setSuffix(" ms")
        self.as_hold.setToolTip("Quick right-clicks shorter than this are ignored")
        self.as_hold.valueChanged.connect(self._aim_scroll_changed)
        sform.addRow("Only if held for", self.as_hold)
        self.as_delay = QSpinBox()
        self.as_delay.setRange(0, 2000)
        self.as_delay.setSingleStep(10)
        self.as_delay.setSuffix(" ms")
        self.as_delay.setToolTip("Raise this if the game ignores the scroll right after aiming")
        self.as_delay.valueChanged.connect(self._aim_scroll_changed)
        sform.addRow("Wait after release", self.as_delay)
        self.as_window = QLineEdit()
        self.as_window.setPlaceholderText("any window")
        self.as_window.setToolTip("Only scroll while the active window's title contains this "
                                  "text, so right-clicking elsewhere doesn't scroll "
                                  "(Windows only; leave empty for any window)")
        self.as_window.editingFinished.connect(self._aim_scroll_changed)
        sform.addRow("Only in window", self.as_window)
        self.as_hint = _hint("")
        sform.addRow(self.as_hint)
        lay.addWidget(sbox)

        self.cam_howto = _hint("")
        lay.addWidget(self.cam_howto)
        self.cam_status = _hint("")
        lay.addWidget(self.cam_status)
        lay.addStretch(1)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(inner)
        return scroll

    def _nudge_keys_text(self) -> str:
        """``Ctrl + Shift + arrow keys`` when the four nudge keys share modifiers."""
        h = self.ctl.settings.hotkeys
        keys = [getattr(h, k) for k in ("nudge_left", "nudge_right", "nudge_up", "nudge_down")]
        if not all(keys):
            return ""
        heads = {k.rsplit("+", 1)[0] if "+" in k else "" for k in keys}
        tails = [k.rsplit("+", 1)[-1] for k in keys]
        if len(heads) == 1 and tails == ["<left>", "<right>", "<up>", "<down>"]:
            head = heads.pop()
            return (pretty_hotkey(head) + " + " if head else "") + "arrow keys"
        return " / ".join(pretty_hotkey(k) for k in keys)

    def _load_camera_controls(self) -> None:
        c = self.ctl.settings.camera
        was_loading = self._loading
        self._loading = True
        widgets = [self.cam_enabled, self.cam_mirror, self.cam_aim, self.cam_right_x,
                   self.cam_right_y, self.cam_left_x, self.cam_left_y, *self.cam_keys.values()]
        blockers = [QSignalBlocker(w) for w in widgets]
        try:
            self.cam_enabled.setChecked(c.enabled)
            self.cam_mirror.setChecked(c.mirror_left)
            self.cam_aim.setChecked(c.aim_first_person)
            self.cam_right_x.setValue(c.right_x)
            self.cam_right_y.setValue(c.right_y)
            lx, ly = (-c.right_x, c.right_y) if c.mirror_left else (c.left_x, c.left_y)
            self.cam_left_x.setValue(lx)
            self.cam_left_y.setValue(ly)
            for attr, edit in self.cam_keys.items():
                edit.setKey(getattr(c, attr))
        finally:
            for b in blockers:
                b.unblock()
            self._loading = was_loading
        self.cam_left_x.setEnabled(not c.mirror_left)
        self.cam_left_y.setEnabled(not c.mirror_left)
        self._sync_camera_mode()
        self._load_aim_scroll_controls()
        h = self.ctl.settings.hotkeys
        arrows = self._nudge_keys_text()
        cycle = pretty_hotkey(h.camera_cycle)
        self.cam_cycle_hint.setText(
            "If the crosshair gets out of step with the game, click the right mode here"
            + (f" or press {cycle}." if cycle and h.enabled else "."))
        self.cam_howto.setText(
            "<b>How to line it up</b><ol style='margin-left:-20px'>"
            "<li>In the game, go to third person and shoot a wall at the distance you usually "
            "fight at.</li>"
            + (f"<li>Press <b>{arrows}</b> to move the crosshair onto the bullet holes, 1 px "
               "per press. It is saved for that camera mode.</li>" if arrows and h.enabled else
               "<li>Change X / Y above until the crosshair sits on the bullet holes.</li>")
            + "<li>Swap shoulders and check the other side (already done if it's a mirror "
            "image).</li></ol>"
            "The gap between the centre and where shots land gets smaller the farther away "
            "the target is, so line it up at your usual fighting distance.")

    def _load_aim_scroll_controls(self) -> None:
        a = self.ctl.settings.aim_scroll
        widgets = [self.as_enabled, self.as_notches, self.as_direction, self.as_hold,
                   self.as_delay, self.as_window]
        blockers = [QSignalBlocker(w) for w in widgets]
        try:
            self.as_enabled.setChecked(a.enabled)
            self.as_notches.setValue(a.notches)
            self.as_direction.setCurrentIndex(max(0, self.as_direction.findData(a.direction)))
            self.as_hold.setValue(a.min_hold_ms)
            self.as_delay.setValue(a.delay_ms)
            if not self.as_window.hasFocus():
                self.as_window.setText(a.window_title)
        finally:
            for b in blockers:
                b.unblock()
        for w in widgets[1:]:
            w.setEnabled(a.enabled)
        h = self.ctl.settings.hotkeys
        key = pretty_hotkey(h.aim_scroll_toggle) if h.enabled else ""
        self.as_hint.setText("Turn it on or off quickly from the tray menu"
                             + (f" or with {key}." if key else "."))

    def _aim_scroll_changed(self, *_: Any) -> None:
        if self._loading:
            return
        a = self.ctl.settings.aim_scroll
        a.enabled = self.as_enabled.isChecked()
        a.notches = self.as_notches.value()
        a.direction = self.as_direction.currentData() or "down"
        a.min_hold_ms = self.as_hold.value()
        a.delay_ms = self.as_delay.value()
        a.window_title = self.as_window.text().strip()
        self.ctl.aim_scroll_settings_changed()
        self._load_aim_scroll_controls()
        self._show_hook_status()

    def _camera_changed(self, *_: Any) -> None:
        if self._loading:
            return
        c = self.ctl.settings.camera
        c.enabled = self.cam_enabled.isChecked()
        c.aim_first_person = self.cam_aim.isChecked()
        c.right_x = self.cam_right_x.value()
        c.right_y = self.cam_right_y.value()
        if not self.cam_mirror.isChecked():
            if c.mirror_left:  # just switched mirroring off: start from the mirror image
                c.left_x, c.left_y = -c.right_x, c.right_y
            else:
                c.left_x = self.cam_left_x.value()
                c.left_y = self.cam_left_y.value()
        c.mirror_left = self.cam_mirror.isChecked()
        for attr, edit in self.cam_keys.items():
            setattr(c, attr, edit.key())
        self.ctl.camera_settings_changed()
        self._load_camera_controls()
        self._show_hook_status()

    def _sync_camera_mode(self, *_: Any) -> None:
        rb = self.cam_mode_buttons.get(self.ctl.camera.mode)
        if rb is not None:
            rb.setChecked(True)
        enabled = self.ctl.settings.camera.enabled
        for b in self.cam_mode_buttons.values():
            b.setEnabled(enabled)

    def _offsets_changed_elsewhere(self) -> None:
        self._load_overlay_controls()
        self._load_camera_controls()

    # ------------------------------------------------------------------
    # Hotkeys tab
    # ------------------------------------------------------------------

    def _build_hotkeys_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        box = QGroupBox("Global hotkeys (work while a game has focus)")
        form = QFormLayout(box)
        self.hk_enabled = QCheckBox("Enable global hotkeys")
        self.hk_enabled.toggled.connect(self._hotkeys_changed)
        form.addRow("", self.hk_enabled)
        self.hk_edits: dict[str, HotkeyEdit] = {}
        for key, label in HotkeySettings.ACTIONS:
            e = HotkeyEdit()
            e.hotkeyChanged.connect(self._hotkeys_changed)
            self.hk_edits[key] = e
            form.addRow(label, e)
        lay.addWidget(box)
        lay.addWidget(_hint("Click a button, then press the key combination you want. "
                            "Esc cancels, Delete clears. Presets cycle through built-in and "
                            "your own presets. The “Move crosshair” keys line up the "
                            "third-person aim point (see the Camera tab); in first person "
                            "they move the whole crosshair."))
        self.hk_status = _hint("")
        lay.addWidget(self.hk_status)
        lay.addStretch(1)
        return w

    def _load_hotkey_controls(self) -> None:
        h = self.ctl.settings.hotkeys
        with QSignalBlocker(self.hk_enabled):
            self.hk_enabled.setChecked(h.enabled)
        for key, edit in self.hk_edits.items():
            edit.setHotkey(getattr(h, key))

    def _hotkeys_changed(self, *_: Any) -> None:
        h = self.ctl.settings.hotkeys
        h.enabled = self.hk_enabled.isChecked()
        errors = []
        for key, edit in self.hk_edits.items():
            err = validate_hotkey(edit.hotkey())
            if err:
                errors.append(err)
                edit.setHotkey(getattr(h, key))
            else:
                setattr(h, key, edit.hotkey())
        self.ctl.hotkeys_changed()
        self._show_hook_status(extra=errors)
        self._load_camera_controls()  # refresh the hotkey names shown there

    def _show_hook_status(self, extra: list[str] | None = None) -> None:
        ok, reason = pynput_status()
        msgs = list(extra or []) + list(self.ctl.hooks.errors)
        if not ok:
            msgs.insert(0, "Global hotkeys, the dynamic crosshair and following the game's "
                           "camera keys need the “pynput” package "
                           f"and a supported desktop. Not available here: {reason}")
        text = "<br>".join(f"⚠ {m}" for m in msgs)
        self.hk_status.setText(text)
        self.dyn_status.setText(text)
        self.cam_status.setText(text)

    # ------------------------------------------------------------------

    def show_status(self, text: str) -> None:
        self.status_label.setText(text)

    def closeEvent(self, event) -> None:  # noqa: N802
        if self.ctl.editor_closing():
            event.ignore()
            self.hide()
        else:
            event.accept()
