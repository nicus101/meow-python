"""CircuitPython ST7789 display driver using built-in displayio & BusDisplay.

Uses zero external .mpy libraries:
- busio.SPI + fourwire.FourWire + busdisplay.BusDisplay
- displayio.Bitmap (indexed 32-color palette) + optional bitmaptools acceleration
- Compact built-in 5x7 bitmap font for crisp scaled text
"""

import displayio

try:
    from fourwire import FourWire
except ImportError:
    from displayio import FourWire

try:
    from busdisplay import BusDisplay
except ImportError:
    from displayio import Display as BusDisplay

try:
    import bitmaptools
except ImportError:
    bitmaptools = None

try:
    import supervisor
except ImportError:
    supervisor = None


def _release_displays():
    """Release any active display cleanly across CircuitPython 9/10/11+."""
    if supervisor is not None and hasattr(supervisor, "runtime"):
        rt_disp = getattr(supervisor.runtime, "display", None)
        if rt_disp is not None and hasattr(rt_disp, "deinit"):
            rt_disp.deinit()
            return
    if hasattr(displayio, "release_displays"):
        displayio.release_displays()


def build_init_sequence(inversion=True, bgr=False):
    """Build standard ST7789 command initialization sequence for BusDisplay."""
    madctl = 0x08 if bgr else 0x00
    inv_cmd = 0x21 if inversion else 0x20
    return (
        b"\x01\x80\x96"      # SWRESET + 150ms
        b"\x11\x80\xff"      # SLPOUT + 500ms
        b"\x3a\x81\x55\x0a"  # COLMOD 16-bit RGB565 + 10ms
        + bytes((0x36, 0x01, madctl))
        + bytes((inv_cmd, 0x00))
        + b"\x13\x80\x0a"    # NORON + 10ms
        b"\x29\x80\xff"      # DISPON + 500ms
    )


def rgb_tuple_to_hex(rgb):
    """Convert an (r, g, b) tuple to a 24-bit 0xRRGGBB integer."""
    r = max(0, min(255, int(rgb[0])))
    g = max(0, min(255, int(rgb[1])))
    b = max(0, min(255, int(rgb[2])))
    return (r << 16) | (g << 8) | b


# Compact 5x7 uppercase/digits/symbol bitmap font (each byte is a 5-bit row).
_FONT_5X7 = {
    " ": (0, 0, 0, 0, 0, 0, 0),
    "!": (4, 4, 4, 4, 4, 0, 4),
    "%": (25, 25, 2, 4, 8, 19, 19),
    "+": (0, 4, 4, 31, 4, 4, 0),
    "-": (0, 0, 0, 31, 0, 0, 0),
    ".": (0, 0, 0, 0, 0, 12, 12),
    "/": (1, 1, 2, 4, 8, 16, 16),
    ":": (0, 12, 12, 0, 12, 12, 0),
    "0": (14, 17, 19, 21, 25, 17, 14),
    "1": (4, 12, 4, 4, 4, 4, 14),
    "2": (14, 17, 1, 6, 8, 16, 31),
    "3": (30, 1, 1, 14, 1, 1, 30),
    "4": (2, 6, 10, 18, 31, 2, 2),
    "5": (31, 16, 30, 1, 1, 17, 14),
    "6": (6, 8, 16, 30, 17, 17, 14),
    "7": (31, 1, 2, 4, 8, 8, 8),
    "8": (14, 17, 17, 14, 17, 17, 14),
    "9": (14, 17, 17, 15, 1, 2, 12),
    "A": (14, 17, 17, 31, 17, 17, 17),
    "B": (30, 17, 17, 30, 17, 17, 30),
    "C": (14, 17, 16, 16, 16, 17, 14),
    "D": (28, 18, 17, 17, 17, 18, 28),
    "E": (31, 16, 16, 30, 16, 16, 31),
    "F": (31, 16, 16, 30, 16, 16, 16),
    "G": (14, 17, 16, 23, 17, 17, 15),
    "H": (17, 17, 17, 31, 17, 17, 17),
    "I": (14, 4, 4, 4, 4, 4, 14),
    "J": (7, 2, 2, 2, 2, 18, 12),
    "K": (17, 18, 20, 24, 20, 18, 17),
    "L": (16, 16, 16, 16, 16, 16, 31),
    "M": (17, 27, 21, 21, 17, 17, 17),
    "N": (17, 25, 21, 19, 17, 17, 17),
    "O": (14, 17, 17, 17, 17, 17, 14),
    "P": (30, 17, 17, 30, 16, 16, 16),
    "Q": (14, 17, 17, 17, 21, 18, 13),
    "R": (30, 17, 17, 30, 20, 18, 17),
    "S": (15, 16, 16, 14, 1, 1, 30),
    "T": (31, 4, 4, 4, 4, 4, 4),
    "U": (17, 17, 17, 17, 17, 17, 14),
    "V": (17, 17, 17, 17, 17, 10, 4),
    "W": (17, 17, 17, 21, 21, 27, 17),
    "X": (17, 17, 10, 4, 10, 17, 17),
    "Y": (17, 17, 10, 4, 4, 4, 4),
    "Z": (31, 1, 2, 4, 8, 16, 31),
}


