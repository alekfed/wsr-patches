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
    viewer = exe.with_name('wsrhelp.exe')
    if viewer.is_file():
        result['viewer'] = viewer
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
    if digest(base) in (engine.KEYS, engine.LEGACY_KEYS):
        base = read(exe.with_name('WSR.EXE.pre-hotkeys'))
    require(digest(base) == engine.ORIGINAL, 'Unsupported build. Expected the original retail WSR 9.85.')
    if switch:
        require('game' in first, 'Install the skin first with install.py.')
        # Match the installed build, including pre-theme installer versions.
        # Earlier builds before the text and button contrast fixes.
        legacy = {
            # Broad Street mastheads with the original dialog frame.
            'c20edcf417519b37d41b3753042f7202767b7f2ba96c0ff8cebb171c54357670': ['skin'],
            '2c2744e39336a1eaedfcbc2c9ac7d83040eb9332295a7eb315a32948e0ed0279': ['skin', 'hotkeys'],
            '5f87f30e36b6976abb37a5e8084eb81ec4cbf7bb0858e83d77add91e2550e589': ['skin', 'icon'],
            '74401f240f412ce095d284360a8068966f4392d502350f997c8b9513b278feb2': ['skin', 'hotkeys', 'icon'],
            '89842b10da074059f034197bedeb8ff3fa907b97aeb4d3713689925a68701dd8': ['skin'],
            '4656446e03e9cd446d63d97b1762fec20adb1999f46e348535ac86e03d890193': ['skin', 'hotkeys'],
            '2155d48ae299db30a5bcb9f9b3a7c3af4fbeb954a18033d310fbc721ea021164': ['skin', 'icon'],
            'ae62fbeac2edac52554563716b2ca74417f5f6850632e1dcb15452e106522b21': ['skin', 'hotkeys', 'icon'],
            # Proof and Evening before the Broad Street and Hudson engravings.
            '1feb25d37891766ab65f60f337ac125f2b08f283bf2f937c03382c264036f1f5': ['skin'],
            'bdaffd9e50880fcad81313927dbc28591e049b8c266dc3967f432cdab6522333': ['skin', 'hotkeys'],
            '16e251279e9f3b9b385aab7963e2b26c48971399430d43669fe230af6fe5b444': ['skin', 'icon'],
            '8c491aa1cc9fc19f1ab3771d806ac2f60b7567a3a50cc9a9ecb2c6eae39c515d': ['skin', 'hotkeys', 'icon'],
            '41047e20d38432a5acf8a7e30cb7538aed10a9092b9d658bafaca4b25235e3f3': ['skin'],
            '3e67f1dfefc04ee052a9727e23eafd157aa8f5c887897925485e855a1f96886b': ['skin', 'hotkeys'],
            '926466f9945f508be7b48b53f5f6cd68c019e90d65f5d240b8f9172bd1c11cc4': ['skin', 'icon'],
            '37200bd4da11fd1ddbc8cf6cff7df1a691981a5d9fa42f200f6439820f980144': ['skin', 'hotkeys', 'icon'],
            # Evening Edition 01 preview.
            '1f117278d8fd4876e543b926dbd8a92fb00bf2472fdd61966459defaaff45b23': ['skin'],
            '442ec87c36197445edb189cb2462a0514669206f96e9c8be222ef899a4f507f1': ['skin', 'hotkeys'],
            'dd9660ee6650705f7de447b18f100f1e31e2af85a4cd6f32fbd6315135981f3a': ['skin', 'icon'],
            'dca6be0721f5012859eb3ec726eb0d1ff04895a12dfb2391241e88d510df7ebf': ['skin', 'hotkeys', 'icon'],
            # Outgoing Moon builds at proof-light-checkpoint.
            '68f9b6f349f3bcf29cb2a4b4e3dc48529d77bd22f219a410428f6859410c42b2': ['skin'],
            '6cfac1673fee53125663adf4f65bc0287e0af8688cb4de1bfc4cc40fbd7da666': ['skin', 'hotkeys'],
            '12698fc7a52271964658dd172f3bcb8f5380ca1473407d4bede6af29f9d17eb7': ['skin', 'icon'],
            '06daf661e7ac30e7875621091fe1b7bf744ac404321107b8d06deaa6230b88da': ['skin', 'hotkeys', 'icon'],
            # Review preview, before full-width report selection.
            '8f7bc4862e6445605e3f9f844fb4b42c689365432e18ff902038b2c1b6679375': ['skin'],
            '4c08bbd6619c24f9c69b60105a28f875dca6856c427d0ead8d267c7e19ed8500': ['skin', 'hotkeys'],
            '0b27478ed5b67cb48aaf07aead033a9018c9772a45bd6343029592535f4d4cb9': ['skin', 'icon'],
            '93103d0769409a76df2ab58167433b0843cd2160c7d205ec85effcb461597506': ['skin', 'hotkeys', 'icon'],
            # Tribune checkpoint, before report list padding and masking.
            'd669292f9d179ffed68119aa2d0c97f42646cf8813023fde06987a3a52144ea5': ['skin'],
            '417fe2255f4bbb9cb375dee4fa4b820dfac6ebb68cb1c92a0e4270d3a37c6f85': ['skin', 'hotkeys'],
            '7d1840517ff03b41a3d8f742aae69280a0f7033478963a2bc7a697a406e53c19': ['skin', 'icon'],
            '5cfd9f0a55c2f9b9135dc6b728bf8a9037332d0436ad1b1109b341c509a8c87b': ['skin', 'hotkeys', 'icon'],
            # Dispatch checkpoint, before the secondary window refinements.
            'de03cd53f5d533c83c16c600a3794ebc29466169c6b3fb73f4c24ad9228c7403': ['skin'],
            'cb143f071ebeec2531fff665bf869cb92ffe27b1c20e275cb408747b126f92d3': ['skin', 'hotkeys'],
            '34a86b598b591a4f66731a2c358d071413e5e5fe46e13f12ee4f051f043f4a62': ['skin', 'icon'],
            '890b04439e03cc182709537f3eda79cc0a6b86038cb831f4e09e4607f293d05e': ['skin', 'hotkeys', 'icon'],
            # Courier checkpoint, before commodity desk contrast fixes.
            '8c443b0e28d524f32c6b417f7bc734770ece11525da0d3520d96cddb4ffb2e13': ['skin'],
            '4288dc6fe0e71c8d0b0f1306834073b9db0ed919a0317f98aa4cc76dbe0c8161': ['skin', 'hotkeys'],
            'f3a7edb71f4a40180ab721dc846cf5c6fe3bed319d2a9e1cd4dcd1cc01f9e7d9': ['skin', 'icon'],
            'c4cefe94211a46d478ab1eabdb88ebe157ce5399e3d053297b537b5196554152': ['skin', 'hotkeys', 'icon'],
            # Herald checkpoint, before strip and divider refinements.
            '5dea965a82c356809349763bf07883382191404dab2cecdee5c45e4c0e8a76db': ['skin'],
            'bbf3fbc91dc28065d2f9581f45fd57dac1d60324fa69bf0562196766055e3d39': ['skin', 'hotkeys'],
            'e0484ab6645b3cdc3e2d5c2ed954a86702294de28ead4b6a933a0fda94e03baf': ['skin', 'icon'],
            '3dd27ddffe1c6b1f0f8464845f205fb04d2070aee88ab9d766a0b242f1694060': ['skin', 'hotkeys', 'icon'],
            # Gazette checkpoint, before headline rules and larger headings.
            'f4eca67f295b9dfb27445f76a513e705942293153ac6b24b3e7692d301c7bb9e': ['skin'],
            'b823707314607fd0192b4c7840456d54f04ee9433b2c7266cbe8c6529d49dc47': ['skin', 'hotkeys'],
            'c1d6b7d8fb98dbdcf26df8fc7dd35285bd26f7aa10b1b473450a8a502c7bf63b': ['skin', 'icon'],
            '93501bd92727dd3c504e15eb1d6e8067d041fd831f5ef7565e13a328f140f926': ['skin', 'hotkeys', 'icon'],
            # Folio checkpoint, before the teal Go button.
            '200b15743bda46960e63989e1d06f073e66751168941d6648ff93d53674f42cf': ['skin'],
            'c38c342b375637c38bc2d148060f941eb897a297a88c33bfbb70df934b6e7d18': ['skin', 'hotkeys'],
            'e07ab12be83de480073f55e5bf756adc00e056429ebb15095e691192f24a8033': ['skin', 'icon'],
            '62837cce59247163e11bd5792cacabed0f031893e615288075f136b97ee83c5a': ['skin', 'hotkeys', 'icon'],
            # Ledger preview, before unified dashboard borders.
            '7c6cafc66d132f8c5984ada2b7710d9009e12bc821ee10f6fdf304b935e67717': ['skin'],
            'db9c380198317e4e4eeb2c2a466f634c7b14e6e1dfd6e0ce8fa89f0693c7071e': ['skin', 'hotkeys'],
            'e00c0e3e40bafbe934ae50b7a2ce6e2d8f9c99e25449f73003dfdfcf0d08f828': ['skin', 'icon'],
            'c4e20093df74ba2ce3d6eb5733b8b2855dcbad47712c66bad65e19ee6ef838b3': ['skin', 'hotkeys', 'icon'],
            # Journal checkpoint, before flat group frames and quote rules.
            'e97542990cb62d322c7faf11d6fc4de752fb6b6b6fc554687b486f1b4d4df6ff': ['skin'],
            '9f1aeb9f9a762060db7b39a111a87fbcce6a30e813a44d21bb8f181c619baa88': ['skin', 'hotkeys'],
            'e00b13d0d2c9bff54f2d444b43b8c961816147b391411327bc11b8e292c3907b': ['skin', 'icon'],
            '50cfec980d70b2b9d28523df4eb22c0a44495c2c5d416a5b924250fa482e490b': ['skin', 'hotkeys', 'icon'],
            # Last Rosé Pine Dawn builds.
            '5b0262aa426ec98b7075fcea31c8843078d0475e253eda699bf35ec253c67af3': ['skin'],
            '22f26aa7098045f495ed6fd7924df2a2baf58cae0bb79e39a45a9014a8540dfc': ['skin', 'hotkeys'],
            'c0894c79a891198b35c29667062afe42e70cc59cc7454da2eb377d8901aa119a': ['skin', 'icon'],
            'a57b325f9001d916cc3f887d19421c9a4e6e8ead0b6286b4be4dd6338ee2e529': ['skin', 'hotkeys', 'icon'],
            # Before the shared secondary font changed to Arial Bold.
            '0626a9354f66e68c65a5388b98147e386dfa66a2c1769a6c02a2b84813a8ddbd': ['skin'],
            'c3eadc71dc850ee6d272f6cd8c8b1ca7592ade899b624fa2faed5ac86cea6a71': ['skin'],
            '78708600d6bcc9e0f7f9f7c12cc63b3d9f46f6237eb4828fff3e5d7de9afa232': ['skin', 'hotkeys'],
            'ef15f4ef94f9660875fc6796371bb5b7ed1c7efc071227185760a8b700bc50f5': ['skin', 'hotkeys'],
            'd93b33c352910a5d891da1046390b68de0b191c49ced0fd599ddfa4018d2a36a': ['skin', 'icon'],
            '139462440bc1299268d4022e36515070ace1d457b6461bcab3002cd66138d817': ['skin', 'icon'],
            '529d00282bce225e978553b99c43183bb24915fea1be676c1d5b67919556e457': ['skin', 'hotkeys', 'icon'],
            'd4fb3658f9d1e72a3750778af45a837cc04274f4f893ea0073e0f59a3e3c89bd': ['skin', 'hotkeys', 'icon'],
            # Before alert choices, option fields and report footers.
            '7ebe00d02e76021f55cc7b411eea609d7f1652b8dce3671a1fcdb3a60e6c502e': ['skin'],
            '18ba8e111ed9fd37d734332c918aca68d5955254057fcb904d25cb1e880662d9': ['skin'],
            'bf769fbdb83dbcb76e738d83bae3953a2ca9e5f619cb92aee640d21c023e1c9b': ['skin', 'hotkeys'],
            '2208a5fbd693f0ea902d5b3a3a344cabc066b624f20a6ff86444bcb546b52fef': ['skin', 'hotkeys'],
            'c1b7ee5e03f7ebc28db0543682e6b914dfeb8479ddf3ce2f73dd9dcca94f9776': ['skin', 'icon'],
            '78fc3eb25b6c99fa3f084099ef4402c612503a686eec320d67d8171951a73215': ['skin', 'icon'],
            'e7058a93e7ab3dd627005941889ef1ed5d1efe85b9fa94ddaab146f52c541aa6': ['skin', 'hotkeys', 'icon'],
            '089e4354d7f8eacbd1b2a2b8263e8e160875a9abd8e62ec7eb0e26847363291f': ['skin', 'hotkeys', 'icon'],
            # Before the chart quote matched the axes.
            '25fd3e465fb1db3b720e079fc11eca5a44ae3b527f697e49b3ba279ab0fef898': ['skin'],
            '834dee3875d503e24262edb4d18cc3920ee526a31abde2aaafa42a23eeb797ec': ['skin'],
            '085605f5566b0924d5153e16fdf9bd593c043829a8f3f699da22c86f45ac0dab': ['skin', 'hotkeys'],
            'e015c96659a9454ad74e3e8c60c545b37572b91c0d9a0380a301d6c47d2d867a': ['skin', 'hotkeys'],
            '58680fe71f8f0c20dac7153f2ba786e6bce3c9b4ab111b5a392f91606dff8594': ['skin', 'icon'],
            'dbf3448486b3dd035c47b91528b412a45e16618179185a64fd432cc1fab923c7': ['skin', 'icon'],
            'aa387b75a4cfd594e8ae10d3ba21877b14ff835ef79ae0cd5a66d518fdb95cd5': ['skin', 'hotkeys', 'icon'],
            '8085cb01094adbec2abe81238880c01dd30ab45b35c49acb90d1b31f314941ac': ['skin', 'hotkeys', 'icon'],
            # Before custom input and alert fonts.
            '4b5b17380e43048bd652175880a8b0ed9259ece02a5db30f6057c978fe8ee2e2': ['skin'],
            'f840e768473a77b662d0e0d4f6535026a4a8449ca23677c4563d9a86cd1bb8a5': ['skin'],
            '157692b82a245891b4be5fa94806fc74898a18cd40467936869c9c40ee8f6e98': ['skin', 'hotkeys'],
            'c9047edaf4d2aeb85f186037449af21a9458c95093cd094abc767236d5e676a0': ['skin', 'hotkeys'],
            'bb1a4691dfeb1c2f53311fe1d3991e1ad36c870b39af969222b9227492417854': ['skin', 'icon'],
            'aa5eee8111bb0d770ae547c376c0619f84fc8ad94bb385c43c5db770af17e784': ['skin', 'icon'],
            '4517eeb6ad34cfc828e69be4d361e2a7d9c4eff96eff5f8c958b0120e8f47228': ['skin', 'hotkeys', 'icon'],
            'bedd09463e580ad5c32e0a44f11b57575c0e40a56aafa3c74c3eb0d93d424cb8': ['skin', 'hotkeys', 'icon'],
            # Before Quick Search gained keyboard shortcuts.
            'de4a33367731326e80f089bc2b0db4666c0210234ad9929fccf8ed9875b73fea': ['skin', 'hotkeys'],
            'ecdc71dfcc427ab0842eda6440c4312816a7551a7aac57f93157ac548d2aea33': ['skin', 'hotkeys'],
            '4ba998e7fdabfcb7eef0ef5330a3e05e644aa68470406288c4d33aef12fcd8e8': ['skin', 'hotkeys', 'icon'],
            '130f144cc9274f8cc1fc87fb46f67540ab07c4879d9f950b113683c0a0cdc9e4': ['skin', 'hotkeys', 'icon'],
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
            # Before dashboard spacing and caption changes.
            'fcc1ec349591242a961d6ebe79dbc634e7e927639655e21f915e0408db63b683': ['skin'],
            '03562fcd560565cb1361bea1593a2fa9572d62274d07d724f37c91009f01f311': ['skin', 'hotkeys'],
            '22eb0c10ce53d4654cfb8b45b78511c174d1546ed52281432d99321cd4e46a34': ['skin', 'icon'],
            '4c9e757265eefb1f14be2290da0103f2d650152d196b7dfb63ce349ee39c2b47': ['hotkeys', 'skin', 'icon'],
            '375c66c1f05ff7aa18679315f12e445bec9272885085af28a2853c2946765681': ['skin'],
            '01c10ca03590c5b8a41015ca7526ebe2437c578a9f71bb2361465266ec344f92': ['skin', 'hotkeys'],
            '5f8e35a472161d15c435dfd3ab237ab3d6fbec865694dc1a430a3e8e4febc0e2': ['skin', 'icon'],
            'd886ff9c0d91e69d79d1985ff2808d3a97728a47c50fcef79139cc001f5081d9': ['hotkeys', 'skin', 'icon'],
            # Before centering Quick Search and padding numeric fields.
            '5fdabe6fd102052615f02249460ce505228a7b36aa3f8dcb31fa25a8ae176a3b': ['skin'],
            '6122ffd411356c96e615fe549171d3d245be2a59f22f7bb474ee9a302c2d273b': ['skin', 'hotkeys'],
            '8f4f9682af632aacf41023f3b196482f6f53129db9f6190b9be44a911cf14cd8': ['skin', 'icon'],
            'f2648c1f348cafe1b1a8febb5245e210333458214370e83f4cb0f7bbc37707cf': ['hotkeys', 'skin', 'icon'],
            '83793d68623f1eefb60a8976a4258b6d7f63e2ae7ed63b3f90d1ba653ed38b50': ['skin'],
            '73bd0f61ce76f224df7112975abffd4dc35556f570a9eb0a9d047631445affff': ['skin', 'hotkeys'],
            '278d22fb9af6ec605002e5769a1e59183cacd863ae9804aa0692b2e9caabd270': ['skin', 'icon'],
            '73d39f6703e638568e2c71161d230396cdaa35038897d83d0674dc60b0e662de': ['hotkeys', 'skin', 'icon'],
            # Before balance sheet background and controller alignment fixes.
            '2adefd9e16573979354ed12acf2d7c145a371b55849389cb5867d08e5b4b9928': ['skin'],
            '22de97e59fcbff6c6f450ecc56a04334e251fef39615f548612763f2e19aa5ef': ['skin', 'hotkeys'],
            '227148dba9c4d4075340983cffffc6b5d43833bc279b39276beb833739fd05d4': ['skin', 'icon'],
            '88fdfd25264f45e67430b0b19fa1eb3f7cac0247aecbaff2e71d5c6bfd91890e': ['hotkeys', 'skin', 'icon'],
            '289d349df87f329af282838b24ff2238fcec1d9bf56571a0b30e045d7acd601b': ['skin'],
            '60c84132680b3f7ced534ec02fc84f16c224d1685236a843cfec40b7ede3802d': ['skin', 'hotkeys'],
            '171937058f1f3d012bc9f1b984a8b80ed60d54fda5b0301b4e1d6db11c233fdc': ['skin', 'icon'],
            '12879732f4cbe3f035d421842f44cfaf257d9719f8c6e00d581c9c08bc5d1e4f': ['hotkeys', 'skin', 'icon'],
            # Before centering the four dashboard status fields.
            '17f69c95aaa20ed3cc2deb6f595e0154a6c8be3dad6ac3c7e7a425e4f50ce52a': ['skin'],
            '829b7ab0dae068105e736d0c0f4790854a73421a784faca17a98a4514fbd08c9': ['skin', 'hotkeys'],
            '549f0e9d0907622bc8fd3af3b4ebbb291091fc2f916e53a7497231f5359a6d5c': ['skin', 'icon'],
            '0f1c8844648862658f0bd7bf0298bfbc6da3d794933ab4306fbeb61fbe0dab30': ['hotkeys', 'skin', 'icon'],
            '84c7f192c81d18afa3de18079b9889364119168a8ab2131b6d428b5be2f6de38': ['skin'],
            'cd39e281609c35606992132a7a9778da88cc336d638f064e8e42258eea508254': ['skin', 'hotkeys'],
            'c51673a6bdc10a0a610fbbefc169064d39a862b066a26a08b1a376ca35369a43': ['skin', 'icon'],
            '338437d8df286d548f0a9ec67ee266af455863f810e33993482c6b61927761e7': ['hotkeys', 'skin', 'icon'],
            # Before single-line ticker rendering.
            '87a28371f2694f326eb39690fb5d8fe50ed35c07690af2dd1c094330a937948e': ['skin'],
            '4b481dc5e88756626b7184f1aaf2e07b5aaf838c3406285a740ca8caca1fd13b': ['skin', 'hotkeys'],
            '7e4956e53758a332f0423aee59734304b408c3cf1ebe6e9759736f14071aed1e': ['skin', 'icon'],
            '9d0e04ee7269947178ef39ae8b4c032f6f4a015132daad7d42838ba89502a008': ['hotkeys', 'skin', 'icon'],
            '6002e8f6b3001dd3103faebe001dff007a2a8323cb2efc9164822d817122c59a': ['skin'],
            'e6146cbee9e50bc7dabdc40f2f4409d8e60936271783582329be290f820ad7df': ['skin', 'hotkeys'],
            '0e19b20877adf424cd75d98fac17b68d637dbb659631b3e9eaca17d7a8586f55': ['skin', 'icon'],
            '5cba9d45896d2bb0712095e052d053915866faaee08eebcb90cff21ca196d404': ['hotkeys', 'skin', 'icon'],
            # Before the explicit Quick Search options line break.
            'ba7603be4ff92ec8b280828c20c2120409af5393da5a9646bfb9bae70ada13fd': ['skin'],
            'c2a7345625ccbb07f2bb48da97bea68fa5dd924868fcf8389ee90dbd55b11e41': ['skin', 'hotkeys'],
            'fd9e02e37c46b3a03f77de4eb3b7a76c18aa45b71362635c50c574d4ea5d5768': ['skin', 'icon'],
            'aef074050e2cca72e5783677675e41f42201db505ca497762d0fedc458f771a2': ['hotkeys', 'skin', 'icon'],
            '08ff2e4a25108024e9a22ab80b4e9f4ba7dedc1dc7334dfccb93e110819445a9': ['skin'],
            '18851a00ba830ca58eaa8b21c5ad5b211074b31da908285c8246f729bb1e3e03': ['skin', 'hotkeys'],
            'bfd0f57eb451aaa5bff3e44b8786baf4e335b7aafb0e5edf3d9113dd9e5be98a': ['skin', 'icon'],
            '786fc1d6b7000424d8cf359fb1ed2bdb0fd42fb03ada72f19e992a13a8264e7d': ['hotkeys', 'skin', 'icon'],
            # Evening Edition 02 before the moonlit engraving.
            '8cf6834ffdeabe9e8627cb05e0f6e0bc40ecfe408af66d22fc3f24411cb81a28': ['skin'],
            'd8f77f782e6155108debb5732dab8d426808d1a416ae4a9424d25e18432a7552': ['skin', 'hotkeys'],
            '177e01babf3746e210a0b6a5cb46ff83bfe9d3bf6a0919938859644432338c52': ['skin', 'icon'],
            'ffeb55e74a62ed5733161d43e4f620e2612aa8aedaeea2985da2bf0d788a7ac4': ['hotkeys', 'skin', 'icon'],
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
    if 'viewer' in first or ('viewer' in files and 'skin' in options):
        old = current('viewer')
        viewer = initial('viewer') if 'viewer' in first else old
        if 'skin' in options:
            viewer = engine.help_font(viewer, theme)
        changes['viewer'] = old, viewer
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
            choice = input('Theme (dark = Evening, light = Newspaper, system) [dark] > ').strip().lower()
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
