"""Interactive local viewer for original DICOM images.

Usage:
    python view_dicom.py <dicom file or folder>

Controls:
    Right-button drag   window width (horizontal) and level (vertical)
    Toolbar             zoom, pan, save screenshot
    Left / Right        previous / next image in the same folder
    R                   reset zoom and window

Files are opened read-only. Patient identifiers are never displayed or logged.
"""

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pydicom
from pydicom.pixels import apply_modality_lut


def is_dicom(path):
    with open(path, "rb") as handle:
        return handle.read(132)[128:] == b"DICM"


def first_value(value):
    if isinstance(value, pydicom.multival.MultiValue):
        value = value[0]
    return float(value)


def load_image(path):
    """Return (pixels, view position, window or None, inverted)."""
    ds = pydicom.dcmread(path)
    pixels = ds.pixel_array
    view = str(ds.get("ViewPosition", ""))
    if ds.get("SamplesPerPixel", 1) != 1:
        return (pixels[0] if pixels.ndim == 4 else pixels), view, None, False
    if pixels.ndim == 3:
        pixels = pixels[0]
    pixels = np.asarray(apply_modality_lut(pixels, ds), dtype=np.float32)
    if "WindowCenter" in ds and "WindowWidth" in ds:
        window = (first_value(ds.WindowCenter), first_value(ds.WindowWidth))
    else:
        low, high = np.percentile(pixels, (0.5, 99.5))
        window = ((low + high) / 2, max(high - low, 1.0))
    return pixels, view, window, ds.get("PhotometricInterpretation") == "MONOCHROME1"


class Viewer:
    def __init__(self, files, index):
        self.files = files
        self.index = index
        self.drag_start = None
        # Free the keys used here from the default navigation shortcuts.
        for key in ("keymap.back", "keymap.forward", "keymap.home"):
            plt.rcParams[key] = []
        self.figure, self.axes = plt.subplots(figsize=(9, 9))
        self.figure.subplots_adjust(left=0.01, right=0.99, bottom=0.01, top=0.95)
        canvas = self.figure.canvas
        canvas.mpl_connect("key_press_event", self.on_key)
        canvas.mpl_connect("button_press_event", self.on_press)
        canvas.mpl_connect("motion_notify_event", self.on_motion)
        canvas.mpl_connect("button_release_event", self.on_release)
        self.show_current()

    def show_current(self):
        path = self.files[self.index]
        pixels, view, window, inverted = load_image(path)
        self.default_window = self.window = window
        self.axes.clear()
        self.axes.set_axis_off()
        self.image = self.axes.imshow(pixels, cmap="gray_r" if inverted else "gray")
        self.label = (f"{path.name}  [{self.index + 1}/{len(self.files)}]  "
                      f"{pixels.shape[1]} x {pixels.shape[0]}  {view}")
        toolbar = self.figure.canvas.toolbar
        if toolbar is not None:
            toolbar.update()
        self.apply_window()

    def apply_window(self):
        title = self.label
        if self.window is not None:
            level, width = self.window
            self.image.set_clim(level - width / 2, level + width / 2)
            title += f"  W {width:.0f} / L {level:.0f}"
        self.axes.set_title(title, fontsize=10)
        self.figure.canvas.draw_idle()

    def on_key(self, event):
        if event.key in ("left", "right"):
            step = 1 if event.key == "right" else -1
            self.index = (self.index + step) % len(self.files)
            self.show_current()
        elif event.key == "r":
            self.show_current()

    def on_press(self, event):
        toolbar = self.figure.canvas.toolbar
        busy = toolbar is not None and str(toolbar.mode) != ""
        if event.button == 3 and self.window is not None and not busy:
            self.drag_start = (event.x, event.y, *self.default_window, *self.window)

    def on_motion(self, event):
        if self.drag_start is None:
            return
        x, y, _, base_width, level, width = self.drag_start
        scale = base_width / 500
        self.window = (level - (event.y - y) * scale,
                       max(width + (event.x - x) * scale, 1.0))
        self.apply_window()

    def on_release(self, event):
        self.drag_start = None


def collect_files(target):
    folder = target if target.is_dir() else target.parent
    files = sorted(p for p in folder.iterdir() if p.is_file() and is_dicom(p))
    if target.is_dir():
        if not files:
            raise SystemExit("No DICOM files found in the folder.")
        return files, 0
    if target not in files:
        raise SystemExit("The file is not a DICOM file.")
    return files, files.index(target)


def main():
    parser = argparse.ArgumentParser(description="View original DICOM images.")
    parser.add_argument("path", type=Path, help="DICOM file or folder")
    args = parser.parse_args()
    if not args.path.exists():
        raise SystemExit("Path does not exist.")
    Viewer(*collect_files(args.path.resolve()))
    plt.show()


if __name__ == "__main__":
    main()
