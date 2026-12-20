"""Pure transformations for the supported 32-bit retail release."""
from hashlib import sha256
from pathlib import Path
import struct
import hotkeys

ASSETS = Path(__file__).resolve().parent / 'assets'
ORIGINAL = '20b887637fb15c9eca1b516812dd81552aad12c080e4d88328ab54a41cceeba4'
KEYS = '784d17a1a72f1e2a58bf873bfa2e91a55d4db35ee39d952a493f1b0e3f9794b0'
ATLAS = '880a88ae4e03af765beaf296100a52c424ef1d98f94fa017ae9576659b2722d7'
QM = '8460fed180fbbb5589a81f68c9d2e15678d9db343401f91588ebb2e86179fcdc'
DARK_QM = '41605efb853ddae2a4dd89b52225d2da227818c04329cbc7112ab30628e718e5'


def digest(data):
    return sha256(data).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def write32(data, offset, value):
    struct.pack_into('<I', data, offset, value)


def read32(data, offset):
    return struct.unpack_from('<I', data, offset)[0]


def delta(data, name):
    for line in (ASSETS / (name + '.txt')).read_text().splitlines():
        offset, value = line.split()
        i, payload = int(offset, 16), bytes.fromhex(value)
        require(i + len(payload) <= len(data), 'Invalid patch offset')
        data[i:i + len(payload)] = payload


def alerts(original):
    require(digest(original) == QM, 'Unsupported QM.EXE')
    data = bytearray(original)
    delta(data, 'alerts')
    require(digest(data) == DARK_QM, 'Alert patch failed verification')
    return bytes(data)


def skin(data):
    # Reserve the same display slots with or without the hotkey code.
    # Only raw offsets move. Existing virtual addresses are unchanged.
    pos = read32(data, 0x1b4)
    data[pos:pos] = bytes(0x2c2000 - pos)
    for offset in (0x9c, 0x180):
        write32(data, offset, 0x2c1b48)
    write32(data, 0x188, 0x2c1c00)
    for i, raw in enumerate((0x2c2000, 0x35d600, 0x35ea00, 0x3b5000)):
        write32(data, 0x1b4 + i * 40, raw)
    delta(data, 'skin')
    for pos, name in [(0x35eb80, 'headline'), (0x367f18, 'banner')]:
        pixels = (ASSETS / (name + '.bgr')).read_bytes()
        require(read32(data, pos + 20) == len(pixels), 'Unexpected bitmap size')
        data[pos + 40:pos + 40 + len(pixels)] = pixels


def icon(data, *, helper=False):
    # Reuse the PROGRAM group and RT_ICON 1. Keep all other resources intact.
    raw = read32(data, 0x204)
    image = (ASSETS / 'icon32.png').read_bytes()
    require(image[:8] == b'\x89PNG\r\n\x1a\n' and
            struct.unpack_from('>II', image, 16) == (32, 32), 'Bad icon')
    group = struct.pack('<HHHBBBBHHIH', 0, 1, 1, 32, 32, 0, 0, 1, 32, len(image), 1)
    # Both builds end .rsrc with the icon and group, followed by .rloc.
    start = 0xb0 if helper else 0x56214
    entry = 0x80 if helper else 0xf8
    rva = read32(data, 0x1fc)
    old_size = read32(data, 0x200)
    group_pos = (start + len(image) + 3) & ~3
    size = group_pos + len(group)
    aligned = (size + 511) & ~511
    require(old_size <= aligned <= read32(data, 0x224) - rva, 'Icon exceeds resource section')
    data[raw + start:raw + old_size] = bytes(aligned - start)
    data[raw + start:raw + start + len(image)] = image
    data[raw + group_pos:raw + size] = group
    write32(data, raw + entry + 4, len(image))
    write32(data, raw + entry + 16, rva + group_pos)
    write32(data, 0x10c, size)
    write32(data, 0x1f8, size)
    write32(data, 0x200, aligned)
    write32(data, 0x22c, raw + aligned)


def render(base, options):
    require(digest(base) == ORIGINAL, 'Unsupported WSR.EXE')
    data = bytearray(hotkeys.apply(base) if 'hotkeys' in options else base)
    if 'hotkeys' in options:
        require(digest(data) == KEYS, 'Hotkeys failed verification')
    if 'skin' in options:
        skin(data)
        if 'hotkeys' in options:
            require(digest(data) == ATLAS, 'Skin differs from Atlas')
    if 'icon' in options:
        icon(data)
    return bytes(data)
