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
import time

import engine
from engine import digest, require
import palette

OPTIONS = ('hotkeys', 'skin', 'icon')
LABELS = ('Extended hotkeys', 'Dashboard skin, candlestick charts and bottle colors', 'Embedded and launcher icon')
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


class BottleBusy(ValueError):
    """Wine still owns the game or its registry."""


def offline(files):
    # Wine rewrites user.reg at shutdown. Never race an open game or registry.
    if shutil.which('lsof'):
        proc = subprocess.run(['lsof','-Fn'] + [str(p) for p in files.values() if p.exists()],
                              capture_output=True, text=True)
        if proc.returncode != 1 or proc.stdout.strip():
            raise BottleBusy('Close WSR and shut down the selected bottle before applying patches.')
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
                if server in names:
                    raise BottleBusy('Shut down the selected Wine bottle first.')
                return
    proc = subprocess.run(['ps', '-ax', '-o', 'comm='], capture_output=True, text=True)
    require(proc.returncode == 0, 'Unable to check running Wine sessions')
    if any('wineserver' in Path(s.strip()).name.lower() for s in proc.stdout.splitlines()):
        raise BottleBusy('Cannot identify the active Wine prefix. Close Wine before editing colors.')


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


def resolve_theme(theme):
    if theme != 'system':
        return theme
    require(sys.platform == 'darwin', 'System appearance requires macOS.')
    script = ('ObjC.import("Foundation"); '
              '$.NSUserDefaults.standardUserDefaults.stringForKey("AppleInterfaceStyle").js || "Light"')
    proc = subprocess.run(['/usr/bin/osascript', '-l', 'JavaScript', '-e', script],
                          capture_output=True, text=True)
    name = proc.stdout.strip().lower()
    require(proc.returncode == 0 and name in ('light', 'dark'), 'Cannot read macOS appearance')
    return name


