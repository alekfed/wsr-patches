"""Set or restore menu and message fonts in one CrossOver bottle."""
import argparse
import subprocess
import sys

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("action", choices=("apply", "newspaper", "restore", "check"))
parser.add_argument("--bottle", default="WSR 9.85")
args = parser.parse_args()

wine = '/Applications/CrossOver.app/Contents/SharedSupport/CrossOver/bin/wine'
key = r'HKCU\Control Panel\Desktop\WindowMetrics'

def registry(action, name, *extra):
    return subprocess.check_output([wine, '--bottle', args.bottle, 'reg.exe',
                                    action, key, '/v', name, *extra], text=True)

def read(name):
    return bytes.fromhex(registry('query', name).split('REG_BINARY')[1])

def font(face, weight, quality=0, size=8):
    # LOGFONTW stored by Wine with a positive point size.
    return (bytes([size]) + bytes(15) + weight.to_bytes(4, 'little')
            + bytes([0,0,0,1,0,0,quality,0]) + face.encode('utf-16le').ljust(64, b'\0'))

old, new = font('Tahoma',400), font('Arial',700)
for_menu = font('PT Serif',700,4,9)
for_message = font('PT Serif',400,4,9)
values = {name: read(name) for name in ('MessageFont','MenuFont')}
if any(value not in (old,new,for_menu,for_message) for value in values.values()):
    sys.exit('Unexpected font settings. No changes made.')
for name, value in values.items():
    press = for_menu if name == 'MenuFont' else for_message
    target = {'apply': new, 'newspaper': press, 'restore': old, 'check': value}[args.action]
    if target != value:
        registry('add', name, '/t', 'REG_BINARY', '/d', target.hex(), '/f')
        if read(name) != target:
            sys.exit('Verification failed for '+name)
    face = target[28:].decode('utf-16le').split('\0')[0]
    weight = int.from_bytes(target[16:20], 'little')
    print(name, face, 'Bold' if weight == 700 else 'Regular', target[0], 'pt')
