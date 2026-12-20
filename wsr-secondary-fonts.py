"""Apply the WSR bottle's secondary UI fonts while Wine is closed."""
import re
import sys
from pathlib import Path
import install

bottle = install.CX / 'WSR 9.85'
reg = bottle / 'user.reg'
raw = reg.read_bytes()
text = raw.decode()
for key in ('CaptionFont','SmCaptionFont','StatusFont','IconFont','IconTitleFont'):
    line, = re.findall(r'^"' + key + r'"=hex:.*(?:\n  .*)*', text, re.M)
    prefix, data = line.split(':', 1)
    font = bytearray.fromhex(''.join(re.findall('[0-9a-f]{2}',data)))
    face = font[28:].decode('utf-16le').split('\0')[0]
    weight = int.from_bytes(font[16:20],'little')
    print(key,face,weight,int.from_bytes(font[:4],'little',signed=True))
    if len(font)!=92 or (face,weight) not in [('Tahoma',400),('Arial',700)]:
        sys.exit('Unexpected font. No changes made.')
    font[16:20] = (700).to_bytes(4,'little')
    font[28:] = 'Arial'.encode('utf-16le').ljust(64,b'\0')
    digits = iter(font.hex())
    text = text.replace(line,prefix+':'+re.sub('[0-9a-f]',lambda _:next(digits),data))
install.commit({'colors':reg},{'colors':(raw,text.encode())},
               bottle / '.wsr-font-backups',sys.argv[1:] != ['apply'])
