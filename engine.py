"""Pure transformations for the supported 32-bit retail release."""
from hashlib import sha256
from pathlib import Path
import struct
import hotkeys
from palette import THEMES

PRESS_FACE = b'PT Serif'  # Grayscale coverage at 12px under CrossOver
ASSETS = Path(__file__).resolve().parent / 'assets'
ORIGINAL = '20b887637fb15c9eca1b516812dd81552aad12c080e4d88328ab54a41cceeba4'
KEYS = '42ae607fa3abe10d2052d9a4ed2e09f3852b1de61b0610ce558fe9198e4b0958'
LEGACY_KEYS = '784d17a1a72f1e2a58bf873bfa2e91a55d4db35ee39d952a493f1b0e3f9794b0'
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


def alerts(original, theme='dark'):
    require(digest(original) == QM, 'Unsupported QM.EXE')
    data = bytearray(original)
    delta(data, 'alerts')
    require(digest(data) == DARK_QM, 'Alert patch failed verification')
    helper_font(data, 0x119e, 0x7340, 0x7380, 0x409248, 0x6cd1)
    if theme == 'light':
        # The alert helper shares one font between its message and OK button.
        write32(data, 0x7390, 400)
        data[0x739c:0x73bc] = PRESS_FACE.ljust(32, b'\0')
    c = THEMES[theme]
    recolor(data, [(0x1aac,'eef4fa',c['text']), (0x1d66,'20303d',c['face']),
                   (0x2096,'141d26',c['base'])])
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


def render(base, options, theme='dark'):
    require(digest(base) == ORIGINAL, 'Unsupported WSR.EXE')
    data = bytearray(hotkeys.apply(base) if 'hotkeys' in options else base)
    if 'hotkeys' in options:
        require(digest(data) == LEGACY_KEYS, 'Hotkeys failed verification')
    if 'skin' in options:
        skin(data)
        if 'hotkeys' in options:
            require(digest(data) == ATLAS, 'Skin differs from Atlas')
        theme_fonts(data, theme)
        dashboard_inputs(data)
        themed_text(data)
        apply_palette(data, theme)
        ownership_labels(data, theme)
        standard_buttons(data)
        symbol_border(data)
        monthly_charts(data)
        dashboard_layout(data, 'hotkeys' in options)
        dashboard_text(data, 'hotkeys' in options)
    if 'hotkeys' in options:
        hotkeys.quick_search(data)
    if 'skin' in options:
        input_font(data)
        secondary_fonts(data)
        if theme == 'light':
            newspaper_dashboard(data, 'hotkeys' in options)
            secondary_windows(data)
    if 'icon' in options:
        icon(data)
    if 'skin' in options and theme == 'light':
        dashboard_accents(data)
    return bytes(data)


STATUS_FIELDS = (0x2b80, 0x2c4b, 0x2d14, 0x2d8e)


def dashboard_accents(data):
    # The hotkey build fills .text up to .data. Append a read/execute-only
    # paint section after icon installation, leaving every original RVA intact.
    code = bytes.fromhex((ASSETS / 'gazette.txt').read_text())
    require(data[0x86:0x88] == b'\x05\0' and data[0x240:0x268] == bytes(40)
            and read32(data, 0xd0) == 0x3eb000 and len(data) % 512 == 0
            and read32(data, 0x22c) + read32(data, 0x228) == len(data)
            and len(code) == 2006, 'Unexpected paint section layout')
    data[0x86] = 6
    write32(data, 0x9c, read32(data, 0x9c) + 2048)
    write32(data, 0xd0, 0x3ec000)
    struct.pack_into('<8s8I', data, 0x240, b'.paint', len(code), 0x3eb000,
                     2048, len(data), 0, 0, 0, 0x60000020)
    data.extend(code.ljust(2048, b'\0'))

    # Extend only our GDI descriptor. Preserve the viewport IAT slot and
    # use the next one for ExcludeClipRect. Names live at .paint + 960.
    link = read32(data, 0x1dc)
    descriptor = link + read32(data, 0x104) - 40
    require(read32(data, descriptor) == 0x3613d0 and
            read32(data, descriptor+16) == 0x3613d8 and
            read32(data, link+0x1398) == 0, 'Unexpected GDI import layout')
    write32(data, descriptor, 0x3eb3c0)
    data[link+0x13d8:link+0x13e4] = code[960:972]

    # Reuse the initial label setup call and skip the decorative news
    # frame. Restore the original push of list ID 205 in its place.
    require(data[0x2c1e26:0x2c1e2b] == bytes.fromhex('e885ffffff') and
            data[0x4cdc:0x4ce1] == bytes.fromhex('e91fd42b00'),
            'Unexpected dashboard display setup')
    write32(data, 0x2c1e27, 0x7eb300 - 0x6c2a2b)
    struct.pack_into('<BI', data, 0x4cdc, 104, 205)

    # Only the report list color return. Add four dialog units to the
    # right margin of the list to accommodate its five-pixel text inset.
    require(data[0x175e6:0x175eb] == bytes.fromhex('e9a6010000') and
            data[0x16c66:0x16c6d] == bytes.fromhex('81c08d01000050'),
            'Unexpected report list display layout')
    write32(data, 0x175e7, 0x7eb600 - 0x4181eb)
    write32(data, 0x16c68, 401)

    # Commodity selection field 540 uses ink on salmon. Only its dialog's
    # color return branches to the disabled button painter in .paint.
    control_colors(data, 0x2277d8, 0, 22, 19, 32)
    require(data[0x227841:0x227846] == bytes.fromhex('e986020000'),
            'Unexpected commodity color return')
    write32(data, 0x227842, 0x7eb400 - 0x628446)

    # Only the dashboard WM_CTLCOLOR return path. The default Go button
    # keeps its original class, style, ID and input handlers.
    require(data[0x83f0:0x83f5] == bytes.fromhex('e94b9d2b00')
            and data[0x2c217f:0x2c2181] == b'\x6a\x0f', 'Unexpected color handler')
    write32(data, 0x83f1, 0x7eb000 - 0x408ff5)
    data[0x2c2180] = 16  # balance sheet inset fill matches the returned brush
    # Industry Group is a separate static. Keep its full-width background
    # and mnemonic, changing SS_CENTER to SS_LEFT with an inset at paint time.
    require(data[0x6d076:0x6d07b] == bytes.fromhex('6801000050'),
            'Unexpected industry heading style')
    data[0x6d077] = 0
    for site in STATUS_FIELDS:
        style = 0x50400281 if site == 0x2c4b else 0x50400201
        require(data[site] == 104 and read32(data, site+1) == style,
                'Unexpected status field')
        data[site+3] = 0 if site in (0x2b80, 0x2d14) else 0x80  # shared divider


