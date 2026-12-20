#!/usr/bin/env python3
"""Offline, reversible WSR 9.85 installer. Python 3.9+, no dependencies."""
import argparse
import datetime
import json
import os
from pathlib import Path
import plistlib
import shutil
import stat
import subprocess
import sys
import tempfile

import engine
from engine import digest, require
import palette

OPTIONS = ('hotkeys', 'skin', 'icon')
LABELS = ('Extended hotkeys', 'Dark skin and bottle colors', 'Embedded and launcher icon')
HOME = Path.home()
CX = HOME / 'Library/Application Support/CrossOver/Bottles'
WINE = Path(os.environ.get('WINEPREFIX') or HOME / '.wine').expanduser()


def discover(root):
    root = root.expanduser().resolve()
    if root.is_file():
        return [root] if root.name.lower() == 'wsr.exe' else []
    matches = []
    for path, folders, files in os.walk(root):
        folders[:] = [f for f in folders if f.lower() not in
                      ('dosdevices', 'windows', 'steamapps', '.wsr-patches', '.git')]
        for name in files:
            if name.lower() == 'wsr.exe':
                matches.append(Path(path) / name)
    return sorted(matches)


def choose(items):
    require(items, 'No WSR.EXE found. Try --path with the game folder.')
    for n, p in enumerate(items, 1):
        print(f'{n}. {p}')
    if len(items) == 1:
        return items[0]
    idx = int(input('Installation number > '))
    require(1 <= idx <= len(items), 'Invalid number')
    return items[idx - 1]


def locate(args):
    if args.path:
        root = args.path
    elif args.crossover:
        root = CX
    elif args.wine:
        root = WINE
    else:
        print('1. CrossOver bottles   2. Wine prefix   3. Custom location')
        choice = input('Location [1] > ').strip() or '1'
        require(choice in ('1','2','3'), 'Invalid choice')
        if choice == '3':
            path = input('Game folder, prefix or WSR.EXE > ').strip()
            require(path, 'Missing path')
            root = Path(path)
        else:
            root = CX if choice == '1' else WINE
    items = discover(root)
    require(not args.yes or len(items) <= 1, 'Multiple installations. Specify --path.')
    return choose(items)


def paths(exe, prefix=None):
    if prefix is None:
        prefix = next((p.parent for p in exe.parents if p.name == 'drive_c'), None)
    if prefix:
        prefix = prefix.expanduser().resolve()
        require(all(p.parent == prefix for p in exe.parents if p.name == 'drive_c'),
                'The selected prefix does not contain this game')
    result = {'game': exe, 'helper': exe.with_name('QM.EXE')}
    if prefix:
        result['colors'] = prefix / 'user.reg'
        icons = prefix / 'windata/cxmenu/icons/hicolor/32x32/apps'
        candidates = [p for p in icons.glob('*.png') if p.name.lower().endswith('_wsr.0.png')]
        if len(candidates) == 1:
            result['menu'] = candidates[0]
        if (prefix / 'cxbottle.conf').is_file() and prefix.parent == CX.resolve():
            for app in (HOME / 'Applications/CrossOver').glob('**/Wall Street Raider.app'):
                info = plistlib.loads((app / 'Contents/Info.plist').read_bytes())
                if (info.get('CXHelperAppBottleName') == prefix.name and
                        info.get('CFBundleIconFile') == 'CrossOverHelper'):
                    icns = app / 'Contents/Resources/CrossOverHelper.icns'
                    if icns.is_file():
                        result['launcher'] = icns
    return result


def read(path):
    require(path.is_file() and path.resolve() == path, f'Expected regular file at {path}')
    return path.read_bytes()


def atomic(path, before, after):
    with tempfile.TemporaryDirectory(dir=path.parent) as temp:
        f = Path(temp) / path.name
        f.write_bytes(after)
        f.chmod(stat.S_IMODE(path.stat().st_mode))
        require(f.read_bytes() == after and read(path) == before, f'Concurrent change at {path}')
        os.replace(f, path)


def offline(files):
    # Wine rewrites user.reg at shutdown. Never race an open game or registry.
    if shutil.which('lsof'):
        proc = subprocess.run(['lsof','-Fn'] + [str(p) for p in files.values() if p.exists()],
                              capture_output=True, text=True)
        require(proc.returncode == 1 and not proc.stdout.strip(),
                'Close WSR and shut down the selected bottle before applying patches.')
    if 'colors' not in files:
        return
    # Wine names its server directory after the prefix device and inode.
    info = files['colors'].parent.stat()
    server = f'server-{info.st_dev:x}-{info.st_ino:x}'
    if shutil.which('lsof'):
        proc = subprocess.run(['lsof', '-a', '-c', 'wineserver', '-d', 'cwd', '-Fn'],
                              capture_output=True, text=True)
        if proc.returncode == 0:
            names = [Path(row[1:]).name for row in proc.stdout.splitlines()
                     if row.startswith('n')]
            if names and all(name.startswith('server-') for name in names):
                require(server not in names, 'Shut down the selected Wine bottle first.')
                return
    proc = subprocess.run(['ps', '-ax', '-o', 'comm='], capture_output=True, text=True)
    require(proc.returncode == 0, 'Unable to check running Wine sessions')
    if any('wineserver' in Path(s.strip()).name.lower() for s in proc.stdout.splitlines()):
        raise ValueError('Cannot identify the active Wine prefix. Close Wine before editing colors.')


