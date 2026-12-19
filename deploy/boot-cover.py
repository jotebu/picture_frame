"""Bridge the Wayland session startup until the local player has its artwork."""
import time
import threading
import os
import fcntl
from pathlib import Path

started = time.monotonic()

# The labwc autostart and the service fallback can race. Only draw once.
if __name__ == "__main__":
    lock = open(Path(os.environ["XDG_RUNTIME_DIR"]) / "frame-cover.lock", "a")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise SystemExit(0)

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("GtkLayerShell", "0.1")
from gi.repository import Gdk, GLib, Gtk, GtkLayerShell as Layer
import cairo


def close():
    Gtk.main_quit()
    return False


def watch():
    import urllib.request
    while time.monotonic() - started < 60:
        try:
            with urllib.request.urlopen("http://127.0.0.1:8080/boot-status", timeout=1) as r:
                if float(r.read(64)) >= started:
                    GLib.timeout_add(180, close)
                    return
        except (OSError, ValueError):
            pass
        time.sleep(0.12)


def paint(widget, ctx):
    w, h = widget.get_allocated_width(), widget.get_allocated_height()
    scale = min(w / image.get_width(), h / image.get_height())
    ctx.set_source_rgb(0.008, 0.055, 0.216)
    ctx.paint()
    ctx.translate((w - scale*image.get_width())/2, (h - scale*image.get_height())/2)
    ctx.scale(scale, scale)
    ctx.set_source_surface(image, 0, 0)
    ctx.paint()
    return True


if __name__ == "__main__":
    if not Layer.is_supported():
        raise SystemExit(0)
    image = cairo.ImageSurface.create_from_png(str(Path(__file__).resolve().parents[1] / "web/boot.png"))
    win = Gtk.Window()
    Layer.init_for_window(win)
    Layer.set_layer(win, Layer.Layer.OVERLAY)
    Layer.set_exclusive_zone(win, -1)
    for edge in (Layer.Edge.TOP, Layer.Edge.RIGHT, Layer.Edge.BOTTOM, Layer.Edge.LEFT):
        Layer.set_anchor(win, edge, True)
    win.connect("draw", paint)
    win.realize()
    win.get_window().set_cursor(Gdk.Cursor.new_for_display(win.get_display(), Gdk.CursorType.BLANK_CURSOR))
    win.connect("map-event", lambda w, e: w.get_window().set_cursor(
        Gdk.Cursor.new_for_display(w.get_display(), Gdk.CursorType.BLANK_CURSOR)))
    win.show_all()
    GLib.timeout_add_seconds(60, close)
    threading.Thread(target=watch, daemon=True).start()
    Gtk.main()