def theme_fonts(data, theme):
    # The skin already assigns labels and values to slot 6, news and the
    # Quote of the Day to slot 8, and headings and buttons to slot 0.
    # Only Moon redirects the dashboard label loop to the bold slot.
    require(data[0x2c1dc2:0x2c1dc5] == bytes.fromhex('8b5b18'),
            'Unexpected dashboard font lookup')
    for slot, face, weight in ((0x2c1d06, b'Arial', 700),
                               (0x2c1e40, b'Tahoma', 400),
                               (0x2c1ec0, b'Arial', 400)):
        expected = struct.pack('<5i8B32s', -12,0,0,0,weight,0,0,0,1,0,0,4,0,face)
        require(data[slot:slot+60] == expected, 'Unexpected skin font descriptor')
        # Preserve the stock fallback after LOGFONTA and leave Menlo alone.
        if theme == 'light':
            # Retain ANTIALIASED_QUALITY (4), avoiding subpixel color fringes.
            data[slot+28:slot+60] = PRESS_FACE.ljust(32, b'\0')
        else:
            data[slot:slot+60] = data[0x2c1d06:0x2c1d42]
    if theme == 'dark':
        data[0x2c1dc4] = 0


# PUSH style operands for the six Research buttons and Go.
NATIVE_BUTTONS = (0x3364, 0x33d3, 0x343f, 0x34ab, 0x3574, 0x35e3, 0x4c8e)
# Other, Transactions, Quick Search, quote actions and the ticker switch.
STATIC_BUTTONS = (0x2e5d, 0x2eca, 0x2f37, 0x2fa4, 0x3077, 0x30e1, 0x314b, 0x31b5,
                  0x321f, 0x3289, 0x45be, 0x462b, 0x4698, 0x4708, 0x4778, 0x47e8,
                  0x4858, 0x48c8, 0x4938, 0x4a1a, 0x4a8a, 0x4afa, 0x4d72)
FIELD_EDGES = (0x37e2, 0x3820, 0x385e, 0x389c, 0x38da, 0x3ae0, 0x3b1b, 0x3b8f,
               0x3c15, 0x3d31, 0x3e0d, 0x3ee3, 0x3fb9, 0x4092, 0x4171, 0x4250,
               0x432f, 0x4408, 0x44e7)
GROUP_HEADINGS = (0x53aa, 0x562a, 0x5992, 0x5a06, 0x5a7a, 0x61ba, 0x6d0e, 0x721d)
QUOTE_NAMES = (0x1dc4c6, 0x1dca17, 0x1dd7a5)
QUOTE_PRICES = (0x1dc0ee, 0x1dcac1, 0x1dd84f)


