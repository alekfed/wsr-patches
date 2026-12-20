"""Optional x86 smoke test. Run with Python, Unicorn and a retail game folder."""
from pathlib import Path
import struct
import sys

from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_HOOK_CODE
from unicorn.x86_const import UC_X86_REG_EBP, UC_X86_REG_ESP, UC_X86_REG_EAX, UC_X86_REG_ECX, UC_X86_REG_EDX

import engine


def test_chart(game):
    cpu = Uc(UC_ARCH_X86, UC_MODE_32)
    cpu.mem_map(0x400000, 0x500000)
    cpu.mem_write(0x401000, game[0x400:0x2c2000])
    frame, stack = 0x810000, 0x800000
    cpu.reg_write(UC_X86_REG_EBP, frame)
    cpu.reg_write(UC_X86_REG_ESP, stack)
    controls = []

    def put(address, value):
        cpu.mem_write(address, struct.pack('<i', value))

    def capture(machine, address, size, context):
        assert machine.reg_read(UC_X86_REG_EAX) == 5
        args = machine.mem_read(machine.reg_read(UC_X86_REG_ESP)+4, 40)
        proc, extended, style, height, width, y, x, unused, color, parent = struct.unpack('<10i', args)
        assert (proc, extended, style, unused, parent) == (0, 0, 0, 0, 12345)
        controls.append((x, y, width, height, color))

    # Substitute only the Windows control constructor, preserving its stack cleanup.
    put(0x6c3568, 12345)
    cpu.mem_write(0x6bae11, bytes.fromhex('c22800'))
    cpu.hook_add(UC_HOOK_CODE, capture, begin=0x6bae11, end=0x6bae11)

    # Exercise the actual post-MapDialogRect path, including non-grid controls.
    for control in (0x300a, 0x300c, 0x300e, 0x208):
        for units, pixels in [(1, 1), (1, 2), (1, 3), (3, 5), (5, 8)]:
            put(frame+0x30, control)
            put(frame+0x20, units)
            cpu.reg_write(UC_X86_REG_ECX, pixels)
            cpu.reg_write(UC_X86_REG_EDX, 37)
            cpu.emu_start(0x6baea7, 0x6baead, count=20)
            size = struct.unpack('<ii', cpu.mem_read(frame+0x1c, 8))
            assert size == (37, 1 if units == 1 and control != 0x208 else pixels), size

    for control in (0x3006, 0x3001, 0x300a, 0x208):
        put(frame+0x20, 320)
        for height in (1, 2, 15):
            put(frame+0x30, control)
            cpu.reg_write(UC_X86_REG_ECX, 480)
            cpu.reg_write(UC_X86_REG_EDX, height)
            cpu.emu_start(0x6baea7, 0x6baead, count=20)
            size = struct.unpack('<ii', cpu.mem_read(frame+0x1c, 8))
            assert size == (1 if control == 0x3006 else height, 480), size

    for right, left in [(333, 13), (640, 25)]:
        put(frame-0xa4, right)
        put(frame-0xb4, 15)
        for value in (12345, 0x3006, 0):
            stack -= 4
            put(stack, value)
        cpu.reg_write(UC_X86_REG_ESP, stack)
        cpu.emu_start(0x617605, 0x617627, count=40)
        assert controls.pop() == (left, 15, right-left, 1, 0x3006)
        stack += 12
        assert cpu.reg_read(UC_X86_REG_ESP) == stack

    for width in (2, 5):
        for offset, value in [(0x12c, 30), (0x13c, 25), (0xb4, 90), (0xc8, width)]:
            put(frame-offset, value)
        cpu.emu_start(0x6178be, 0x617b31, count=20)
        for close, top, height, color in [(50, 50, 2, 0x300e), (40, 40, 11, 0x300a),
                                           (45, 40, 6, 0x300c), (45, 45, 2, 0x300e)]:
            controls.clear()
            put(frame-0x78, -0x400)  # runtime string temporaries below chart locals
            put(frame-0x144, close)
            cpu.emu_start(0x6179bc, 0x617b31, count=500)
            assert cpu.reg_read(UC_X86_REG_ESP) == stack
            assert controls == [(90+width//2, 30, 1, 25, color),
                                (90, top, 2*(width//2)+1, height, color)], controls


if __name__ == '__main__':
    base = (Path(sys.argv[1]) / 'WSR.EXE').read_bytes()
    for theme in engine.THEMES:
        test_chart(engine.render(base, ['skin', 'hotkeys', 'icon'], theme))
    print('Passed wick and grid sizing, both themes and sizes, gap, rise, fall and flat candles.')
