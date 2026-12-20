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


def test(source):
    dawn = palette.REGISTRY['light']
    assert dawn['ButtonLight'] == dawn['ButtonDkShadow'] == dawn['ButtonFace']
    assert dawn['ButtonShadow'] == dawn['ButtonHilight']
    assert dawn['ButtonShadow'] != dawn['ButtonFace']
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
                assert engine.read32(data,0x22c) + engine.read32(data,0x228)==len(data)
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
                        assert game[0x16dd9] == 7  # monospace report
                        for pos in (0x16951, 0x171ed, 0x20baa8, 0x20d24e, 0x283f3e, 0x284448):
                            assert game[pos+1] == 0
                        if viewer.exists():
                            help_data = viewer.read_bytes()
                            assert help_data[0xcc5c:0xcc62] == b'Arial\0'
                            assert engine.read32(help_data, 0xcc50) == 700
                            assert help_data[0xce00:] == original_viewer.read_bytes()[0xcc00:]
                        # Runtime InputBox and QM alert use the dashboard weight.
                        assert game[0x2b76ca] == 0xe8
                        assert 0x2b76cf + engine.read32(game, 0x2b76cb) == 0x2c1560
                        assert game[0x2c1577:0x2c157c] == bytes([0xbe,101,102,1,2])
                        assert game[0x2c1e9c:0x2c1ea2] == b'Menlo\0'
                        assert 0x11a3 + engine.read32(expected, 0x119f) == 0x7340
                        assert expected[0x739c:0x73a2] == b'Arial\0'
                        assert engine.read32(expected, 0x7390) == 700
                        assert game[0x2c1dc2:0x2c1dc5] == bytes.fromhex('8b5b00')
                        assert game[0x2c1e23:0x2c1e26] == bytes([202, 234, 0])
                        assert engine.read32(game, 0x2c1d06) == 2**32 - 12
                        for site in (0x4d2d, 0x1546d, 0x18be9):
                            assert game[site] == 8
                        assert b'tahoma' not in game.lower()
                        assert game[0x2c1e40:0x2c1e7c] == game[0x2c1d06:0x2c1d42]
                        for font in (0x2c1d06, 0x2c1e40, 0x2c1ec0):
                            assert game[font+28:font+34] == b'Arial\0'
                            assert engine.read32(game, font+16) == 700
                        for pos in (0x569e, 0x5712):
                            assert game[pos:pos+67:33] == bytes([14, 32, 32])
                        for state in range(6):
                            pos = 0x17679 + state*29
                            assert game[pos:pos+11:10] == bytes([14, 32])
                        # Arial Bold in both diagram headings, the company, quote and scale.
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
                            assert game[pos] == (19 if mode == 'light' else 0)
                        assert game[0x150a7f] == (0 if mode == 'dark' else 15)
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
                        # Only chart colors may appear across the former photo.
                        row = banner + 40 + 50*2996
                        allowed = {bytes.fromhex(c[k])[::-1] for k in ('surface','grid','gain','loss')}
                        assert all(game[i:i+3] in allowed for i in range(row, row+570*3, 3))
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