def newspaper_dashboard(data, shortcuts):
    # Use existing padding after Quick Search or in the unused shortcut area.
    # No new sections, imports or controls.
    target = 0x2c2358 if shortcuts else 0x2c1600
    code = bytearray.fromhex((ASSETS / 'newspaper.txt').read_text())
    require(len(code) == 223 and read32(code, 9) == 0x11223344,
            'Unexpected newspaper paint helper')
    write32(code, 9, 0x760000 - (target + 0x400c00 + 6))
    # Keep the label code after the chart painter and its ID list directly
    # before the existing font loop. Do not extend the PE sections.
    for dest, block in ((target, code[:168]), (0x2c20da, code[168:206]),
                        (0x2c1d9e, code[206:])):
        require(data[dest:dest+len(block)] == bytes(len(block)), 'Occupied display padding')
        data[dest:dest+len(block)] = block

    # Standard push buttons and clickable static controls both use the
    # WindowFrame color. Preserve tab stops, default button and SS_NOTIFY.
    for site in NATIVE_BUTTONS:
        style = 0x58010001 if site == 0x4c8e else 0x58010000
        require(data[site] == 104 and read32(data, site+1) == style,
                'Unexpected native button')
        data[site+2] |= 0x80  # BS_FLAT
    for site in STATIC_BUTTONS:
        style = read32(data, site+1)
        require(data[site] == 104 and style in (0x58400101, 0x58400301, 0x50400101),
                'Unexpected static button')
        data[site+3] = 0x80  # WS_BORDER replaces WS_DLGFRAME
    # Single-line quote actions use native vertical centering like Chart
    # and Cheat. The two-line actions use the paint inset instead.
    for site in (0x4a1a, 0x4a8a, 0x4afa):
        require(read32(data, site+1) == 0x50800101, 'Unexpected quote action')
        data[site+2] |= 2  # SS_CENTERIMAGE
    # A one-pixel frame gives the two-line captions an extra pixel per side.
    require(data[0x2c21b4:0x2c21b8] == bytes.fromhex('6a036a00'), 'Unexpected caption inset')
    data[0x2c21b5] = 4
    # Native group boxes keep their etched style. Their frame matches the
    # strip, so only the top rule contrasts with the caption background.
    for pos in GROUP_HEADINGS:
        site = pos+4
        require(data[site:site+7] == bytes([0x90])*7, 'Unexpected heading paint site')
        struct.pack_into('<BBBi', data, site, 106, int(pos == 0x721d), 0xe8, target-site-7)
    # A single static edge replaces the sunken client edge on display-only
    # values. Leave the stock edit, ticker, and combo box alone.
    for site in FIELD_EDGES:
        require(data[site:site+5] == bytes.fromhex('6800020000'), 'Unexpected field edge')
        write32(data, site+1, 0x20000)
    # The shared face still supplies section strips. Paper is slot 0.
    require(data[0x4e9f:0x4ea9] == bytes.fromhex('c78568ffffff20000000'),
            'Unexpected dashboard button background')
    data[0x4ea5] = 0
    for pos in (0x569e, 0x5712, 0x7291, 0x7305, 0x7379):
        control_colors(data, pos, 14, 32, 14, 0)
    # Match the native caption fill to the strip. Industry (121) is a
    # standalone static, so its caption brush alone covers its full width.
    for pos in (*GROUP_HEADINGS, 0x6c9a):
        for delta, table in ((33, 0x6c3f8c), (66, 0x6c3f18)):
            site = pos + delta
            require(data[site-1:site+6] == struct.pack('<BBBI', 106, 0, 187, table),
                    'Unexpected caption brush or color')
            data[site] = 32
    # Button 249 has a dedicated color block. Use white on selection teal
    # for both captions. Leave the scrolling text (123) in Menlo.
    control_colors(data, 0x5336, 14, 32, 15, 9)
    require(data[0x2c1de8:0x2c1df4] == bytes.fromhex('6a00536a3050ff95a9dc0900'),
            'Unexpected label font loop')
    struct.pack_into('<Bi', data, 0x2c1de8, 0xe9, 0x2c20da-0x2c1ded)
    # Quote names begin at x=507, prices at 617. Keep one dialog unit
    # between columns. Long words can clip but never wrap onto a hidden row.
    for site in (0x1dc493, 0x1dc9dd, 0x1dd76b):
        style = b'\x6a\x00' if site == 0x1dc493 else bytes.fromhex('6800010050')
        require(data[site-1:site+3+len(style)] == bytes.fromhex('6a686a0a') + style,
                'Unexpected quote name geometry')
        data[site] = 109
        data[site+4] = 12  # SS_LEFTNOWORDWRAP, preserve SS_NOTIFY

    # Only the WM_SETFONT operands.
    for site, old, new in [(0x4d2d, 8, 0),
                           *((i, 7, 0) for i in QUOTE_NAMES),
                           *((i, 7, 0) for i in QUOTE_PRICES)]:
        require(data[site-4:site+6] == struct.pack('<6BI', 80,106,48,106,old,187,0x6c4000),
                'Unexpected news or quote font')
        data[site] = new


# Native button style operands, limited to the reviewed dialogs.
TRANSACTION_BUTTONS = (0x14b0b, 0x14b91, 0x14c24, 0x14cb7, 0x14d4a, 0x14dd5,
                       0x14e60, 0x14eee, 0x14f7c, 0x1500a, 0x15098, 0x15126,
                       0x151b4, 0x15242, 0x152d0, 0x154bb, 0x15531, 0x155a7)
REPORT_BUTTONS = (0x169f7, 0x16ab3, 0x16e85, 0x16f22)
CHART_BUTTONS = (0x21433f, 0x21467d)
COMMODITY_BUTTONS = (0x2270ec, 0x227158, 0x2271c4, 0x227230, 0x22729c,
                     0x227352, 0x2273c1, 0x227430)


def secondary_windows(data):
    for site in (*TRANSACTION_BUTTONS, *REPORT_BUTTONS, *CHART_BUTTONS, *COMMODITY_BUTTONS):
        style = 0x50010001 if site in (0x15531, 0x16e85, 0x16f22) else 0x50010000
        require(data[site] == 104 and read32(data, site+1) == style,
                f'Unexpected secondary button at {site:#x}')
        data[site+2] |= 0x80  # BS_FLAT, keep default and tab flags

    # Static advice title and report recommendation. Keep the latter's
    # notification flag and all recommendation-dependent captions.
    for site, old in ((0x1533f, 0x50400001), (0x16927, 0x50400101)):
        require(data[site] == 104 and read32(data, site+1) == old,
                'Unexpected secondary caption')
        write32(data, site+1, (old & ~0x400000) | 0x800200)
    control_colors(data, 0x15ae2, 14, 0, 14, 32)  # shaded advice heading

    # Light paper for the advice edit and shared fixed-pitch report list.
    for site in (0x15448, 0x16c77):
        require(data[site:site+5] == bytes.fromhex('6800020000'), 'Unexpected text edge')
        write32(data, site+1, 0x20000)  # WS_EX_STATICEDGE
    for site in (0x15a2f, 0x15a4b, 0x15a67, 0x15a7a):
        require(data[site:site+10] == bytes.fromhex('c78574ffffff20000000'),
                'Unexpected advice color')
        data[site+6] = 0
    for site, table in ((0x175ad, 0x6c3f8c), (0x175ce, 0x6c3f18)):
        require(data[site-1:site+6] == struct.pack('<BBBI', 106, 32, 187, table),
                'Unexpected report background')
        data[site] = 0


