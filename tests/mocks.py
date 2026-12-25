"""Lightweight CPython mocks for CircuitPython core modules."""

import sys
import types


class _Clock:
    def __init__(self):
        self.now_ms = 0

    def advance(self, ms):
        self.now_ms = (self.now_ms + ms) & ((1 << 29) - 1)
        return self.now_ms


CLOCK = _Clock()


class MockPin:
    def __init__(self, num):
        self.num = num

    def __repr__(self):
        return f"MockPin({self.num})"


class MockDirection:
    INPUT = 0
    OUTPUT = 1


class MockPull:
    UP = 1
    DOWN = 2


class MockDigitalInOut:
    instances = {}

    def __init__(self, pin):
        self.pin = pin
        self.pin_num = pin.num if isinstance(pin, MockPin) else pin
        self.direction = MockDirection.INPUT
        self.pull = None
        self.value = True
        self.deinited = False
        MockDigitalInOut.instances[self.pin_num] = self

    def deinit(self):
        self.deinited = True


class MockTouchIn:
    values = {}
    raise_on_init = False

    def __init__(self, pin):
        if MockTouchIn.raise_on_init:
            raise ValueError("TouchIn unsupported in mock")
        self.pin = pin
        self.pin_num = pin.num if isinstance(pin, MockPin) else pin
        if self.pin_num not in MockTouchIn.values:
            MockTouchIn.values[self.pin_num] = 20000
        self.deinited = False

    @property
    def raw_value(self):
        return MockTouchIn.values[self.pin_num]

    def deinit(self):
        self.deinited = True


class MockSPI:
    def __init__(self, clock=None, MOSI=None, MISO=None):
        self.clock = clock
        self.MOSI = MOSI
        self.MISO = MISO


class MockFourWire:
    def __init__(self, spi, command=None, chip_select=None, reset=None, baudrate=24_000_000):
        self.spi = spi
        self.command = command
        self.chip_select = chip_select
        self.reset = reset
        self.baudrate = baudrate


class MockBusDisplay:
    instances = []

    def __init__(
        self,
        display_bus,
        init_sequence,
        width=0,
        height=0,
        colstart=0,
        rowstart=0,
        rotation=0,
        backlight_pin=None,
        auto_refresh=True,
    ):
        self.display_bus = display_bus
        self.init_sequence = bytes(init_sequence)
        self.width = width
        self.height = height
        self.colstart = colstart
        self.rowstart = rowstart
        self.rotation = rotation
        self.backlight_pin = backlight_pin
        self.auto_refresh = auto_refresh
        self.brightness = 1.0
        self.root_group = None
        self.refresh_count = 0
        MockBusDisplay.instances.append(self)

    def refresh(self, target_frames_per_second=60, minimum_frames_per_second=1):
        self.refresh_count += 1


class MockBitmap:
    def __init__(self, width, height, value_count):
        self.width = width
        self.height = height
        self.value_count = value_count
        self.data = bytearray(width * height)

    def __setitem__(self, pos, value):
        x, y = pos
        if not (0 <= x < self.width and 0 <= y < self.height):
            raise IndexError(f"Bitmap index out of range: {(x, y)}")
        self.data[y * self.width + x] = value

    def __getitem__(self, pos):
        x, y = pos
        return self.data[y * self.width + x]

    def fill(self, value):
        self.data[:] = bytes([value]) * len(self.data)


class MockPalette:
    def __init__(self, color_count):
        self.colors = [0] * color_count

    def __setitem__(self, idx, color):
        self.colors[idx] = color

    def __getitem__(self, idx):
        return self.colors[idx]


class MockTileGrid:
    def __init__(self, bitmap, pixel_shader=None):
        self.bitmap = bitmap
        self.pixel_shader = pixel_shader


class MockGroup(list):
    pass


class MockNeoPixelWrite:
    def __init__(self):
        self.writes = []

    def __call__(self, pin, buf):
        pin_num = pin.pin_num if hasattr(pin, "pin_num") else pin
        self.writes.append((pin_num, bytes(buf)))


NEOPIXEL_WRITE = MockNeoPixelWrite()


