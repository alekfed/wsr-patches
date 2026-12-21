"""Verify dashboard control geometry with Unicorn and a local retail copy."""
from pathlib import Path
import struct
import sys

from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_HOOK_CODE
from unicorn.x86_const import UC_X86_REG_EBP, UC_X86_REG_ESP, UC_X86_REG_EAX

from unicorn.x86_const import UC_X86_REG_EIP, UC_X86_REG_ESI, UC_X86_REG_EBX

import engine


def check_dashboard(game, theme):
    cpu = Uc(UC_ARCH_X86, UC_MODE_32)
    cpu.mem_map(0x400000, 0x500000)
    cpu.mem_write(0x401000, game[0x400:engine.read32(game, 0x1b4)])
    stack = 0x800000
    cpu.reg_write(UC_X86_REG_EBP, 0x810000)
    cpu.reg_write(UC_X86_REG_ESP, stack)
    cpu.mem_write(0x6c3530, struct.pack('<I', 12345))
    controls = []

    def capture(machine, address, size, context):
        args = machine.mem_read(machine.reg_read(UC_X86_REG_ESP)+4, 40)
        proc, edge, style, h, w, y, x, unused, cid, parent = struct.unpack('<10i', args)
        assert parent == 12345 and edge == 0
        controls.append((machine.reg_read(UC_X86_REG_EAX), cid, x, y, w, h, style))

    # Stub control creation and run through both calls up to news setup.
    cpu.mem_write(0x6bae11, bytes.fromhex('c22800'))
    cpu.hook_add(UC_HOOK_CODE, capture, begin=0x6bae11, end=0x6bae11)
    cpu.emu_start(0x4058d0, 0x405914, count=150)
    assert cpu.reg_read(UC_X86_REG_ESP) == stack
    frame = [(5, -1, 147, 184, 349, 72, 0x50000012)] if theme == 'dark' else []
    assert controls == frame + [(16, 205, 152, 187, 339, 66, 0x50200101)]
    for y in range(302, 375, 18):
        for x, width in [(87, 57), (225, 37)]:
            pattern = struct.pack('<BI', 104, x) if x > 127 else bytes([106, x])
            pattern += struct.pack('<BIBBBBBI', 104, y, 106, width, 106, 12, 104, 0x50000102)
            assert game.count(pattern) == 1

    assert engine.read32(game, 0x478b-0xc00) == 0x50000381
    for pos in (0x2b6f, 0x2c3a, 0x2d03, 0x2d7d):
        style = 0x50400281 if pos == 0x2c3a else 0x50400201
        assert engine.read32(game, pos+18) == (style ^ (0x400000 if pos in (0x2b6f,0x2d03) else 0xc00000) if theme == 'light' else style)

    def caption(pos):
        pos += engine.read32(game, 0x1b4) - 0x2c2200
        return game[pos:pos+engine.read32(game, pos-4)]

    assert caption(0x2c75a0) == b'List Put and\r\nCall Options'
    # Ticker 123: single line, vertical centering, literal ampersands.
    assert engine.read32(game, 0x4df3) == 0x28c
    prefix = caption(0x2e2534)
    assert prefix + caption(0x2d0d08) == b'Next Earnings: '
    assert prefix + caption(0x2e2548) == b'Next Earnings Release Date: N/A'
    assert caption(0x2c7090) == b'Player: '
    assert caption(0x2d176c) == b'Transactions Remaining: '
    fills = []
    def fill(machine, address, size, context):
        args = machine.mem_read(machine.reg_read(UC_X86_REG_ESP)+12, 4)
        fills.append(struct.unpack('<I', args)[0])

    # Simulate the Win32 calls made on return from WM_CTLCOLORSTATIC.
    offsets = []
    def viewport(machine, address, size, context):
        args = machine.mem_read(machine.reg_read(UC_X86_REG_ESP)+4, 16)
        offsets.append(struct.unpack('<4i', args))

    for slot, stub, cleanup in [(0x7605fc, 0x820000, 4), (0x7605f0, 0x820010, 8),
                                (0x7605ec, 0x820020, 12), (0x7613d8, 0x820030, 16)]:
        cpu.mem_write(slot, struct.pack('<I', stub))
        cpu.mem_write(stub, struct.pack('<BH', 0xc2, cleanup))
    cpu.hook_add(UC_HOOK_CODE, viewport, begin=0x820030, end=0x820030)
    cpu.hook_add(UC_HOOK_CODE, fill, begin=0x820020, end=0x820020)
    cpu.mem_write(0x760614, struct.pack('<I', 0x820040))
    cpu.mem_write(0x820040, bytes.fromhex('b8 7b000000 c20400'))  # face brush 123
    def get_id(machine, address, size, context):
        machine.reg_write(UC_X86_REG_EAX, cid)
    cpu.hook_add(UC_HOOK_CODE, get_id, begin=0x820000, end=0x820000)
    buttons = {125,126,127,128,129,130,131,132,134}
    amounts = {208,211,214,217,218,114,157,154,159,153,152,158,161,163,165}
    if theme == 'light':
        cpu.mem_write(0x7eb000, game[-2048:])
        calls = {0x610: 1, 0x47c: 2, 0x620: 3, 0x454: 4, 0x660: 4, 0x4a0: 2, 0x4b0: 5,
                 0x13dc: 5, 0x414: 1, 0x600: 2, 0x420: 1, 0x428: 1}
        def paint(machine, address, size, context):
            slot = address - 0x770000
            sp = machine.reg_read(UC_X86_REG_ESP)
            args = struct.unpack('<%dI' % calls[slot], machine.mem_read(sp+4, 4*calls[slot]))
            result = 1
            if slot == 0x610:
                result = {13: 0x605d00, 16: 0xc0d6f5}[args[0]]
            elif slot == 0x47c:
                backgrounds.append(args)
            elif slot == 0x620:
                machine.mem_write(args[1], b'Go\0')
                result = 2
            elif slot == 0x454:
                machine.mem_write(args[3], struct.pack('<2I', 15, 14))
            elif slot == 0x660:
                if args[1] == 0x30:
                    assert args[1:] == (0x30, 456, 0)
                    headings.append(args[0])
                else:
                    assert args == (123, 0x1a1 if cid == 205 else 0xf2, 0, 0)
                    result = state
            elif slot == 0x13dc:
                clips.append(args)
            elif slot == 0x420:
                assert args == (0xd1e2fa,)
                brushes.append('create')
                result = 567
            elif slot == 0x428:
                assert args == (567,)
                brushes.append('delete')
            elif slot == 0x414:
                assert machine.mem_read(args[0], 60) == struct.pack(
                    '<5i8B32s', -13,0,0,0,700,0,0,0,1,0,0,4,0,b'PT Serif')
                created.append(args[0])
                result = 456
            elif slot == 0x600:
                assert args[0] == 12345
                result = args[1]
            elif slot == 0x4a0:
                assert args == (42, {217: 0x301ca2, 205: 0}.get(cid, 0xffffff))
                colors.append(cid)
            elif slot == 0x4b0:
                assert machine.mem_read(args[3], args[4]) == b'Go'
                captions.append(args[:3])
            machine.reg_write(UC_X86_REG_EAX, result)

        for slot, argc in calls.items():
            cpu.mem_write(0x760000+slot, struct.pack('<I', 0x770000+slot))
            cpu.mem_write(0x770000+slot, struct.pack('<BH', 194, 4*argc))
        cpu.hook_add(UC_HOOK_CODE, paint, begin=0x770000, end=0x772000)
        created, colors = [], []
        for _ in range(2):
            headings = []
            cpu.emu_start(0x6c2a26, 0x6c29b0, count=300)
            assert cpu.reg_read(UC_X86_REG_EIP) == 0x6c29b0
            assert cpu.reg_read(UC_X86_REG_ESP) == stack-4
            cpu.reg_write(UC_X86_REG_ESP, stack)
            assert headings == [100,101,103,111,113,121,122,124,950]
            assert len(created) == 1
        def rect(machine, address, size, context):
            sp = machine.reg_read(UC_X86_REG_ESP)
            dest, = struct.unpack('<I', machine.mem_read(sp+8, 4))
            dims = (509,107) if cid == 205 else (33,20)
            if cid in (244,246,249):
                dims = (43,34)
            machine.mem_write(dest, struct.pack('<4I', 0, 0, *dims))
        cpu.hook_add(UC_HOOK_CODE, rect, begin=0x820010, end=0x820010)
        cid = 121
        cpu.mem_write(0x81000c, struct.pack('<3I', 0x138, 42, 123))
        cpu.mem_write(0x810000-0x88, struct.pack('<I', 345))
        cpu.emu_start(0x408ff0, 0x40969d, count=180)
        assert cpu.reg_read(UC_X86_REG_ESP) == stack
        assert fills == [345] and offsets == [(42, 8, 0, 0)]
        for cid in (244,246,249):
            offsets.clear()
            fills.clear()
            cpu.emu_start(0x408ff0, 0x40969d, count=180)
            assert cpu.reg_read(UC_X86_REG_ESP) == stack
            assert fills == [345] and offsets == [(42,0,2,0)]
        for site in (0x2f37,0x2fa4,0x4a1a,0x4a8a,0x4afa):
            assert engine.read32(game, site+1) & 0x301 == 0x301
        for cid, msg, state in [(120,0x138,0),(141,0x138,0),(205,0x134,15),
                                (205,0x134,17),(234,0x134,15)]:
            clips, brushes = [], []
            fills.clear()
            cpu.mem_write(0x81000c, struct.pack('<3I', msg, 42, 123))
            cpu.emu_start(0x408ff0, 0x40969d, count=500)
            assert cpu.reg_read(UC_X86_REG_EIP) == 0x40969d
            assert cpu.reg_read(UC_X86_REG_ESP) == stack
            expected = []
            if cid in (120,141):
                expected = [(42,0,0,33,1), (42,0,0,1,20), (42,32,0,33,20)]
            elif cid == 205 and state == 15:
                expected = [(42,0,y,509,y+1) for y in range(15,91,15)]
            assert clips == expected
            news = cid == 205 and state == 15
            assert brushes == (['create', 'delete'] if news else [])
            assert fills == [567 if news else 123]*len(expected)
        assert colors == [205,205]
        for cid in (1, 101, 257):
            for state in (0, 4, 8, 12):
                captions, backgrounds = [], []
                offsets.clear()
                fills.clear()
                cpu.mem_write(0x81000c, struct.pack('<3I', 0x135, 42, 123))
                cpu.reg_write(UC_X86_REG_EAX, cid)
                cpu.emu_start(0x408ff0, 0x40969d, count=200)
                assert cpu.reg_read(UC_X86_REG_EIP) == 0x40969d
                assert cpu.reg_read(UC_X86_REG_ESP) == stack
                if cid == 1:
                    delta = int(bool(state & 4))
                    assert captions == [(42, 9+delta, 3+delta)], (captions, offsets, backgrounds, fills, state)
                    assert backgrounds == [(42, 0x605d00)]
                    assert fills == [123]*(2 if state & 8 else 1)
                    assert offsets == [(42, 33 if state & 8 else 34, 0, 0)]
                else:
                    assert not (captions or backgrounds or fills or offsets)

    for cid in buttons | amounts | {1, 133, 176, 205, 951}:
        for brush in (0, 321):
            cpu.mem_write(0x81000c, struct.pack('<3I', 0x138, 42, 123))
            cpu.mem_write(0x810000-0x88, struct.pack('<I', brush))
            cpu.reg_write(UC_X86_REG_EAX, cid)
            offsets.clear()
            fills.clear()
            colors, backgrounds = [], []
            cpu.emu_start(0x408ff0, 0x40969d, count=180)
            assert cpu.reg_read(UC_X86_REG_EIP) == 0x40969d
            assert colors == ([217] if theme == 'light' and cid == 217 else [])
            tinted = theme == 'light' and cid in {176,208,211,214,217,218}
            assert backgrounds == ([(42, 0xc0d6f5)] if tinted else [])
            assert cpu.mem_read(0x810000-0x88, 4) == struct.pack('<I', 123 if tinted else brush)
            assert cpu.reg_read(UC_X86_REG_ESP) == stack
            if cid in {208,211,214,217,218}:
                assert fills == [123]
            else:
                assert fills == ([brush] if brush and cid in buttons | amounts else [])
            expected = (0, 4 if theme == 'light' else 3) if cid in buttons else (-3, 0)
            assert offsets == ([(42, *expected, 0)] if cid in buttons | amounts else [])