def dashboard_layout(data, shortcuts):
    # Captions are length-prefixed as well as NUL-terminated.
    for pos in (0x2c705c, 0x2c7074, 0x2c708c, 0x2c70a4, 0x2c70b8,
                0x2c7104, 0x2c711c, 0x2c7134, 0x2c714c):
        pos += 512  # monthly_charts inserts one block before .data
        size = read32(data, pos-4)
        label = data[pos:pos+size].rstrip(b'.')
        require(0 < len(label) < size < 24, 'Unexpected dashboard label')
        write32(data, pos-4, len(label))
        data[pos:pos+size] = label.ljust(size, b'\0')

    def pushes(*args):
        return b''.join(struct.pack('BB', 106, n) if n < 128 else
                        struct.pack('<BI', 104, n) for n in args)

    def rect(old, new):
        before, after = pushes(*old), pushes(*new)
        start, end = 0x2b00, 0x4e00
        require(data.count(before, start, end) == 1 and len(before) == len(after),
                f'Unexpected dashboard rectangle {old}')
        pos = data.index(before, start, end)
        data[pos:pos+len(before)] = after

    # The four single-line status fields above the headlines use SS_CENTER.
    # Add SS_CENTERIMAGE for vertical alignment, retaining Player's SS_NOPREFIX.
    for x, y, style in [(147,133,0x50400001), (323,133,0x50400001),
                        (147,148,0x50400001), (323,148,0x50400081)]:
        rect((x,y,173,15,style), (x,y,173,15,style | 0x200))

    # Quick Search button 132 has room for CRLF in its caption record.
    # The earnings prefix is followed by either ": " or the release-date
    # fallback. Keep the word separator only in the latter case.
    for pos, old, new in [
            (0x2c75a0, b'List Put and Call Options', b'List Put and\r\nCall Options'),
            (0x2e2534, b'Next Earnings ', b'Next Earnings'),
            (0x2e2548, b'Release Date: N/A', b' Release Date: N/A'),
            (0x2c7090, b'Player:  ', b'Player: '),
            (0x2d176c, b'Transactions Remaining:  ', b'Transactions Remaining: '),
            (0x2c70b8, b'Transactions Remaining:  5', b'Transactions Remaining: 5')]:
        size = max(len(old), len(new)) + 1
        require(read32(data, pos-4) == len(old) and
                data[pos:pos+size] == old.ljust(size, b'\0'), 'Unexpected dashboard caption')
        write32(data, pos-4, len(new))
        data[pos:pos+size] = new.ljust(size, b'\0')

    # Dialog units. Leave five units inside each frame and three between
    # buttons. Give the spare vertical space to the button faces.
    for xs, widths, left in [((152,221,288), (67,64,64), 152),
                             ((376,445,515), (67,64,59), 373)]:
        for col, (x, w) in enumerate(zip(xs, widths)):
            for y, top in [(86,86), (108,107)]:
                rect((x,y,w,17), (left+69*col,top,66 if col < 2 else 65,18))
    for x, left in [(600,597), (632,630)]:
        for y, h, top, height in [(83,22,85,22), (108,17,110,15)]:
            rect((x,y,29,h), (left,top,30,height))
    for col, x in enumerate((280,352,424)):
        for row, y in enumerate((301,332,363)):
            rect((x,y,69,22), (280+71*col,302+29*row,69 if col == 2 else 68,26))
    for x, w, left, width in [(505,82,506,81), (590,35,590,34), (628,35,627,34)]:
        rect((x,149,w,13), (left,148,width,13))

    for y in (207,222,236,251,266):
        rect((5,y,61,12), (8,y,56,12))
        rect((67,y,72,12), (67,y,70,12))
    rect((5,86,135,12), (8,86,129,12))
    for y in (101,116,130,145):
        rect((5,y,67,12), (8,y,62,12))
        if y != 101:
            rect((73,y,67,12), (73,y,64,12))
    # Center Controlled By vertically, retaining SS_NOTIFY and SS_NOPREFIX.
    rect((73,130,64,12,0x50000181), (73,130,64,12,0x50000381))
    rect((73,101,42,12), (73,101,39,12))
    rect((117,101,24,14), (115,101,22,12))

    # SS_RIGHT keeps variable-width leading spaces away from the decimal
    # column. Preserve SS_NOTIFY for the clickable quotes.
    # Hotkeys extend the captions with shortcut numbers.
    fields = [(87,57), (225,38)] if shortcuts else [(80,72), (219,43)]
    labels = ([(8,(77,)*5), (148,(75,)*5)] if shortcuts else
              [(11,(67,56,64,64,61)), (157,(61,)*5)])
    for row, y in enumerate(range(302, 375, 18)):
        for (x,w), (left,width) in zip(fields, [(87,57), (225,37)]):
            rect((x,y,w,12,0x50000100), (left,y,width,12,0x50000102))
        for (x,widths), (left,width) in zip(labels, [(8,77), (148,75)]):
            rect((x,y+3,widths[row],12), (left,y,width,12))

    if not shortcuts:
        # The hotkey patch already left-aligns Prime Rate.
        rect((148,302,75,12,0x50000001), (148,302,75,12,0x50000000))

    # SS_LEFTNOWORDWRAP | SS_CENTERIMAGE keeps scrolling quotes on one
    # centered line. Keep SS_NOPREFIX so ampersands display literally.
    rect((193,263,303,13,0x80), (193,263,303,13,0x28c))

    # Inset the news list inside a separate transparent SS_ETCHEDFRAME.
    # The list keeps its original ID, selection behavior and scrollbar.
    rect((147,184,349,72), (152,187,339,66))
    require(data[0x4d03:0x4d08] == pushes(512), 'Unexpected news edge')
    write32(data, 0x4d04, 0)  # remove WS_EX_CLIENTEDGE, retain PUSH imm32

    # Before pushing list ID 205, duplicate the parent handle and create
    # a noninteractive static frame with empty class and title strings.
    site, frame = 0x4cdc, 0x2c2100
    code = bytearray.fromhex('ff3424 6aff')  # push [esp], IDC_STATIC
    def branch(op, target):
        code.extend(struct.pack('<Bi', op, target - (frame+len(code)+5)))
    for _ in range(2):
        branch(0xe8, 0x6bf0fb-0x400c00)
    code.extend(pushes(0,147,184,349,72,0x50000012,0,0))
    code.extend(bytes.fromhex('b805000000'))  # static control
    branch(0xe8, 0x6bae11-0x400c00)
    code.extend(pushes(205))
    branch(0xe9, site+5)
    require(data[site:site+5] == pushes(205) and
            data[frame:frame+len(code)] == bytes(len(code)), 'Unexpected news layout')
    data[site:site+5] = struct.pack('<Bi', 0xe9, frame-site-5)
    data[frame:frame+len(code)] = code