class ST7789:
    """Indexed-color ST7789 canvas backed by CircuitPython BusDisplay."""

    def __init__(
        self,
        spi,
        width=320,
        height=170,
        dc=None,
        rst=None,
        cs=None,
        bl=None,
        rotation=90,
        colstart=35,
        rowstart=0,
        inversion=True,
        bgr=False,
        baudrate=40_000_000,
        num_colors=32,
    ):
        _release_displays()

        self.width = int(width)
        self.height = int(height)
        self.rotation = int(rotation)
        self.colstart = int(colstart)
        self.rowstart = int(rowstart)
        self.num_colors = int(num_colors)

        self.display_bus = FourWire(
            spi,
            command=dc,
            chip_select=cs,
            reset=rst,
            baudrate=baudrate,
        )
        init_seq = build_init_sequence(inversion=inversion, bgr=bgr)
        self.display = BusDisplay(
            self.display_bus,
            init_seq,
            width=self.width,
            height=self.height,
            colstart=self.colstart,
            rowstart=self.rowstart,
            rotation=self.rotation,
            backlight_pin=bl,
            auto_refresh=False,
        )

        self.bitmap = displayio.Bitmap(self.width, self.height, self.num_colors)
        self.palette = displayio.Palette(self.num_colors)
        self.tile_grid = displayio.TileGrid(self.bitmap, pixel_shader=self.palette)
        self.group = displayio.Group()
        self.group.append(self.tile_grid)
        self.display.root_group = self.group

    def set_color(self, idx, hex_color):
        """Assign a 24-bit 0xRRGGBB color to a palette index."""
        self.palette[idx] = hex_color & 0xFFFFFF

    def fill(self, idx):
        if bitmaptools is not None:
            bitmaptools.fill_region(self.bitmap, 0, 0, self.width, self.height, idx)
        else:
            self.bitmap.fill(idx)

    def pixel(self, x, y, idx):
        if 0 <= x < self.width and 0 <= y < self.height:
            self.bitmap[x, y] = idx

    def fill_rect(self, x, y, w, h, idx):
        if w <= 0 or h <= 0:
            return
        x0 = max(0, int(x))
        y0 = max(0, int(y))
        x1 = min(self.width, int(x + w))
        y1 = min(self.height, int(y + h))
        if x0 >= x1 or y0 >= y1:
            return
        if bitmaptools is not None:
            bitmaptools.fill_region(self.bitmap, x0, y0, x1, y1, idx)
        else:
            for py in range(y0, y1):
                for px in range(x0, x1):
                    self.bitmap[px, py] = idx

    def hline(self, x, y, w, idx):
        self.fill_rect(x, y, w, 1, idx)

    def vline(self, x, y, h, idx):
        self.fill_rect(x, y, 1, h, idx)

    def rect(self, x, y, w, h, idx):
        if w <= 0 or h <= 0:
            return
        self.hline(x, y, w, idx)
        self.hline(x, y + h - 1, w, idx)
        self.vline(x, y, h, idx)
        self.vline(x + w - 1, y, h, idx)

    def line(self, x0, y0, x1, y1, idx):
        ix0, iy0 = int(x0), int(y0)
        ix1, iy1 = int(x1), int(y1)
        if bitmaptools is not None:
            # Clamp endpoints strictly within bitmap bounds for bitmaptools.draw_line
            cx0 = max(0, min(self.width - 1, ix0))
            cy0 = max(0, min(self.height - 1, iy0))
            cx1 = max(0, min(self.width - 1, ix1))
            cy1 = max(0, min(self.height - 1, iy1))
            bitmaptools.draw_line(self.bitmap, cx0, cy0, cx1, cy1, idx)
            return

        dx = abs(ix1 - ix0)
        dy = -abs(iy1 - iy0)
        sx = 1 if ix0 < ix1 else -1
        sy = 1 if iy0 < iy1 else -1
        err = dx + dy
        while True:
            self.pixel(ix0, iy0, idx)
            if ix0 == ix1 and iy0 == iy1:
                break
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                ix0 += sx
            if e2 <= dx:
                err += dx
                iy0 += sy

    def text(self, text_str, x, y, idx, scale=1):
        """Render text using the built-in 5x7 font at integer scale."""
        sc = max(1, int(scale))
        cx = int(x)
        cy = int(y)
        advance = 6 * sc
        for raw_ch in text_str:
            ch = raw_ch.upper()
            glyph = _FONT_5X7.get(ch, _FONT_5X7[" "])
            for ry in range(7):
                bits = glyph[ry]
                if not bits:
                    continue
                py = cy + ry * sc
                for rx in range(5):
                    if (bits >> (4 - rx)) & 1:
                        self.fill_rect(cx + rx * sc, py, sc, sc, idx)
            cx += advance

    def set_backlight(self, level):
        """Set display brightness (accepts 0.0..1.0 float or 0..100 int)."""
        val = float(level)
        if val > 1.0:
            val = val / 100.0
        val = max(0.0, min(1.0, val))
        try:
            self.display.brightness = val
        except Exception:
            pass

    def show(self):
        """Push dirty bitmap regions to the ST7789 display."""
        self.display.refresh(minimum_frames_per_second=0)

    def deinit(self):
        """Release display and bus pins cleanly."""
        if hasattr(self.display, "deinit"):
            self.display.deinit()