def plan(files, options, undo=False, theme='dark', switch=False):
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
    if switch:
        require('game' in first, 'Install the skin first with install.py.')
        # Match the installed build, including pre-theme installer versions.
        # Earlier builds before the text and button contrast fixes.
        legacy = {
            # Before the stock symbol field gained a client edge.
            '4608d424b700735e12419b5d9f3a70a9ba16d107457679e90e305084f26515c8': ['skin'],
            'dcff13313aba0c3c1af5a2d375a9dc818b8321076da291fb55001ca91d523af9': ['skin'],
            'bac88aa57cd84dce9f2384539df1e105e92073eb898ab584046050bd54da7354': ['skin', 'hotkeys'],
            '8531b4880d0b97214473a22d60cd968563ab5988d4bbd56e0aec8265169b34fb': ['skin', 'hotkeys'],
            '103e8cb071d8cb6905b6a8a2c17fabadcbfffb64db8db2a1ffa25dc8ce0c983f': ['skin', 'icon'],
            '7ee73f448718df63a744e5370f32265218beaa32002bb7d70d2ce6bdb463b8bd': ['skin', 'icon'],
            '3e18f7bc4b98e6d9572c9a1324af683c92e1e1190ccaa2c489f513ca09ab58c0': ['skin', 'hotkeys', 'icon'],
            '72178f7254f7ef459f4726a67d19716cfe7f46f6674cf828d95a214414578410': ['skin', 'hotkeys', 'icon'],
            # Narrow bodies with dialog-scaled wicks.
            'c88f02cc41eee06ca59235c0bd024d23cabfc134c938f6e845b2ba3ef7148816': ['skin'],
            '6ea070df51293557a5426c3106d71dc561132ae453d0b2594e9c136152f76bd2': ['skin'],
            '9cd2bd9a0eafc82bcc8f331fe24666fd83ab259e7823e6f755f456f001a56f25': ['skin', 'hotkeys'],
            'cce54aa109089f4f2318bbf64450f69ddf0c0d451f0254a7aa27a1687ab9cded': ['skin', 'hotkeys'],
            '0eedb15dfcb09f0c5f2c001d0b66f1e0c1c2b7874ce83d84b637848a3bb50afe': ['skin', 'icon'],
            '26a50d22ec8a14821c6d88e106d8e4eb5953dc3aadf749185094d0710985747f': ['skin', 'icon'],
            '3a9c3bb0298ced5a3b986e6cdff9225876f0e427134a1efa53a6294a7f686875': ['skin', 'hotkeys', 'icon'],
            '3fbc2aff4ff93c489030e4b6a3f9f0710f3773c08946b5fe559f630b236d145a': ['skin', 'hotkeys', 'icon'],
            # Full-width candle bodies.
            'e90789941f0cc03ad449b66734800546f9f0aceb9740ff4d7611b0fd72bacfaa': ['skin'],
            '52077a73d0ed02651a08ad635fb97eacaad713a6855751b314773bf3964f4dca': ['skin'],
            '3e620c34dfe8dce3dde6b6236985e08b422b7df99f01bd6a41710fb206a3f159': ['skin', 'hotkeys'],
            'fceb8dc328a0fe5a5e314dde8542cb73c88433796afd2d996720cafc8d9c6f7c': ['skin', 'hotkeys'],
            '4ed0f2c1cbeeac90105515d6d86ca32435d86b28bf27e725ad17608a601310f4': ['skin', 'icon'],
            'f97af632210e19c7b5ba8224be8a8b24172430015be79e5fbe14728ff32fa1d8': ['skin', 'icon'],
            '1d600b4b125dba40fc93e68003535305b6573fc7eaf3e3b668e9b583630e1e18': ['skin', 'hotkeys', 'icon'],
            'df7f36f077110319d1ab962386c1930987a27bfc8cf0c94f5c0c0a2120687dc2': ['skin', 'hotkeys', 'icon'],
            # First monthly candle release.
            '55451c7a5f6fe13795877eb6d8059b7b5754193db988f48a43e784e19f4a6a6c': ['skin'],
            '2c20fb85e0447c31978b38d248ceec221019e06fb747ca6dba92625ac27023e1': ['skin'],
            '97aa9def17a52b603ff9a4ebeb327eedf5e55128ba12aaa3917e30bad854794a': ['skin', 'hotkeys'],
            '29d1be99a47b667d2980a3e1da59df26e190c3bd26f3523285cc99142df5010f': ['skin', 'hotkeys'],
            '8e45b83f5b0052ff84a854e69500863d8e925b4555b544ff4998a262594ef9cb': ['skin', 'icon'],
            'b84e2083f3760617a985c4b2d368f464dc933b70fe418d1bd000a0ab82dffb2d': ['skin', 'icon'],
            '79b07d7492982cb78a2e5bb02b79d24ce63fd91b8ffd6e00ec5e6e75a542a3b8': ['skin', 'hotkeys', 'icon'],
            '3acd216b5a7c0ae75b3eeca2081cfac24e6f2593613f4e178af2f7c53a76ac4b': ['skin', 'hotkeys', 'icon'],
            'cc7f04a79a5fb7259e35c3aef41d6d3398a847199b949ef33ef94744e8b8be61': ['skin', 'hotkeys', 'icon'],
            # Before monthly candlesticks.
            '13fbac834a6c166a32ca76b0e3f4f25aacc54502c2f09c495f70d8dbf3a94d6a': ['skin'],
            '31dc6265d8c5fa40d2d99bf09a87976eaf2ece7b158b6df17cd470c2ac0d6ba5': ['skin'],
            'b42ee5128b90281d56c29fe40337ef759794d13f7a82db544918b1e8b3e17871': ['skin', 'hotkeys'],
            'c427edf27a0734c441059214b0b67deabb610e9da06fc9381ed1b2f3ec6bfbf8': ['skin', 'hotkeys'],
            'eec231e7e3d69cd559388b9b124b8041eeae3ddd4af6ef5db5919791dcd61573': ['skin', 'icon'],
            'c70e67822de13f6ab1337376a06f65a0c527d975ed2c98460ce7223bb2f38208': ['skin', 'icon'],
            'e04502800a68b91041463ea309356b2981abf2f44d5f9ad057695149cc15cdee': ['skin', 'hotkeys', 'icon'],
            '9a4ec6aa1c2569262d89549cb4767b964686ad88be66bc14afb0afd28193709f': ['skin', 'hotkeys', 'icon'],
            # Initial Rosé Pine release.
            '22e1a86ab20c164dd4dc875fbd73ef733a91d56989be7983f4147e2dc34e15ab': ['skin'],
            '222e5009eb735dd3b0ec98b58180345d2976eb8e372c48025986c1967b12eaad': ['skin', 'hotkeys'],
            '666abf9955ead78428fc62fc845fd7233a28c44091c2d88654f867797695a4cd': ['skin', 'icon'],
            '1b4379d91567f92c2d73d090a869481cabf026233a323bd9d6788ba781ebcf1a': ['hotkeys', 'skin', 'icon'],
            'a1f8f881911b2f815ad9214afc29bbb07b6bc78b063cbfd0eb4ef34e5d9b6527': ['skin'],
            '7b55b940e08b2341d4b5ed2226599fb3ec737ac47c729074fb1472461e2d7279': ['skin', 'hotkeys'],
            '29cc6279ec1f8782797fd9950d2cb6ed76f397f4b2bd072e50b3661db424f4f0': ['skin', 'icon'],
            'f16c93b750369f133e049027dc8841d61fe40aaf57cada443b21e186a7a6a8c7': ['hotkeys', 'skin', 'icon'],
            # Last mint themes with standard buttons.
            'af7e244da2c3929568f982a66d029dc5ecb9054a49b00ca53eed1b744dcb1f70': ['skin'],
            '9518e2c9fcb52d7d9dde16817cf1973363d25c89116c862cb333129f468193ea': ['skin', 'hotkeys'],
            'e1b406a5600bab41a526a0286df59adb5aed8daaa873ebce765d4649763fe69d': ['skin', 'icon'],
            '2c88248c096c8d87a8e8ced78145975c42984d904123c0f1c0c1206db313399d': ['hotkeys', 'skin', 'icon'],
            '93e17f411ee1d9f0540e27d0770e4d9d3b531b6f624deaab9c653bb8cbde7b5e': ['skin'],
            'ddfa83100b0e5a3579ddc95ee1e7cceaf7347836dd17ac42d109658ecc91127d': ['skin', 'hotkeys'],
            '676eb9b993dc81224264bb0659d66bb5d64e7f6ff5b70bce3b6cb921c9630c1c': ['skin', 'icon'],
            '4c3e1056bbacb0bfe1aac7bd06c461df691978ad8ca1f80023c6f8ced4e8068d': ['hotkeys', 'skin', 'icon'],
            '9442044112b267541842244bbe928bb8ce8ecd9db3ecd5e09fc181195f5366b6': ['skin'],
            engine.ATLAS: ['skin','hotkeys'],
            'f3905201bba0dfdb9d0f195bcb2d7477e1d309ca51ed28e315e5276b7f497834': ['skin','icon'],
            '6a5ce19c3d047d0adbeea7b1e3a6fdc8a7ec036d7ad57d1abd0d812753f1e3a6': list(OPTIONS),
            'be12c0306bb754c095b4a05240afd1a893d34f8395024f68206b95a25bbaf75a': ['skin'],
            'b95b25e5cb25e561a71c5467373f1a63e6942ca5d27fc7425f410f50630f0f11': ['skin','hotkeys'],
            'edcf59ca2c905da69a5ee8360e246ea683e39a531f7d6815ca8def84da93f670': ['skin','icon'],
            '9cd7e1b8e5d8f71b6507953083c896e8a684dfeb84d436076a792b8768a2f3ec': list(OPTIONS),
            '32e0daf203390a2ee3847ee89d560ae1966246da73de854625b2883ec99be29b': ['skin'],
            '67b58a26c7cee9f08da75e60595caaa3d92663e8426453aff2c72ff52051b5f9': ['skin','hotkeys'],
            'fe2e7c93926129b6c80441509c5825b5499151e70f9808bcf34cb095d9a2520a': ['skin','icon'],
            '10501cfcb757c61b7455880e49db7715a7082888b77c59b23c91e033d90a8e4e': list(OPTIONS),
            # Previous regular-weight information panes
            '882fa3ed68a1cf7116d620f5e475c4c9e4fe2eb5d04b5c0ddc5abb37c6606ff4': ['skin'],
            '6f9f3a7d165c50784f08fe96b731e235450d17e3c84f632a03635570d9bb56c9': ['skin', 'hotkeys'],
            '677a80262e964c0f25b2f5afe5e79a161abe35f28a5e9d6b775aec5a36757396': ['skin', 'icon'],
            '53664929969e50592546969695184f97be96c96adbd0ec376d149b17f8b1163e': ['hotkeys', 'skin', 'icon'],
            'd5491207c3953eea5fd49660ca043fd823e84d836f040adb158d774d3cbda2f4': ['skin'],
            'dce16dd92b0c6a5f38255cbce07640e2d849fd25b34179cf74f850777116e23d': ['skin', 'hotkeys'],
            'dd483f5293241893c9a4daf94e0077547173d9be0e9c035f9c70080c7d883067': ['skin', 'icon'],
            '9cef245af0db3614003aa8ea2f4e56cf3a5b8c00e70dfc1b70ec66ddf2a496e0': ['hotkeys', 'skin', 'icon'],
            # Previous regular-weight dashboard
            '1b17c0116526cdb0d52867ad32332d740eaf2e5bca6e2917f9ddb15f305b4b79': ['skin'],
            '69c990a812123cf9cdbbbde844f431cb619d2fbdcfe44ce4c9a1d76477645cf2': ['skin', 'hotkeys'],
            'e522882c9bd8ec4f80436f84135a9ee50f3ebcfb9e88c7656e5039bbacad7c32': ['skin', 'icon'],
            '71a6e1ea9188f4691449c170ff4398d252b89e3c257d5e11b896d991b2d8047e': ['hotkeys', 'skin', 'icon'],
            '2e3377d41a4f175334d4770574a7094577851607536f855eca45f7f3db7e67f6': ['skin'],
            '3fb6ca8bd1bb72c28cf3dcf1a58f7130a123c25a0c97accaf18655631197397e': ['skin', 'hotkeys'],
            'e8617f53d056a3afefc46677069ff89507917b4198edec9a247fa02e79a45e3d': ['skin', 'icon'],
            'ab141c3b5c71ab5b8bc86270aa6c8766fa4b83b035638ba65977e2572852199d': ['hotkeys', 'skin', 'icon'],
            # Dashboard and notes bold, other Arial still regular
            '183c6cfa9b84e88667675e2464599cfe28854e42b0ab83071847259714d6e155': ['skin'],
            '4f2e99e0af12c45c5da672f20177d1e0faaa7c61c551c8f5fd1ced063dc5abf3': ['skin', 'hotkeys'],
            '7ec0857f373273aa2e2652aad51aaec84b00982bcbab6cb664ba258cdcaded44': ['skin', 'icon'],
            'c50d7e5b9ca83da076b93011b82f751abb51732e7de00264e175b31afd924723': ['hotkeys', 'skin', 'icon'],
            '367ee2e7e60c6fb4990d19d87eb79f3a794f025fd54662066ffdde0c8f75de4f': ['skin'],
            '495d671e9e540ee70189ba5408b60b8e8fa2e5076814b4a7afbcf50050cc9b7e': ['skin', 'hotkeys'],
            '0cf04948ea53f3490d9e17ec8af8c11d310f542795eb2c3b816244f4cdb1f08a': ['skin', 'icon'],
            'ab409d21736543f075cdc3ecf446b4081feaa44ce863a1fec2ceae36b6871df3': ['hotkeys', 'skin', 'icon'],
            # Before dashboard input fonts
            'a4e2aa85da119474a6e93c9284e4b6eaef6f314b9685ad340aebb15c2b15e69d': ['skin'],
            '3f4ad24980797ff703a72bc55311496b061def5cf43bb8269176f15d9de46b99': ['skin', 'hotkeys'],
            '9d78948bb0da02d28545374fea38bba47b555a45617bc6b3c115fd5b61f0462e': ['skin', 'icon'],
            'cd91333fd7b7c65a5486afdd57e608db5a60822cb7f666b555c614e68dc697b8': ['hotkeys', 'skin', 'icon'],
            'cdb05a966c061339831801c121295c2d21f3f2ca7abbbc38378f5fb1c462f912': ['skin'],
            '046dea59b2cbd53d160219d02822bb06b1103017dd026326ff26436a48498a8f': ['skin', 'hotkeys'],
            '8e831d88018774f8e893878f0eff47fa1f2b21f5c356d8607422819e6b612bdf': ['skin', 'icon'],
            '9084bc3fa1b83cccfa4f673bcbef49e4c50d33c9cc6d27ffe982b6aead334119': ['hotkeys', 'skin', 'icon'],
            # Before ownership diagram and chart scale contrast fixes.
            '4c5a8939ec6bd1e932e7aacdac082483f3e553f27ac686a96c34090c8ad486e1': ['skin'],
            '24b8222d1f8e38400a04ae603a16af162da362af9445b0d27dcfa526912cfe8f': ['skin', 'hotkeys'],
            'a91036e7136f918eb08cac90cd56aad4803ed5c3f4c7cddbbaa37862c55cbc3e': ['skin', 'icon'],
            '81f681bad1e375d8cfafe8ff89e4501637909e49abd80ad8369804812fe0bc5e': ['hotkeys', 'skin', 'icon'],
            '95c479e539fe5f0f4b713396ad4312c3163f87e770ea218c9ea6799b565f33fb': ['skin'],
            '8daa73ca41a87f7e64f566b230d21264679292a8d6eb9f0c51476f47e12adad1': ['skin', 'hotkeys'],
            '9c129dff2a30383ef559bb027bcb9723991f2413454f98c501f7c1df6267d475': ['skin', 'icon'],
            '7d2a99dba6519eb150e5d846a87d51842fd65649ab9e7eafa84d0014c0856bc2': ['hotkeys', 'skin', 'icon'],
            # Contrast update before the Arial Bold label changes.
            '720b4b293e9681d14de242130d052954ceb08976d4ccdad9d96f12f4657acd23': ['skin'],
            '5ca856299d7dac8eb9b95cb29db524e722fe197082d56a60bba9c1f9c02c926d': ['skin', 'hotkeys'],
            '4f3f35fa46316cc23da9d136161e89c05b8d0653796d58c744447d49ab3bedc5': ['skin', 'icon'],
            '2a8bbd6a184972c2936af7a569748e73694c6f70844021bc996fc8f8e7c0cc5b': ['hotkeys', 'skin', 'icon'],
            '14c3fc06789f2825b50af50dbff34cc20f9761359e904204e4ddf650442574a2': ['skin'],
            'af95bcb48cd45f08d0e4defe43d3b63137c85599bb18725525548fffa59e7dd1': ['skin', 'hotkeys'],
            '6770021c05fc7b732ad8803a56da7bff37011d5dea33b0b2edd2db5bdb9e0cc7': ['skin', 'icon'],
            'e0c979becf308b2a4ff4f7d433695848198ea842585c97b4489e3dad5b7aea1f': ['hotkeys', 'skin', 'icon'],
            # Initial Arial Bold charts with double-spaced year labels.
            'e20d75803886aabc0e11fc8d49b884e1beb42c3f8eb6b0523bb48c25ef6d0636': ['skin'],
            '00423e1685d6a4f1964ffdac9c68d93b1b816b11437b676412a9510dddb6be8b': ['skin', 'hotkeys'],
            'c68676d5f92a0370f1d279c9d0212aad82f17d15756653d967e7fe671f92b102': ['skin', 'icon'],
            'a8e790c5c11716142bbbf8ee7d6413bb6b5a32c9af4b8ca655eb15523b38f497': ['hotkeys', 'skin', 'icon'],
            'a77fde127063b6269d977b421caef0933dbd52462c5cc96413bea85dc9ad63f1': ['skin'],
            'd144eccff253aea5080714afb1c5874746492b76e6b10ea7a0cccdfe36e31d7a': ['skin', 'hotkeys'],
            '412f8614c66fe32c26c67a401e08c60702ea1a3819ac09b3ecedd1282380acd6': ['skin', 'icon'],
            'dda6fe7aa3b6f1e8c71db2fbfa596c1419b1bf86a377a786f7d97f1e19b2597f': ['hotkeys', 'skin', 'icon'],
            # Before year labels were anchored to chart ticks.
            '391e4ff62590d22a0091e9b31b61a5680a8770a926c9b8d4acf37bdb5a937052': ['skin'],
            '218247e21d3eb0b4d6f30f4130a69a79555b19762ec32523d18676693ec4d99c': ['skin', 'hotkeys'],
            '0627b02fb56662d56a348d27d2083a6d356614565b4fd75f8fc000b894bf5745': ['skin', 'icon'],
            '9832b6b693d41a3046f48bdd089352da50698e391bed4bdefa4140dd10bad2fa': ['hotkeys', 'skin', 'icon'],
            '1c25a804abe8baff144ac5390c6d73e050673b4e012d1aa5f0498f0f4a655e1a': ['skin'],
            '094e9bdd8135813ec892fdadce3a2673b84726f43d1cb1c236bb390e786aad2f': ['skin', 'hotkeys'],
            '8e7050baaf83531888bc3b787c2abadc59e7efe72edab4eec8be8f31e8979a86': ['skin', 'icon'],
            '42233bb3a69a4b292c9ed645aa0438c0c484750972d254e86c25ef596ebb2de1': ['hotkeys', 'skin', 'icon'],
        }
        options = legacy.get(digest(before)) or next((opts for opts in (['skin'], ['skin','hotkeys'], ['skin','icon'], list(OPTIONS))
                        for mode in ('dark','light') if engine.render(base, opts, mode) == before), None)
        require(options, 'Expected an installed WSR skin. Run install.py first.')
    changes['game'] = before, engine.render(base, options, theme)
    if 'skin' in options or ('icon' in options and files['helper'].exists()) or 'helper' in first:
        old = current('helper')
        helper = initial('helper') if 'helper' in first else old
        require(digest(helper) == engine.QM, 'Unrecognized QM.EXE')
        if 'skin' in options:
            helper = engine.alerts(helper, theme)
        if 'icon' in options:
            data = bytearray(helper)
            engine.icon(data, helper=True)
            helper = bytes(data)
        changes['helper'] = old, helper
    if 'skin' in options or 'colors' in first:
        old = current('colors')
        print('Shared Windows colors affect every app in', files['colors'].parent)
        values = palette.REGISTRY[theme] if 'skin' in options else palette.transform(initial('colors'))
        changes['colors'] = old, palette.transform(old, values)
    if switch:
        return store, changes
    for key,name in [('menu','wsr.png'),('launcher','wsr.icns')]:
        if key in first or ('icon' in options and key in files):
            old = current(key)
            changes[key] = old, (engine.ASSETS/name).read_bytes() if 'icon' in options else initial(key)
    return store, changes