def dashboard_text(data, shortcuts):
    # Add GDI32.OffsetViewportOrgEx without moving any existing IAT slot.
    # Make room for the descriptors by moving the first two name tables
    # to the padding used by the hotkey installer's descriptor copy.
    link = read32(data, 0x1dc)
    directory = link + read32(data, 0x100) - 0x360000
    entries = data[directory:directory + (13 if shortcuts else 12)*20]
    require(entries[:240] == data[link:link+240] and
            data[link+0x104:link+0x1cc] == data[link+0x3f0:link+0x4b8] and
            data[link+0x13d0:link+0x1400] == bytes(48), 'Unexpected dashboard imports')
    data[link+0x1294:link+0x135c] = data[link+0x104:link+0x1cc]
    write32(entries, 0, 0x361294)
    write32(entries, 20, 0x3612a0)
    entries += struct.pack('<5I', 0x3613d0, 0, 0, 0x3606ea, 0x3613d8) + bytes(20)
    data[link:link+len(entries)] = entries
    thunks = struct.pack('<4I', 0x3613e0, 0, 0x3613e0, 0) + b'\0\0OffsetViewportOrgEx\0'
    data[link+0x13d0:link+0x13d0+len(thunks)] = thunks
    write32(data, 0x100, 0x360000)
    write32(data, 0x104, len(entries))
    write32(data, 0x1d0, 0x1400)

    # Keep the existing handler's brush and return path for every control.
    site, target = 0x83f0, 0x2c2140
    code = bytes.fromhex((ASSETS / 'dashboard.txt').read_text())
    require(data[site:site+5] == bytes.fromhex('e9a8060000') and
            target+len(code) <= 0x2c2200 and
            data[target:target+len(code)] == bytes(len(code)), 'Unexpected dashboard paint code')
    data[target:target+len(code)] = code
    struct.pack_into('<Bi', data, site, 0xe9, target-site-5)


def dashboard_inputs(data):
    # Reuse the dashboard label WM_SETFONT loop for symbol edit 202 and combo 234.
    # The combo can be created after initial setup. Both callers need
    # their own original continuation, so let the loop return to a wrapper.
    def branch(op, site, target):
        return struct.pack('<Bi', op, target - site - 5)

    loop, tail, end = 0x2c1db0, 0x2c1df8, 0x2c1e23
    require(data[tail:tail+5] == branch(0xe9, tail, 0x23b54)
            and data[end-2:end] == bytes([156, 158])
            and data[end:0x2c1e40] == bytes(29), 'Unexpected dashboard font table')
    data[end:end+2] = bytes([202, 234])
    data[tail] = 0xc3  # ret after restoring registers and flags
    for site, old, wrapper, resume in (
            (0x4e36, loop, 0x2c1e26, 0x23b54),
            (0x6d2a1, 0x6d333, 0x2c1e30, 0x6d333)):
        require(data[site:site+5] == branch(0xe8, site, old), 'Unexpected dashboard setup')
        data[site:site+5] = branch(0xe8, site, wrapper)
        data[wrapper:wrapper+10] = (branch(0xe8, wrapper, loop)
                                    + branch(0xe9, wrapper+5, resume))


def recolor(data, entries):
    # Only replace verified MOV EAX, COLORREF operands in the skin.
    for pos, old, new in entries:
        require(data[pos:pos+5] == bytes.fromhex('b8'+old+'00'), 'Unexpected skin color')
        data[pos+1:pos+4] = bytes.fromhex(new)


