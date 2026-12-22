"""Integration checks with local, user-supplied game files. Never edit the source."""
from contextlib import redirect_stdout
import io
from itertools import combinations
from pathlib import Path
import tempfile
import sys
from unittest.mock import patch

import engine
import install
import palette


# Proof with Broad Street and Hudson engravings, indexed by hotkeys + 2*icon.
PROOF = (
    'dfa032776f5d5b0c868f683b11172a3030b67972f290e84c1cdb64c627023b92',
    '4f51a9781b69c02a33e70ef9dd1600994112cafc1206d7422acede1200988f92',
    '7fe3f1bc88032fa7fec1e59793a5a6f8eb568da20e94f76a66d5b072627fa698',
    'e196f9cd581c277febea65e540a2e5dc1eaae37f0af00bc951b3d61546dc326b',
)

def check_editions(dark, light, options):
    # Compare every byte, allowing only known display operands and bitmaps.
    assert engine.digest(light) == PROOF[('hotkeys' in options) + 2*('icon' in options)]
    assert len(light) == len(dark)
    assert light[0x240:0x248] == b'.paint\0\0'
    assert engine.read32(light, 0x254) == len(light)-2048
    assert engine.read32(light, 0x264) == 0x60000020
    assert light[-2048:] == bytes.fromhex((engine.ASSETS/'gazette.txt').read_text()).ljust(2048, b'\0')
    assert dark[-512:-42] == light[-512:-42]  # entire report painter
    assert dark[0x2277d8:0x22781b:33] == bytes([19,32,32])
    assert dark[0x5335:0x533a] == bytes.fromhex('68fff4e800')
    assert dark[0x5336+33:0x5336+67:33] == bytes([9,9])
    assert dark[0x956d:0x9570] == bytes.fromhex('50443c')
    normalized = bytearray(light)

    def ignore(pos, length):
        normalized[pos:pos+length] = dark[pos:pos+length]

    ignore(0x248, 4)  # virtual length of .paint
    ignore(len(light)-2048+112, 56)
    for pos in (380, 524):
        ignore(len(light)-2048+pos, 3)
    ignore(len(light)-2048+482, 9)
    ignore(len(light)-42, 20)
    ignore(0x5335, 19)  # ticker switch ink
    for pos in (0x945f, 0x9485, 0x950f, 0x956c, 0x959c, 0x9602, 0x962f,
                0x965c, 0x968c, 0x96e9, 0x97e5, 0x9a68):
        ignore(pos+1, 3)
    for pos in (0x53aa, 0x562a, 0x5992, 0x5a06, 0x5a7a, 0x61ba, 0x6c9a, 0x6d0e, 0x721d):
        ignore(pos, 3)
    for pos in range(0x14feb7, 0x150af4, 0x74):
        if pos == 0x150a7f:
            expected = (19,9,9)
        elif pos == 0x1500fb or pos >= 0x15066b:
            expected = (19,32,32)
        else:
            expected = (11,32,32)
        assert dark[pos:pos+67:33] == bytes(expected)
        for offset in (0,33,66):
            ignore(pos+offset,1)
    for call in (0x14e461, 0x14e4a3, 0x14e4e5, 0x14e539,
                 0x14e5a5, 0x14e5e7, 0x14e629, 0x14e675):
        assert dark[call-11:call] == bytes.fromhex('31c068040000505050b006')
        ignore(call-11,11)
    resources = engine.read32(dark, 0x204)
    ignore(resources + 0x180 + 40, 37744)
    ignore(resources + 0x9518 + 40, 314580)
    assert normalized == dark