def check_report(game):
    """Run the report paint return with read-only list messages."""
    cpu = Uc(UC_ARCH_X86, UC_MODE_32)
    cpu.mem_map(0x400000, 0x500000)
    cpu.mem_write(0x401000, game[0x400:engine.read32(game, 0x1b4)])
    cpu.mem_write(0x7eb000, game[-2048:])
    cpu.reg_write(UC_X86_REG_EBP, 0x810000)
    cpu.reg_write(UC_X86_REG_ESP, 0x800000)
    cpu.mem_write(0x810000-0x88, struct.pack('<I', 345))
    calls = {0x5f0:2, 0x660:4, 0x614:1, 0x454:4, 0x5ec:3, 0x13dc:5, 0x13d8:4}
    prefix = b'COMPANY'.ljust(104)
    rows = (b' ', prefix+b'@C0163', prefix+b'123456', prefix+b'@C016X',
            prefix+b'@C0163  ', b'@C0163', prefix+b'@C0163 more',
            b'x'*300, b'x'*104+b'@C0163', b'')
    def api(machine, address, size, context):
        slot = address - 0x770000
        sp = machine.reg_read(UC_X86_REG_ESP)
        args = struct.unpack('<%dI' % calls[slot], machine.mem_read(sp+4, 4*calls[slot]))
        result = 1
        if slot == 0x5f0:
            machine.mem_write(args[1], struct.pack('<4I',0,0,800,140))
        elif slot == 0x660:
            hwnd, msg, index, buf = args
            assert hwnd == 123
            if msg == 0x18e:
                result = top
            elif msg == 0x188:
                result = selected
            elif msg == 0x198:
                y = 14*(index-top)
                if index >= len(rows):
                    result = -1
                else:
                    machine.mem_write(buf, struct.pack('<4I',0,y,800,y+14))
            elif msg in (0x18a,0x189):
                result = len(rows[index])
                if msg == 0x189:
                    assert result < 256
                    machine.mem_write(buf, rows[index]+b'\0')
            else:
                raise AssertionError(msg)
        elif slot == 0x614:
            assert args == (13,)
            result = 678
        elif slot == 0x454:
            assert machine.mem_read(args[1], args[2]) == prefix
            machine.mem_write(args[3], struct.pack('<2I',728,14))
        elif slot == 0x5ec:
            fills.append((*struct.unpack('<4I',machine.mem_read(args[1],16)),args[2]))
        elif slot == 0x13dc:
            clips.append(args[1:])
        elif slot == 0x13d8:
            offsets.append(args)
        machine.reg_write(UC_X86_REG_EAX, result & 0xffffffff)

    for slot, argc in calls.items():
        cpu.mem_write(0x760000+slot, struct.pack('<I', 0x770000+slot))
        cpu.mem_write(0x770000+slot, struct.pack('<BH', 194, 4*argc))
    cpu.hook_add(UC_HOOK_CODE, api, begin=0x770000, end=0x772000)
    for msg, top, selected in [(0x134,0,-1),(0x134,0,0),(0x134,0,1),(0x134,0,2),
                               (0x134,2,4),(0x134,3,7),(0x134,2,1),(0x138,0,-1)]:
        fills, clips, offsets = [], [], []
        cpu.mem_write(0x81000c, struct.pack('<3I', msg,42,123))
        cpu.emu_start(0x4181e6, 0x418391, count=3000)
        assert cpu.reg_read(UC_X86_REG_EIP) == 0x418391
        assert cpu.reg_read(UC_X86_REG_ESP) == 0x800000
        if msg != 0x134:
            assert not (fills or clips or offsets)
            continue
        expected = [(0,0,5,140,345)]
        masked = []
        for index in range(top, len(rows)):
            y = (index-top)*14
            brush = 678 if index == selected else 345
            if index == selected:
                expected.append((0,y,5,y+14,brush))
            if index in (0,1,4):
                rect = (0 if index == 0 else 733,y,800,y+14)
                expected.append((*rect,brush))
                masked.append(rect)
        assert fills == expected, fills
        assert clips == masked
        assert offsets == [(42,5,0,0)]