def startup_switch(files, theme, timeout=45):
    # A previous session may be flushing user.reg. Always re-read it after
    # waiting, and keep the normal offline check immediately before commit.
    deadline = time.monotonic() + timeout
    while True:
        store, changes = plan(files, [], theme=theme, switch=True)
        try:
            commit(files, changes, store, False)
            return
        except BottleBusy:
            if time.monotonic() >= deadline:
                raise
            print('Waiting for Wine to finish shutting down...', flush=True)
            time.sleep(1)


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
    parser.add_argument('--theme', choices=['dark','light','system'], help='Skin appearance (default dark)')
    action.add_argument('--switch', action='store_true', help='Keep installed skin options and change appearance')
    parser.add_argument('--launch', action='store_true', help='Open matching CrossOver launcher after --switch')
    parser.add_argument('--startup', action='store_true', help='Wait for a closing bottle on automatic launch')
    args = parser.parse_args()
    require(not args.startup or (args.switch and args.yes and not args.launch and not args.dry_run),
            '--startup requires --switch --yes without --launch or --dry-run')
    require(not args.launch or args.switch, '--launch requires --switch')
    require(not args.switch or args.theme, '--switch requires --theme')
    require(not args.undo or not args.theme, '--undo does not take a theme')
    exe = locate(args)
    files = paths(exe,args.prefix)
    options = args.only or list(OPTIONS)
    if not (args.switch or args.only or args.yes or args.undo):
        options = [k for k,label in zip(OPTIONS,LABELS)
                   if input(label + ' [Y/n] > ').lower().strip() not in ('n','no')]
    require(options or args.undo, 'Nothing selected. Use --undo to restore the initial state.')
    if args.launch:
        require('launcher' in files, 'Cannot find the matching CrossOver launcher.')
        app = files['launcher'].parents[2]
        print('Launcher:', app)
    if args.switch:
        print('Keeping installed hotkeys and icon settings.')
    else:
        print('Restore pre-installer state' if args.undo else 'Desired patches: ' + ', '.join(options))
    theme = 'dark'
    if 'skin' in options and not args.undo:
        choice = args.theme
        if not choice and not args.yes and not args.only:
            choice = input('Theme (dark = Moon, light = Dawn, system) [dark] > ').strip().lower()
        require(choice in (None,'','dark','light','system'), 'Unknown theme')
        theme = resolve_theme(choice or 'dark')
        print('Theme:', theme)
    else:
        require(not args.theme, '--theme requires skin')
    if args.startup:
        return startup_switch(files, theme)
    store, changes = plan(files, options, args.undo, theme, args.switch)
    if not args.dry_run and not args.yes:
        commit(files,changes,store,True)
        if any(a != b for a,b in changes.values()) and input('Apply these changes? [y/N] > ').strip().lower() not in ('y','yes'):
            return
    commit(files,changes,store,args.dry_run)
    if args.launch and not args.dry_run:
        require(subprocess.run(['/usr/bin/open', str(app)]).returncode == 0, 'Launch failed')


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, EOFError, KeyboardInterrupt) as exc:
        sys.exit(str(exc) or 'Cancelled')