def themed_text(data):
    # Palette 15 is pure white. Use 19 (ink) only for SetTextColor calls
    # paired with a themed SetBkColor. Handle custom buttons separately.
    foreground = bytes.fromhex('6a0fbb8c3f6c00')
    sites = []
    pos = data.find(foreground)
    while pos >= 0:
        if (data[pos+22:pos+28] == bytes.fromhex('ff15a0047600') and
                data[pos+33] == 0x6a and data[pos+34] in (0, 1, 32) and
                data[pos+35:pos+40] == bytes.fromhex('bb8c3f6c00') and
                data[pos+55:pos+61] == bytes.fromhex('ff157c047600')):
            sites.append(pos+1)
        pos = data.find(foreground, pos+1)
    require(len(sites) == 116, f'Unexpected themed text site count {len(sites)}')
    # Transaction menu and advice use variable backgrounds. The shared
    # report list selects its foreground through a local variable.
    for i in (0x1588b, 0x15a0f):
        require(data[i-1:i+6] == foreground, 'Unexpected menu foreground')
        sites.append(i)
    for i in (0x1755c, 0x17582):
        require(data[i-6:i+4] == bytes.fromhex('c78574ffffff0f000000'), 'Unexpected report foreground')
        sites.append(i)
    for i in sites:
        data[i] = 19


def monthly_charts(data):
    # Reuse the chart dialog's static-control brush lookup. IDs 0x3000+n
    # select palette slot n. The existing controls still scale with the dialog.
    bias = 0x400c00
    # Add one file-aligned block in the remaining gap before .data.
    # Preserve all section RVAs and shift only the raw file positions.
    require(read32(data, 0x1ac) == 0x2c3000, 'Unexpected data section')
    data[0x2c2000:0x2c2000] = bytes(512)
    for field in (0x9c, 0x180, 0x188):
        write32(data, field, 0x2c1e00)
    for field in (0x1b4, 0x1dc, 0x204, 0x22c):
        write32(data, field, read32(data, field) + 512)
    for line in (ASSETS / 'charts.txt').read_text().splitlines():
        address, payload = line.split(maxsplit=1)
        pos = int(address, 16) - bias
        code = bytes.fromhex(payload)
        data[pos:pos+len(code)] = code
    require(data[0x6baea7-bias:0x6baead-bias] == bytes.fromhex('894d2089551c'),
            'Unexpected dialog size conversion')
    for src, dst in [(0x6baea7, 0x6c2bc0),   # grid and wick thickness in pixels
                     (0x615679, 0x617a4b),   # GetDlgCtrlID result
                     (0x617605, 0x617aaa),   # horizontal grid
                     (0x6178be, 0x617a6e),   # empty month resets previous close
                     (0x6179bc, 0x6c2b48)]:  # after high/low/close scaling
        struct.pack_into('<Bi', data, src-bias, 0xe9, dst-src-5)
    for address in (0x6177ed, 0x617836):
        write32(data, address-bias, 0xffffffff)
    write32(data, 0x614e6b-bias, 0x3001)  # surface
    data[0x614e98-bias] = 0
    data[0x614e9e-bias] = 5
    write32(data, 0x6175f5-bias, 0x3006)  # shadow
    # Match the year labels (theme ink on the dialog background).
    for index in range(7):
        control_colors(data, 0x61577e-bias + index*0x74, 15, 4, 19, 0)
    # Carry the grid to the edge of the plot at both chart sizes.
    write32(data, 0x617591-bias, 640)
    write32(data, 0x6175c6-bias, 333)
    # Skip the padded YEAR string. Label each annual tick as it is drawn.
    # Include the compact chart's December tick at x=20.
    require(data[0x6166b9-bias] == 20, 'Unexpected chart tick limit')
    data[0x6166b9-bias] = 19
    struct.pack_into('<Bi', data, 0x616760-bias, 0xe9, 0x6c2c60-0x616765)
    struct.pack_into('<Bi', data, 0x6165c9-bias, 0xe9, 0x61663c-0x6165ce)
    # Use the theme font for the latest quote and scale in both chart sizes.
    for site in (0x615436, 0x61777b):
        pos = site-bias
        require(data[pos:pos+3] == b'\x6a\x05\xbb', 'Unexpected chart font')
        data[pos+1] = 0
    for site in (0x6176d7, 0x61774a):
        data[site-bias+2] = 4  # center the scale labels on the grid


def symbol_border(data):
    # Shared stock symbol edit (310). Reuse zero in EAX for both null
    # arguments to fit WS_EX_CLIENTEDGE without moving the creation call.
    pos = 0x18c8a
    layout = bytes.fromhex('6a73 6a5e 6a23 6a0c 6888000150')
    old = b'\x6a\x00' + layout + bytes.fromhex('6a00 6a00 b809000000')
    require(data[pos:pos+len(old)] == old, 'Unexpected stock symbol edit')
    data[pos:pos+len(old)] = (bytes.fromhex('31c0 50') + layout
                               + bytes.fromhex('6800020000 50 b009'))


def control_colors(data, pos, fg, bg, new_fg, new_bg):
    # SetTextColor, SetBkColor and the matching static-control brush.
    for i, old, new, table in [(pos, fg, new_fg, 0x6c3f8c),
                               (pos+33, bg, new_bg, 0x6c3f8c),
                               (pos+66, bg, new_bg, 0x6c3f18)]:
        require(data[i-1:i+6] == struct.pack('<BBBI', 106, old, 187, table),
                f'Unexpected control color at {i:#x}')
        data[i] = new