class MockAPInfo:
    def __init__(self, ssid="TestWiFi", rssi=-52):
        self.ssid = ssid
        self.rssi = rssi


class MockWifiRadio:
    def __init__(self):
        self.connected = False
        self.ap_info = None
        self.next_rssi = -52
        self.connect_calls = []

    def connect(self, ssid, password=None):
        self.connect_calls.append((ssid, password))
        self.connected = True
        self.ap_info = MockAPInfo(ssid=ssid, rssi=self.next_rssi)


class MockAddress:
    def __init__(self, raw):
        self.address_bytes = bytes(raw)


class MockScanEntry:
    def __init__(self, addr, rssi):
        self.address = MockAddress(addr)
        self.rssi = rssi


class MockUUID:
    def __init__(self, value):
        self.value = value


class MockAttribute:
    NO_ACCESS = 0
    OPEN = 1
    ENCRYPT_NO_MITM = 2


class MockDescriptor:
    def __init__(self, char, uuid, **kwargs):
        self.char = char
        self.uuid = uuid
        self.kwargs = kwargs

    @classmethod
    def add_to_characteristic(cls, char, uuid, **kwargs):
        desc = cls(char, uuid, **kwargs)
        char.descriptors.append(desc)
        return desc


class MockCharacteristic:
    READ = 0x02
    WRITE_NO_RESPONSE = 0x04
    WRITE = 0x08
    NOTIFY = 0x10

    def __init__(self, service, uuid, **kwargs):
        self.service = service
        self.uuid = uuid
        self.kwargs = kwargs
        self.descriptors = []

    @classmethod
    def add_to_service(cls, service, uuid, **kwargs):
        ch = cls(service, uuid, **kwargs)
        service.characteristics.append(ch)
        return ch


class MockService:
    instances = []

    def __init__(self, uuid, secondary=False):
        self.uuid = uuid
        self.secondary = secondary
        self.characteristics = []
        MockService.instances.append(self)


class MockConnection:
    def __init__(self, connected=True, paired=False):
        self.connected = connected
        self.paired = paired
        self.pair_calls = 0
        self.disconnected = False

    def pair(self, bond=True):
        self.pair_calls += 1
        self.paired = True

    def disconnect(self):
        self.connected = False
        self.disconnected = True


class MockBleAdapter:
    def __init__(self):
        self.entries = []
        self.stop_calls = 0
        self.scan_calls = 0
        self.advertising = False
        self.adv_data = None
        self.scan_resp = None
        self.connections = []
        self.erase_bonding_calls = 0
        self.name = ""

    def start_scan(self, **kwargs):
        self.scan_calls += 1
        return list(self.entries)

    def stop_scan(self):
        self.stop_calls += 1

    def start_advertising(self, data, scan_response=None, connectable=True, interval=0.1):
        self.advertising = True
        self.adv_data = bytes(data)
        self.scan_resp = bytes(scan_response) if scan_response is not None else None

    def stop_advertising(self):
        self.advertising = False

    def erase_bonding(self):
        self.erase_bonding_calls += 1


MOCK_NVM = bytearray(64)


WIFI_RADIO = MockWifiRadio()
BLE_ADAPTER = MockBleAdapter()


def _fill_region(bmp, x1, y1, x2, y2, value):
    if x1 < 0 or y1 < 0 or x2 > bmp.width or y2 > bmp.height:
        raise ValueError("fill_region out of bounds")
    for y in range(y1, y2):
        row_start = y * bmp.width
        for x in range(x1, x2):
            bmp.data[row_start + x] = value


def _draw_line(bmp, x0, y0, x1, y1, value):
    if not (0 <= x0 < bmp.width and 0 <= y0 < bmp.height and 0 <= x1 < bmp.width and 0 <= y1 < bmp.height):
        raise ValueError("draw_line out of bounds")
    dx = abs(x1 - x0)
    dy = -abs(y1 - y0)
    sx = 1 if x0 < x1 else -1
    sy = 1 if y0 < y1 else -1
    err = dx + dy
    while True:
        bmp[x0, y0] = value
        if x0 == x1 and y0 == y1:
            break
        e2 = 2 * err
        if e2 >= dy:
            err += dy
            x0 += sx
        if e2 <= dx:
            err += dx
            y0 += sy


