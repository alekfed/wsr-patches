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
        reg.write_bytes(palette.transform(reg.read_bytes(),dict.fromkeys(palette.DARK,'"1"')))
        original_reg = reg.read_bytes()
        helper.write_bytes(qm)
        exe.write_bytes(base)
        assert install.discover(root) == [exe]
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
                assert (palette.transform(reg.read_bytes())==palette.DARK)==('skin' in options)
                assert (data[0x2ba0ba]==232)==('hotkeys' in options)
                assert ((engine.ASSETS/'icon32.png').read_bytes() in data)==('icon' in options)
                assert engine.read32(data,0x22c) + engine.read32(data,0x228)==len(data)
                run(options)
        reg.write_bytes(reg.read_bytes().replace(b'"a"',b'"b"'))
        run([],undo=True)
        assert reg.read_bytes() == original_reg.replace(b'"a"',b'"b"')
        assert exe.read_bytes()==base and helper.read_bytes()==qm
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