def check_commodity(game):
    """Only disabled desk buttons receive custom drawing."""
    cpu = Uc(UC_ARCH_X86, UC_MODE_32)
    cpu.mem_map(0x400000, 0x500000)
    cpu.mem_write(0x401000, game[0x400:engine.read32(game, 0x1b4)])
    cpu.mem_write(0x7eb000, game[-2048:])
    cpu.reg_write(UC_X86_REG_EBP, 0x810000)
    cpu.reg_write(UC_X86_REG_ESP, 0x800000)
    calls = {0x5fc:1, 0x618:2, 0x5f0:2, 0x620:3, 0x454:4, 0x614:1,
             0x5ec:3, 0x610:1, 0x47c:2, 0x4a0:2, 0x4b0:5, 0x13dc:5}

    def api(machine, address, size, context):
        slot = address - 0x770000
        sp = machine.reg_read(UC_X86_REG_ESP)
        args = struct.unpack('<%dI' % calls[slot], machine.mem_read(sp+4, 4*calls[slot]))
        result = 1
        if slot == 0x5fc:
            result = cid
        elif slot == 0x618:
            assert args == (123, 0xfffffff0)
            result = 0x58010000 if disabled else 0x50010000
        elif slot == 0x5f0:
            machine.mem_write(args[1], struct.pack('<4I', 0,0,112,24))
        elif slot == 0x620:
            machine.mem_write(args[1], caption + b'\0')
            result = len(caption)
        elif slot == 0x454:
            assert machine.mem_read(args[1], args[2]) == caption.replace(b'&', b'')
            machine.mem_write(args[3], struct.pack('<2I', 80,15))
        elif slot in (0x614, 0x610):
            result = args[0]
        elif slot == 0x5ec:
            fills.append(args[2])
        elif slot == 0x47c:
            assert args == (42,15)
        elif slot == 0x4a0:
            assert args == (42,17)
        elif slot == 0x4b0:
            assert args[:3] == (42,16,4)
            assert machine.mem_read(args[3], args[4]) == caption.replace(b'&', b'')
        elif slot == 0x13dc:
            clips.append(args)
        machine.reg_write(UC_X86_REG_EAX, result)

    for slot, argc in calls.items():
        cpu.mem_write(0x760000+slot, struct.pack('<I', 0x770000+slot))
        cpu.mem_write(0x770000+slot, struct.pack('<BH', 194, 4*argc))
    cpu.hook_add(UC_HOOK_CODE, api, begin=0x770000, end=0x772000)
    for cid in (540,542,545,546,548,556,558):
        caption = b'&COVER SHORT' if cid == 546 else b'SE&LL SHORT'
        for disabled in (True,False):
            for msg in (0x135,0x138):
                clips, fills = [], []
                cpu.mem_write(0x81000c, struct.pack('<3I', msg,42,123))
                cpu.emu_start(0x628441, 0x6286cc, count=500)
                assert cpu.reg_read(UC_X86_REG_EIP) == 0x6286cc
                assert cpu.reg_read(UC_X86_REG_ESP) == 0x800000
                draw = msg == 0x135 and disabled and cid in range(542,557,2)
                assert clips == ([(42,0,0,112,24)] if draw else [])
                assert fills == ([16,15] if draw else [])