def reset_mocks():
    CLOCK.now_ms = 0
    MockDigitalInOut.instances.clear()
    MockTouchIn.values.clear()
    MockTouchIn.raise_on_init = False
    MockBusDisplay.instances.clear()
    NEOPIXEL_WRITE.writes.clear()
    WIFI_RADIO.connected = False
    WIFI_RADIO.ap_info = None
    WIFI_RADIO.next_rssi = -52
    WIFI_RADIO.connect_calls.clear()
    BLE_ADAPTER.entries.clear()
    BLE_ADAPTER.stop_calls = 0
    BLE_ADAPTER.scan_calls = 0
    BLE_ADAPTER.advertising = False
    BLE_ADAPTER.adv_data = None
    BLE_ADAPTER.scan_resp = None
    BLE_ADAPTER.connections.clear()
    BLE_ADAPTER.erase_bonding_calls = 0
    BLE_ADAPTER.name = ""
    MockService.instances.clear()
    MOCK_NVM[:] = b"\x00" * len(MOCK_NVM)


def install_mocks():
    """Install CircuitPython mock modules into sys.modules."""
    board_mod = types.ModuleType("board")
    for i in range(49):
        setattr(board_mod, f"IO{i}", MockPin(i))
    sys.modules["board"] = board_mod

    mc_mod = types.ModuleType("microcontroller")
    mc_pin = types.SimpleNamespace(**{f"GPIO{i}": MockPin(i) for i in range(49)})
    mc_mod.pin = mc_pin
    mc_mod.nvm = MOCK_NVM
    sys.modules["microcontroller"] = mc_mod

    busio_mod = types.ModuleType("busio")
    busio_mod.SPI = MockSPI
    sys.modules["busio"] = busio_mod

    digitalio_mod = types.ModuleType("digitalio")
    digitalio_mod.Direction = MockDirection
    digitalio_mod.Pull = MockPull
    digitalio_mod.DigitalInOut = MockDigitalInOut
    sys.modules["digitalio"] = digitalio_mod

    touchio_mod = types.ModuleType("touchio")
    touchio_mod.TouchIn = MockTouchIn
    sys.modules["touchio"] = touchio_mod

    npw_mod = types.ModuleType("neopixel_write")
    npw_mod.neopixel_write = NEOPIXEL_WRITE
    sys.modules["neopixel_write"] = npw_mod

    displayio_mod = types.ModuleType("displayio")
    displayio_mod.Bitmap = MockBitmap
    displayio_mod.Palette = MockPalette
    displayio_mod.TileGrid = MockTileGrid
    displayio_mod.Group = MockGroup
    displayio_mod.release_displays = lambda: None
    sys.modules["displayio"] = displayio_mod

    fourwire_mod = types.ModuleType("fourwire")
    fourwire_mod.FourWire = MockFourWire
    sys.modules["fourwire"] = fourwire_mod

    busdisplay_mod = types.ModuleType("busdisplay")
    busdisplay_mod.BusDisplay = MockBusDisplay
    sys.modules["busdisplay"] = busdisplay_mod

    bmptools_mod = types.ModuleType("bitmaptools")
    bmptools_mod.fill_region = _fill_region
    bmptools_mod.draw_line = _draw_line
    sys.modules["bitmaptools"] = bmptools_mod

    sup_mod = types.ModuleType("supervisor")
    sup_mod.ticks_ms = lambda: CLOCK.now_ms
    sys.modules["supervisor"] = sup_mod

    wifi_mod = types.ModuleType("wifi")
    wifi_mod.radio = WIFI_RADIO
    sys.modules["wifi"] = wifi_mod

    bleio_mod = types.ModuleType("_bleio")
    bleio_mod.adapter = BLE_ADAPTER
    bleio_mod.UUID = MockUUID
    bleio_mod.Attribute = MockAttribute
    bleio_mod.Service = MockService
    bleio_mod.Characteristic = MockCharacteristic
    bleio_mod.Descriptor = MockDescriptor
    sys.modules["_bleio"] = bleio_mod