def test(source):
    assert palette.REGISTRY['dark']['HilightText'] == '"255 244 232"'
    assert palette.REGISTRY['dark']['Hilight'] == '"0 109 112"'
    press = palette.REGISTRY['light']
    assert press['ButtonFace'] == press['Window']
    assert press['ButtonDkShadow'] == press['ButtonLight'] != press['ButtonFace']
    assert press['ButtonShadow'] == press['ButtonHilight'] != press['ButtonFace']
    assert press['WindowFrame'] == press['ButtonDkShadow']
    base = (source / 'WSR.EXE').read_bytes()
    qm = (source / 'QM.EXE').read_bytes()
    assert engine.digest(base) == engine.ORIGINAL and engine.digest(qm) == engine.QM
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        folder = root / 'drive_c/Program Files (x86)/wsr'
        folder.mkdir(parents=True)
        exe = folder / 'WSR.EXE'
        helper = folder / 'QM.EXE'
        reg = root / 'user.reg'
        reg.write_bytes(b'WINE REGISTRY Version 2\n\n[Elsewhere]\n"Other"="a"\n')
        reg.write_bytes(palette.transform(reg.read_bytes(),dict.fromkeys(palette.REGISTRY['dark'],'"1"')))
        original_reg = reg.read_bytes()
        helper.write_bytes(qm)
        exe.write_bytes(base)
        assert install.discover(root) == [exe]
        viewer = folder / 'wsrhelp.exe'
        original_viewer = source / viewer.name
        if original_viewer.exists():
            viewer.write_bytes(original_viewer.read_bytes())
        paths = install.paths(exe)
        def run(options, undo=False, dry=False):
            store, changes = install.plan(paths,options,undo)
            install.commit(paths,changes,store,dry)
        run(install.OPTIONS,dry=True)
        assert exe.read_bytes()==base and not (folder/'.wsr-patches').exists()
        for count in range(1,4):
            for options in combinations(install.OPTIONS,count):
                run(options)
                data = exe.read_bytes()
                assert data == engine.render(base,options)
                if 'skin' in options:
                    edge = bytes.fromhex('68 00020000')
                    assert data[0x18c9a:0x18c9f] == data[0x4c52:0x4c57] == edge
                    assert data[0x18ca2:0x18ca7] == base[0x18ca2:0x18ca7]
                alert = helper.read_bytes()
                expected = engine.alerts(qm) if 'skin' in options else qm
                if 'icon' in options:
                    png = (engine.ASSETS/'icon32.png').read_bytes()
                    assert alert[0x86b0:0x86b0+len(png)] == png
                    group = engine.read32(alert, 0x8690) - 0xa000 + 0x8600
                    assert engine.read32(alert, group+14) == len(png)
                    assert alert[engine.read32(alert, 0x22c):] == qm[0x8a00:]
                    assert alert[0x400:0x8600] == expected[0x400:0x8600]
                else:
                    assert alert == expected
                assert (palette.transform(reg.read_bytes())==palette.REGISTRY['dark'])==('skin' in options)
                assert (data[0x2ba0ba]==232)==('hotkeys' in options)
                assert ((engine.ASSETS/'icon32.png').read_bytes() in data)==('icon' in options)
                assert engine.read32(data,0x22c) + engine.read32(data,0x228)==len(data) - (2048 if 'skin' in options else 0)
                run(options)
                if 'skin' in options:
                    for mode in ('light', 'light', 'dark'):
                        store, changes = install.plan(paths, [], theme=mode, switch=True)
                        install.commit(paths, changes, store, False)
                        assert exe.read_bytes() == engine.render(base, options, mode)
                        assert palette.transform(reg.read_bytes()) == (
                            palette.REGISTRY['light'] if mode == 'light' else palette.REGISTRY['dark'])
                        expected = bytearray(engine.alerts(qm, mode))
                        if 'icon' in options:
                            engine.icon(expected, helper=True)
                        assert helper.read_bytes() == expected
                        game = exe.read_bytes()
                        assert engine.read32(game, 0x2afe) == 0x5000010e  # borderless masthead
                        assert game[0x16dd9] == 7  # monospace report
                        for pos in (0x16951, 0x171ed, 0x20baa8, 0x20d24e, 0x283f3e, 0x284448):
                            assert game[pos+1] == 0
                        if viewer.exists():
                            help_data = viewer.read_bytes()
                            assert help_data[0xcc5c:0xcc7c] == (b'Arial' if mode == 'light' else b'PT Serif').ljust(32, b'\0')
                            assert engine.read32(help_data, 0xcc50) == 700
                            assert help_data[0xce00:] == original_viewer.read_bytes()[0xcc00:]
                        # Runtime InputBox and separate QM alert font.
                        assert game[0x2b76ca] == 0xe8
                        assert 0x2b76cf + engine.read32(game, 0x2b76cb) == 0x2c1560
                        assert game[0x2c1577:0x2c157c] == bytes([0xbe,101,102,1,2])
                        assert game[0x2c1e9c:0x2c1ea2] == b'Menlo\0'
                        assert 0x11a3 + engine.read32(expected, 0x119f) == 0x7340
                        face = b'PT Serif'
                        assert expected[0x739c:0x73bc] == face.ljust(32, b'\0')
                        assert expected[0x739a] == 4
                        assert engine.read32(expected, 0x7390) == 400
                        label_slot = 6
                        assert game[0x2c1dc2:0x2c1dc5] == bytes([0x8b, 0x5b, 4*label_slot])
                        assert game[0x2c1e23:0x2c1e26] == bytes([202, 234, 0])
                        assert engine.read32(game, 0x2c1d06) == 2**32 - 12
                        assert game[0x4d2d] == 0
                        for site in (0x1546d, 0x18be9):
                            assert game[site] == 8
                        assert b'tahoma' not in game.lower()
                        for font in (0x2c1d06, 0x2c1e40, 0x2c1ec0):
                            assert game[font+28:font+60] == face.ljust(32, b'\0')
                            bold = font == 0x2c1d06
                            assert engine.read32(game, font+16) == (700 if bold else 400)
                            assert game[font+26] == 4
                        for pos in (0x569e, 0x5712):
                            bg = 0
                            assert game[pos:pos+67:33] == bytes([14, bg, bg])
                        for state in range(6):
                            pos = 0x17679 + state*29
                            assert game[pos:pos+11:10] == bytes([14, 32])
                        # Theme font in both diagram headings, the company, quote and scale.
                        for site in (0x54efe9, 0x54f341, 0x54f3b7, 0x615436, 0x61777b):
                            pos = site - 0x400c00
                            assert game[pos:pos+3] == bytes.fromhex('6a00bb')
                        diagram = game[0x54efc0-0x400c00:0x55066a-0x400c00]
                        assert diagram.count(bytes.fromhex('6801030050')) == 24
                        assert diagram.count(bytes.fromhex('6801020050')) == 1
                        assert diagram.count(bytes.fromhex('6801024050')) == 2
                        assert diagram.startswith(bytes.fromhex('6881024050'))
                        for index in range(7):
                            pos = 0x214b7e + index*0x74
                            assert game[pos:pos+67:33] == bytes([19, 0, 0])
                        for pos in [0x1500fb, *range(0x15066b, 0x150a7f, 0x74), 0x150af3]:
                            assert game[pos] == 19
                        assert game[0x150a7f] == (19 if mode == 'dark' else 15)
                        c = palette.THEMES[mode]
                        # Quote, news, dashboard fields, menu and report use ink.
                        for pos in (0xa184d, 0x5238, 0x5b62, 0x6c26, 0x1588b, 0x17582):
                            assert game[pos] == 19
                        assert game[0x97e6:0x97e9] == bytes.fromhex(c['text'])
                        assert game[0x9460:0x9463] == bytes.fromhex(c['base'])
                        assert expected[0x1aad:0x1ab0] == bytes.fromhex(c['text'])
                        resources = engine.read32(game, 0x204)
                        headline, banner = resources + 0x180, resources + 0x9518
                        for offset, role in [(headline, 'base'), (banner, 'surface')]:
                            assert game[offset+40:offset+43] == bytes.fromhex(c[role])[::-1]
                        heading = bytes.fromhex('68' + c['heading'] + '00')
                        assert game[0x5300:0x7300].count(heading) == 9
                        assert game[0x6146] == 14  # Ticker
                        assert bytes.fromhex(c['headline'])[::-1] in game[headline+40:banner]
                        if mode == 'light':
                            check_editions(data, game, options)
                        edition = 'press' if mode == 'light' else 'evening'
                        for offset, name in ((banner, 'banner'), (headline, 'headline')):
                            pixels = (engine.ASSETS / f'{edition}-{name}.bgr').read_bytes()
                            assert game[offset+40:offset+40+len(pixels)] == pixels
        # Wine can flush unrelated settings while the launcher waits.
        def closing():
            reg.write_bytes(reg.read_bytes().replace(b'"a"', b'"b"'))
        with patch.object(install, 'offline', side_effect=[install.BottleBusy(), None]), \
                patch.object(install.time, 'sleep', side_effect=lambda _: closing()):
            install.startup_switch(paths, 'light')
        assert b'"Other"="b"' in reg.read_bytes()
        assert palette.transform(reg.read_bytes()) == palette.REGISTRY['light']
        with patch.object(install, 'offline', side_effect=install.BottleBusy()):
            try:
                install.startup_switch(paths, 'dark', timeout=0)
            except install.BottleBusy:
                pass
            else:
                raise AssertionError('Busy bottle did not time out')
        assert palette.transform(reg.read_bytes()) == palette.REGISTRY['light']
        run([],undo=True)
        assert reg.read_bytes() == original_reg.replace(b'"a"',b'"b"')
        assert exe.read_bytes()==base and helper.read_bytes()==qm
        if viewer.exists():
            assert viewer.read_bytes() == original_viewer.read_bytes()
        helper.write_bytes(b'unknown')
        try:
            run(install.OPTIONS)
        except ValueError:
            pass
        else:
            raise AssertionError('Modified helper accepted')
        assert exe.read_bytes()==base
        helper.write_bytes(qm)
        original = install.atomic
        def fail_second(p,a,b):
            if p==helper:
                raise OSError('Simulated write failure')
            original(p,a,b)
        with patch.object(install,'atomic',fail_second):
            try:
                run(install.OPTIONS)
            except OSError:
                pass
            else:
                raise AssertionError('Rollback not exercised')
        assert exe.read_bytes()==base and helper.read_bytes()==qm
        exe.write_bytes(b'unknown')
        try:
            run(install.OPTIONS)
        except ValueError:
            pass
        else:
            raise AssertionError('Unknown build accepted')
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp).resolve()/'WSR.EXE'
        exe.write_bytes(engine.render(base,['hotkeys']))
        exe.with_name('WSR.EXE.pre-hotkeys').write_bytes(base)
        paths = install.paths(exe)
        run(['icon'])
        assert exe.read_bytes()==engine.render(base,['icon'])
        run([],undo=True)
        assert engine.digest(exe.read_bytes())==engine.KEYS


if __name__ == '__main__':
    with patch.object(install,'offline'), redirect_stdout(io.StringIO()):
        test(Path(sys.argv[1]))
    print('Passed combinations, reapply, undo, legacy migration, refusal and rollback checks.')