def check_newspaper(game):
    """Run the actual label loop and strip calls against Win32 stubs."""
    cpu = Uc(UC_ARCH_X86, UC_MODE_32)
    cpu.mem_map(0x400000, 0x500000)
    cpu.mem_write(0x401000, game[0x400:engine.read32(game, 0x1b4)])
    stack = 0x800000
    cpu.reg_write(UC_X86_REG_ESP, stack)
    cpu.reg_write(UC_X86_REG_EBP, 0x810000)
    cpu.mem_write(0x6c4000, struct.pack('<I', 0x780000))
    cpu.mem_write(0x780000, struct.pack('<7I', 700, 0, 0, 0, 0, 0, 400))
    cpu.mem_write(0x6c3530, struct.pack('<I', 12345))
    fonts, fills = {}, []
    calls = {0x600: 2, 0x660: 4, 0x5f0: 2, 0x614: 1, 0x5ec: 3, 0x13d8: 4}

    def api(machine, address, size, context):
        slot = address - 0x770000
        sp = machine.reg_read(UC_X86_REG_ESP)
        args = struct.unpack('<%dI' % calls[slot], machine.mem_read(sp+4, 4*calls[slot]))
        result = 1
        if slot == 0x600:
            assert args[0] == 12345
            result = args[1]
        elif slot == 0x660:
            cid, message, font, redraw = args
            assert (message, redraw) == (48, 0)
            fonts[cid] = font
        elif slot == 0x5f0:
            assert args[0] == 999
            machine.mem_write(args[1], struct.pack('<4I', 0, 0, 207, height))
        elif slot == 0x614:
            assert args in ((16,), (21,))
            result = 789 + args[0]
        elif slot == 0x13d8:
            assert args == (42, 0, 1, 0)
            shifts.append(args)
        elif slot == 0x5ec:
            assert args[0] == 42 and args[2] in (805,810)
            fills.append((*struct.unpack('<4I', machine.mem_read(args[1], 16)), args[2]))
        machine.reg_write(UC_X86_REG_EAX, result)

    for slot, argc in calls.items():
        cpu.mem_write(0x760000+slot, struct.pack('<I', 0x770000+slot))
        cpu.mem_write(0x770000+slot, struct.pack('<BH', 194, 4*argc))
    cpu.hook_add(UC_HOOK_CODE, api, begin=0x770000, end=0x772000)
    cpu.emu_start(0x6c29b0, 0x6c29f8, count=3000)
    assert cpu.reg_read(UC_X86_REG_ESP) == stack
    bold = {169,176,208,211,214,217,218,114,157,154,159,153,152,158,161,163,165}
    assert set(fonts) == set(game[0x2c1dfd:0x2c1e25])
    assert fonts == {cid: 700 if cid in bold else 400 for cid in fonts}
    cpu.mem_write(0x81000c, struct.pack('<3I', 0x138, 42, 999))
    for pos in engine.GROUP_HEADINGS:
        for height in (12, 80, 419, 500):
            fills.clear()
            shifts = []
            pc = pos + 0x400c00 + 4
            cpu.emu_start(pc, pc+7, count=600)
            assert cpu.reg_read(UC_X86_REG_EIP) == pc+7
            assert cpu.reg_read(UC_X86_REG_ESP) == stack
            assert len(shifts) == 1
            expected = [(0, 0, 207, 19, 805), (0, 0, 207, 1, 810)]
            if pos == 0x721d and height == 419:
                for i in range(13):
                    y = 75 + i*195//8
                    expected.append((8, y, 199, y+1, 805))
            assert fills == expected