def commit(files, changes, store, dry):
    changes = {k:v for k,v in changes.items() if v[0] != v[1]}
    if not changes:
        print('Already up to date.')
        return
    for key in changes:
        print('Would update' if dry else 'Update', files[key])
    if dry:
        return
    offline({k:files[k] for k in changes})
    store.mkdir(mode=0o700, exist_ok=True)
    stamp = datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    folder = store / stamp
    folder.mkdir(mode=0o700)
    print('Local backup', folder)
    manifest = {}
    for key, (before, after) in changes.items():
        backup = folder / key
        backup.write_bytes(before)
        require(read(backup) == before, 'Backup verification failed')
        manifest[key] = dict(path=str(files[key]), before=digest(before), after=digest(after))
        if key == 'colors':
            manifest[key]['palette'] = palette.transform(after)
    (folder / 'manifest.json').write_text(json.dumps(manifest, indent=2))
    done = []
    try:
        for key,(before,after) in changes.items():
            atomic(files[key], before, after)
            done.append(key)
            require(read(files[key]) == after, 'Installation verification failed')
        (folder / 'complete').touch()
    except BaseException:
        for key in reversed(done):
            before, after = changes[key]
            atomic(files[key], after, before)
        raise
    print('Verified. Reopen the game.')


def history(store):
    require(not store.is_symlink(), 'Unexpected backup symlink')
    if not store.exists():
        return []
    entries = []
    for p in sorted(store.iterdir()):
        require(not p.is_symlink(), 'Unexpected symlink in backups')
        if (p / 'complete').is_file():
            entries.append((p,json.loads(read(p / 'manifest.json'))))
    return entries


def snapshot(folder, key, meta, files):
    require(key in files and str(files[key]) == meta['path'], 'Backup path mismatch')
    saved = read(folder / key)
    require(digest(saved) == meta['before'], 'Damaged backup')
    return saved


def plan(files, options, undo=False):
    exe = files['game']
    store = exe.parent / '.wsr-patches'
    records = history(store)
    first, last = {}, {}
    for folder, items in records:
        for key, meta in items.items():
            first.setdefault(key, (folder,meta))
            last[key] = folder,meta
    changes = {}

    def current(key):
        require(key in files, f'Cannot find {key}. For external installs specify --prefix.')
        raw = read(files[key])
        if key in last:
            meta = last[key][1]
            valid = (palette.transform(raw) == meta['palette'] if key == 'colors'
                     else digest(raw) == meta['after'])
            require(valid, f'{files[key]} changed outside the installer. No changes made.')
        return raw

    def initial(key):
        folder, meta = first[key]
        return snapshot(folder,key,meta,files)

    if undo:
        require(records, 'No installer backup found')
        for key in first:
            before, restore = current(key), initial(key)
            if key == 'colors':
                restore = palette.transform(before, palette.transform(restore))
            changes[key] = before, restore
        return store, changes

    before = current('game')
    base = initial('game') if 'game' in first else before
    if digest(base) == engine.KEYS:
        base = read(exe.with_name('WSR.EXE.pre-hotkeys'))
    require(digest(base) == engine.ORIGINAL, 'Unsupported build. Expected the original retail WSR 9.85.')
    changes['game'] = before, engine.render(base, options)
    if 'skin' in options or ('icon' in options and files['helper'].exists()) or 'helper' in first:
        old = current('helper')
        helper = initial('helper') if 'helper' in first else old
        require(digest(helper) == engine.QM, 'Unrecognized QM.EXE')
        if 'skin' in options:
            helper = engine.alerts(helper)
        if 'icon' in options:
            data = bytearray(helper)
            engine.icon(data, helper=True)
            helper = bytes(data)
        changes['helper'] = old, helper
    if 'skin' in options or 'colors' in first:
        old = current('colors')
        print('Shared Windows colors affect every app in', files['colors'].parent)
        values = palette.DARK if 'skin' in options else palette.transform(initial('colors'))
        changes['colors'] = old, palette.transform(old, values)
    for key,name in [('menu','wsr.png'),('launcher','wsr.icns')]:
        if key in first or ('icon' in options and key in files):
            old = current(key)
            changes[key] = old, (engine.ASSETS/name).read_bytes() if 'icon' in options else initial(key)
    return store, changes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument('--path', type=Path, help='WSR.EXE, game folder or search root')
    source.add_argument('--crossover', action='store_true')
    source.add_argument('--wine', action='store_true')
    parser.add_argument('--prefix', type=Path, help='Wine prefix for games outside drive_c')
    action = parser.add_mutually_exclusive_group()
    action.add_argument('--only', nargs='+', choices=OPTIONS, help='Exact desired patch set')
    action.add_argument('--undo', action='store_true', help='Restore pre-installer state')
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--yes', action='store_true', help='Accept defaults and skip confirmation')
    args = parser.parse_args()
    exe = locate(args)
    files = paths(exe,args.prefix)
    options = args.only or list(OPTIONS)
    if not (args.only or args.yes or args.undo):
        options = [k for k,label in zip(OPTIONS,LABELS)
                   if input(label + ' [Y/n] > ').lower().strip() not in ('n','no')]
    require(options or args.undo, 'Nothing selected. Use --undo to restore the initial state.')
    print('Restore pre-installer state' if args.undo else 'Desired patches: ' + ', '.join(options))
    store, changes = plan(files, options, args.undo)
    if not args.dry_run and not args.yes:
        commit(files,changes,store,True)
        if all(a == b for a,b in changes.values()) or input('Apply these changes? [y/N] > ').strip().lower() not in ('y','yes'):
            return
    commit(files,changes,store,args.dry_run)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, EOFError, KeyboardInterrupt) as exc:
        sys.exit(str(exc) or 'Cancelled')
