"""Switch the WSR bottle's original Tahoma menu and alert fonts to Arial Bold."""
import subprocess
import sys

wine = '/Applications/CrossOver.app/Contents/SharedSupport/CrossOver/bin/wine'
key = r'HKCU\Control Panel\Desktop\WindowMetrics'

def registry(action, name, *args):
    return subprocess.check_output([wine, '--bottle', 'WSR 9.85', 'reg.exe',
                                    action, key, '/v', name, *args], text=True)

def read(name):
    return bytes.fromhex(registry('query', name).split('REG_BINARY')[1])

def font(face, weight):
    # LOGFONTW stored by Wine with a positive point size.
    return (bytes([8]) + bytes(15) + weight.to_bytes(4, 'little')
            + bytes([0,0,0,1,0,0,0,0]) + face.encode('utf-16le').ljust(64, b'\0'))

if sys.argv[1:] not in (['apply'], ['restore'], ['check']):
    sys.exit('Use apply, restore or check')
old, new = font('Tahoma',400), font('Arial',700)
values = {name: read(name) for name in ('MessageFont','MenuFont')}
if any(value not in (old,new) for value in values.values()):
    sys.exit('Unexpected font settings. No changes made.')
for name, value in values.items():
    target = {'apply': new, 'restore': old, 'check': value}[sys.argv[1]]
    if target != value:
        registry('add', name, '/t', 'REG_BINARY', '/d', target.hex(), '/f')
        if read(name) != target:
            sys.exit('Verification failed for '+name)
    print(name, 'Arial Bold' if target == new else 'Tahoma Regular', '8 pt')