def check_quick_search(game):
    cpu = Uc(UC_ARCH_X86, UC_MODE_32)
    cpu.mem_map(0x400000, 0x500000)
    cpu.mem_write(0x401000, game[0x400:engine.read32(game, 0x1b4)])
    cpu.mem_write(0x6c3530, struct.pack('<I', 1))
    commands = []

    def api(machine, address, size, context):
        stack = machine.reg_read(UC_X86_REG_ESP)
        args = struct.unpack('<4I', machine.mem_read(stack+4, 16))
        if address == 0x770660 and args[1] == 0x111:
            commands.append(args)
        result = {0x770600: 1000+args[1], 0x770604: 1, 0x770618: 0x10000000,
                  0x770660: flags, 0x770664: 0, 0x7705fc: 2}
        machine.reg_write(UC_X86_REG_EAX, result[address])

    for offset, argc in [(0x600,2), (0x604,0), (0x618,2), (0x660,4), (0x664,1), (0x5fc,1)]:
        cpu.mem_write(0x760000+offset, struct.pack('<I', 0x770000+offset))
        cpu.mem_write(0x770000+offset, struct.pack('<BH', 194, 4*argc))
    cpu.hook_add(UC_HOOK_CODE, api, begin=0x770000, end=0x771000)
    for key, cid, operand in zip(b'RXUVTQASY', [130,128,125,131,132,126,127,129,134],
            [0x475f,0x46ef,0x45a5,0x483f,0x48af,0x4612,0x467f,0x47cf,0x491f]):
        pos = engine.read32(game, operand) - 0x400c00
        label = game[pos:pos+engine.read32(game, pos-4)]
        assert label.count(b'&') == label.count(b'\r\n') == 1
        assert label.upper().split(b'&')[1][0] == key
        for site, end in [(0x6bacba,0x6bacd7), (0x6bc2f5,0x6bc2fa)]:
            for flags, repeat in [(0,0), (128,0), (0,1)]:
                commands.clear()
                cpu.reg_write(UC_X86_REG_ESP, 0x800000)
                cpu.reg_write(UC_X86_REG_ESI, 0x780000)
                cpu.reg_write(UC_X86_REG_EBX, 0x790000)
                cpu.mem_write(0x780000, struct.pack('<4I', 1002,0x100,key,repeat<<30))
                cpu.emu_start(site, end, count=500)
                assert commands == ([] if flags or repeat else [(1,273,cid,1000+cid)])
                assert cpu.reg_read(UC_X86_REG_ESP) == 0x800000


if __name__ == '__main__':
    base = (Path(sys.argv[1]) / 'WSR.EXE').read_bytes()
    check_quick_search(engine.render(base, ['hotkeys']))
    for theme in engine.THEMES:
        check_quick_search(engine.render(base, ['hotkeys','skin','icon'], theme))
        for options in (['skin'], ['skin', 'hotkeys', 'icon']):
            game = engine.render(base, options, theme)
            check_dashboard(game, theme)
            if theme == 'light':
                check_newspaper(game)
                check_commodity(game)
                check_report(game)
    print('Passed dashboard, report masking, commodity layout, disabled button and text offset checks.')