def ownership_labels(data, theme):
    # SS_CENTERIMAGE vertically centers single-line static text. Keep
    # SS_NOTIFY and the original callbacks on clickable holdings.
    bias = 0x400c00
    for site in (0x54efc0, 0x54f318, 0x54f38e):
        data[site+2-bias] |= 2
    for site in (0x54f341, 0x54f3b7):
        require(data[site-bias:site-bias+3] == b'\x6a\x01\xbb', 'Unexpected diagram font')
        data[site+1-bias] = 0
    count = 0
    for site in range(0x54f4b7, 0x550651):
        pos = site-bias
        if data[pos:pos+5] not in (bytes.fromhex('6801000050'), bytes.fromhex('6801010050')):
            continue
        data[pos+2] |= 2
        call = site + (17 if site == 0x54f4b7 else 21)
        require(data[call-bias:call-bias+5] == struct.pack('<Bi', 0xe8, 0x6bae11-call-5),
                'Unexpected diagram label')
        struct.pack_into('<Bi', data, call-bias, 0xe8, 0x6c2c00-call-5)
        count += 1
    require(count == 25, 'Unexpected diagram label count')
    # Slot 18 stays pale green in both themes. Slot 12 (company)
    # changes from deep red in light mode to bright pink in Moon.
    for pos in [0x1500fb, *range(0x15066b, 0x150a7f, 0x74), 0x150af3]:
        control_colors(data, pos, 0, 18, 19 if theme == 'light' else 0, 18)
    control_colors(data, 0x150a7f, 15, 12, 0 if theme == 'dark' else 15, 12)


def standard_buttons(data):
    # Match ordinary buttons (14 = action text, 32 = button face).
    for pos, fg, bg in [(0x569e, 1, 10), (0x5712, 15, 4)]:
        control_colors(data, pos, fg, bg, 14, 32)

    # Report control 300 sets two locals in its default and five rating
    # branches. Preserve the rating logic and caption in every branch.
    for state, (fg, bg) in enumerate([(0,15), (0,10), (15,2), (1,15), (0,14), (14,4)]):
        pos = 0x17673 + state*29
        for i, slot, old, new in [(pos, -140, fg, 14), (pos+10, -144, bg, 32)]:
            require(data[i:i+10] == struct.pack('<HiI', 0x85c7, slot, old),
                    'Unexpected report button color')
            data[i+6] = new


def apply_palette(data, theme):
    c = THEMES[theme]
    recolor(data, [
        (0x945f,'141d26',c['base']), (0x9485,'142734',c['surface']),
        (0x950f,'be4051',c['loss']), (0x956c,'47596e',c['grid'] if theme == 'light' else c['shadow']),
        (0x959c,'cbd7df',c['text']), (0x9602,'28658a',c['selection']),
        (0x962f,'5de0a7',c['gain']), (0x965c,'60d8c5',c['gain']),
        (0x968c,'ff7079',c['loss']), (0x96e9,'64e3bb',c['action']),
        (0x97e5,'e2edf2',c['text']), (0x9a68,'20303d',c['face']),
    ])
    # The eight group boxes and industry label share slot 14 with buttons
    # and quotes. Pass a literal COLORREF only at their SetTextColor sites.
    for pos in (*GROUP_HEADINGS, 0x6c9a):
        start = pos - 1
        require(data[start:start+13] == bytes.fromhex('6a0ebb8c3f6c00ba01000000e8')
                and data[start+17:start+28] == bytes.fromhex('ff33ff7510ff15a0047600'),
                'Unexpected dashboard heading')
        data[start:start+19] = bytes.fromhex('68' + c['heading'] + '00') + b'\x90' * 14

    if theme == 'light':
        # The supplied newspaper artwork already includes the rules and ink.
        # Replace only bottom-up BGR pixels, preserving both DIB headers.
        for pos, name, size in ((0x35eb80, 'headline', (449, 28)),
                                (0x367f18, 'banner', (998, 105))):
            pixels = (ASSETS / ('press-' + name + '.bgr')).read_bytes()
            require(struct.unpack_from('<II', data, pos+4) == size and
                    read32(data, pos+20) == len(pixels), 'Unexpected newspaper bitmap')
            data[pos+40:pos+40+len(pixels)] = pixels
        return

    # Keep the Atlas lettering, including its antialiased edges.
    for pos in (0x35eb80, 0x367f18):
        banner = pos == 0x367f18
        paper = bytes.fromhex(c['surface' if banner else 'base'])
        ink = bytes.fromhex(c['text'])
        rose = bytes.fromhex(c['rose' if banner else 'headline'])
        green, bias = (23, 10) if banner else (29, 9)
        width, height = struct.unpack_from('<II', data, pos+4)
        stride = (3*width+3) & ~3
        require(stride*height == read32(data,pos+20), 'Unexpected artwork layout')
        left = 570 if banner else 0
        if banner:
            require((width, height) == (998, 105), 'Unexpected banner size')
            draw_chart(data, pos+40, stride, left, height, c)
        cache = {}
        for row in range(height):
            start = pos+40+row*stride
            for i in range(start+3*left, start+3*width, 3):
                pixel = bytes(data[i:i+3])
                if pixel not in cache:
                    b,g,r = pixel
                    coverage = max(0, min(1, (g-green)/(248-green)))
                    accent = max(0, min(1, (g-r-bias)/(127-bias)))
                    tone = max(0, coverage-accent)
                    cache[pixel] = bytes(round(p + tone*(t-p) + accent*(a-p))
                                         for p,t,a in zip(paper,ink,rose))[::-1]
                data[i:i+3] = cache[pixel]


def draw_chart(data, start, stride, width, height, c):
    """Replace the original chart and street photo in the bottom-up BGR bitmap."""
    colors = {role: bytes.fromhex(c[role])[::-1] for role in ('surface','grid','gain','loss')}

    def rect(x, y, w, h, role):
        line = colors[role] * w
        for row in range(y, y+h):
            offset = start + row*stride + x*3
            data[offset:offset+len(line)] = line

    rect(0, 0, width, height, 'surface')
    for x in range(16, 554, 32):
        rect(x, 10, 1, 85, 'grid')
    for y in range(18, 95, 17):
        rect(10, y, 542, 1, 'grid')

    # Decorative prices in pixels above the lower edge.
    prices = (19, 26, 23, 29, 34, 30, 40, 46, 41, 38, 31, 35, 40, 37,
              45, 54, 51, 60, 67, 63, 55, 59, 52, 48, 56, 63, 70, 67,
              75, 71, 66, 73, 82, 78, 86)
    for i, (opening, close) in enumerate(zip(prices, prices[1:])):
        x = 16 + 16*i
        low = min(opening, close)
        body = abs(close-opening)
        role = 'gain' if close > opening else 'loss'
        rect(x, low-3-i%4, 1, body+8+i%3, role)
        rect(x-4, low, 9, body, role)


def input_font(data):
    # WM_INITDIALOG in the runtime InputBox. Keep the original dialog units.
    # Quick Search has moved its key table by this point.
    site, start = 0x2b76ca, 0x2c1560
    original = bytes.fromhex('8b5d14 668b03')
    require(data[site:site+6] == original and data[start:start+63] == bytes(63),
            'Unexpected input dialog layout')
    code = bytearray.fromhex('60 e800000000 5f')  # pushad, get PC in edi
    pc = start + 6
    code += b'\x8b\x9f' + struct.pack('<i', 0x2c3400-pc)  # dashboard font array
    exits = []
    for load in ('', '8b1b'):  # array and slot 0 must both exist
        code += bytes.fromhex(load + ' 85db 74 00')
        exits.append(len(code)-1)
    code += bytes.fromhex('be 65660102')  # edit, prompt, OK, Cancel
    loop = len(code)
    code += bytes.fromhex('89f0 0fb6c0 6a00 53 6a30 50 ff7508 ff97')
    code += struct.pack('<i', 0x76065c-0x400c00-pc)  # SendDlgItemMessageA
    code += bytes.fromhex('c1ee08 75')
    code.append((loop-len(code)-1) & 255)
    for pos in exits:
        code[pos] = len(code)-pos-1
    code += b'\x61' + original + b'\xc3'
    require(len(code) <= 63, 'Input font code exceeds reserved space')
    data[start:start+len(code)] = code
    data[site:site+6] = struct.pack('<BiB', 0xe8, start-site-5, 0x90)


def secondary_fonts(data):
    # Slot 0 is the bold theme font. Leave the report list (301, Menlo) alone.
    sites = [
        (0x16951, 300, 1), (0x171ed, 304, 6),  # rating and selection hint
        (0x20baa8, 1310, 6), (0x20bb0e, 1320, 6), (0x20bc91, 1313, 6),
        (0x20bf22, 1316, 6), (0x20bf8b, 1317, 6), (0x20bff4, 1318, 6),
        (0x20d1cc, 1280, 6), (0x20d24e, 1370, 6),  # options instructions
    ]
    choices = (0x283f3e, 0x283fa8, 0x284012, 0x28407c, 0x2840e6, 0x284150,
               0x2841ba, 0x284227, 0x284294, 0x284301, 0x28436e, 0x2843db, 0x284448)
    sites.extend((pos, 1203+3*i, 6) for i, pos in enumerate(choices))
    for pos, control, slot in sites:
        require(read32(data, pos-12) == control and
                data[pos-2:pos+7] == struct.pack('<BBBBBI', 106,48,106,slot,187,0x6c4000),
                f'Unexpected font for control {control}')
        data[pos+1] = 0


def help_font(original):
    require(digest(original) == '35a558243db0e64d54822d5e3b948f0f564c3fd4d61b82ed58ae765fb73f3500',
            'Unsupported wsrhelp.exe')
    data = bytearray(original)
    # Extend .text by one file alignment unit without changing any RVA.
    data[0xcc00:0xcc00] = bytes(512)
    write32(data, 0x188, 0xca00)
    for field in (0x1b4, 0x1dc, 0x204, 0x22c):
        write32(data, field, read32(data, field)+512)
    helper_font(data, 0xf06, 0xcc00, 0xcc40, 0x40f238, 0xc232)
    return bytes(data)


def helper_font(data, site, start, font, create, resume):
    # Both programs use slot zero for text and buttons. Keep the stock
    # handle if CreateFontIndirectA fails.
    require(data[site:site+5] == struct.pack('<Bi', 0xe8, resume-site-5) and
            data[start:font+60] == bytes(font+60-start), 'Unexpected helper font setup')
    pc = start+6
    code = bytearray.fromhex('50 e800000000 5a 8d8a')
    code += struct.pack('<i', font-pc) + bytes.fromhex('51 ff92')
    code += struct.pack('<i', create-0x400c00-pc)
    code += bytes.fromhex('5a 85c0 0f44c2 e9')
    code += struct.pack('<i', resume-start-len(code)-4)  # original runtime call
    data[start:start+len(code)] = code
    data[font:font+60] = struct.pack('<5i8B32s', -12,0,0,0,700,0,0,0,1,0,0,4,0,b'Arial')
    data[site:site+5] = struct.pack('<Bi', 0xe8, start-site-5)
    for field in (0x9c, 0x180):
        write32(data, field, font+60-0x400)
