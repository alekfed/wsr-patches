"""Extended keyboard shortcuts for the verified retail build."""
import struct


def apply(base):
    # Assembled .text from clang -target i686-windows-gnu -c keys.s
    code = bytes.fromhex("""
    e8140000008b4b20e301c383042418c3e8040000006a2059c3608b4e04fecde3
    0261c38b4608e83f000000313233343536373839304b42464d4f494820444e09
    0200ea00b703f900f700f6006e006d006c006b006a00a5009900a3009f00a100
    9a009e009d00980072005f8dafa0e409008b8d4c2ff6ffe305e9950100006a15
    59fcf2ae759b01cf0fb71c4f8bbd302ff6ff8b0ee38b39f9743951ff55fc5057
    ff55003b060f8576ffffffe9830200006a006a006887000000ff36ff5560a884
    0f855bffffff83fb027708a8030f854effffff83fb0277246a11ff95b80d0000
    6685c0786f6a10ff95b80d00006685c079014be85e00000085db74585357ff55
    0085c0744f506af050ff55185ac1e81824183c10753e31c0894604f6460f4075
    3381fbea0000000f84ee010000525253681101000057ff55605b837e08097414
    8a46082c303c09760bff550439f8750453ff556461c356c7460400000000ba01
    00000083fb027402f7da31db8db59864f6ff8b85d435f6ff2b462483f805776e
    837e20107568837e14047562833e00745dc1e006030689c68b854434f6ff31c9
    83f80b7c0cb90f00000039048e7402e2f985c9750985d27f05b910000000bb0f
    00000001d183f9107505b90100000085c97505b90f000000833c8e0b7c053904
    8e75054b75ddeb068d99200300005ec300000000000000000000000000000000
    0000000000000000000000000000000000000089cb8b1639da741985d2740d52
    ff55fc5053ff55003b0674088b4608e94afeffff89df6a11ff95b80d00006685
    c0784fe839000000455057594d514c47524158425655494654534b1c011e0122
    01260172012a016c017501790187017f0181017b017d0180016601680169016a
    015a8b4608b9130000003a440aff7404e2f861c30fb7444a115057ff550085c0
    74f089c36af053ff551825000000183d0000001075dcc7460400000000f6460f
    4075cfe8230000006a006a0068f500000053ff55603bbd4c2ff6ff75b5ff5504
    39f875aee802000000eba76a01536a2857ff5560c36a006a00685701000050ff
    556085c00f854afeffff81fbea0000000f859afdffffe9e1fdffff89d353ff55
    646a006a01684f01000053ff5560e921feffff68ea00000057ff55003b0674b5
    e96bfdffff
    """)
    patched = bytearray(base)
    def edit(pos, before, after):
        if len(before)!=len(after) or patched[pos:pos+len(before)]!=before:
            raise ValueError('Unexpected binary layout.')
        patched[pos:pos+len(before)] = after
    # Miscellaneous Functions shares this caption across player and company views.
    edit(0x2cb7cc, b'&Offer To Sell Stock', b'O&ffer To Sell Stock')
    # Buy / Sell Transactions keeps O for Close.
    edit(0x2cba68, b'Advanced &Option Trading', b'Advanced Option &Trading')
    # WSR stores the byte count before each caption. Use native mnemonic markers.
    for pos, label in [(0x2c64f4,b'M&isc. Menu'),(0x2c6504,b'C&hart'),
                       (0x2c6540,b'Sell Stoc&k'),(0x2c6550,b'&Buy / Sell'),(0x2c6560,b'&Financing'),
                       (0x2c6580,b'&Other Trans.')]:
        old = label.replace(b'&',b'')
        edit(pos-4, struct.pack('<I',len(old))+old+b'\0\0',
             struct.pack('<I',len(label))+label+b'\0')
    # Only redirect the dashboard's reference to this shared string.
    search_code = code[531:]
    if any(code[499:531]):
        raise ValueError('Insufficient padding.')
    code = code[:499].ljust(499,b'\0') + struct.pack('<I',11) + b'&Management\0'
    edit(0x403e09-0x400c00,struct.pack('<I',0x6c8e60),struct.pack('<I',0x6c232c))
    # Add/Delete has no spare NUL byte. Give it a separate mnemonic caption.
    code += struct.pack('<I',11) + b'Add/&Delete\0'
    edit(0x405601-0x400c00,struct.pack('<I',0x6c92e8),struct.pack('<I',0x6c233c))
    code += search_code
    # Duplicate only the captions used by this dialog, including dynamic variants.
    # Each tuple gives the immediate operand(s) and the word to underline.
    for refs, word in [
        ([0x46dc5d],b'ndustry'),
        ([0x5473fa],b'Equity'), ([0x547515],b'P/E'), ([0x547630],b'Worth'),
        ([0x54775d],b'Yield'), ([0x54788a],b'Market'), ([0x547a75],b'Quarter'),
        ([0x547ba2],b'Last'), ([0x547d28],b'gement'), ([0x547e8b],b'Rating'),
        ([0x547ff4],b'Analyst'), ([0x54815d],b'xclude'), ([0x5481ca],b'Bonds'),
        ([0x548237,0x5482b0,0x54aa1a],b'vertible'), ([0x548303],b'vertible'),
        ([0x548333],b'upply'), ([0x548450,0x54a4d9],b'Industry'),
        ([0x5484cd],b'Flow'), ([0x548537],b't Payment'), ([0x5485a7],b'Short'),
        ([0x548611],b'krupts')]:
        ptr = struct.unpack_from('<I',base,refs[0]-0x400c00)[0]
        pos = ptr-0x4028f0
        n = struct.unpack_from('<I',base,pos-4)[0]
        label = base[pos:pos+n]
        index = label.index(word)
        code += bytes(-(0x6c2135+len(code)) % 4)
        for ref in refs:
            edit(ref-0x400c00,struct.pack('<I',ptr),struct.pack('<I',0x6c2139+len(code)))
        code += struct.pack('<I',n+1)+label[:index]+b'&'+label[index:]+b'\0'
    # Dashboard static controls, in visual row order. Each address points to
    # the MOV EDX,caption used when creating the label or its clickable value.
    charts = [
        (0x4048af, 0x404915, b'Stock Index'),
        (0x404982, 0x4049ee, b'Prime Rate'),
        (0x404f83, 0x404fec, b'Long Bond'),
        (0x40505c, 0x4050c8, b'Short Bond'),
        (0x404b34, 0x404b9d, b'Spot Crude'),
        (0x404ce6, 0x404d52, b'Silver'),
        (0x404c0d, 0x404c76, b'Spot Gold'),
        (0x404dc5, 0x404e31, b'Spot Wheat'),
        (0x404a5e, 0x404ac7, b'GDP Growth'),
        (0x404ea4, 0x404f10, b'Spot Corn'),
    ]
    for index, (label, value, name) in enumerate(charts):
        pos = label - 0x400c00
        ptr = struct.unpack_from('<I',base,pos+1)[0]
        if not base.startswith(name+b':',ptr-0x4028f0):
            raise ValueError('Unexpected chart caption.')
        caption = (b'Spot Silver' if name == b'Silver' else name)
        caption += b' (&%d):' % ((index+1)%10)
        code += bytes(-(0x6c2135+len(code)) % 4)
        edit(pos+1,struct.pack('<I',ptr),struct.pack('<I',0x6c2139+len(code)))
        code += struct.pack('<I',len(caption))+caption+b'\0'

        # Keep both columns within the group box and align Prime Rate left.
        right = index % 2
        for is_value, addr in enumerate((label,value)):
            start = addr - 0x400c00
            x = start+13
            width = start+20+3*right
            if right:
                edit(x,struct.pack('<I',219 if is_value else 157),
                     struct.pack('<I',225 if is_value else 148))
            else:
                edit(x,bytes([80 if is_value else 11]),bytes([87 if is_value else 8]))
            new_width = ((77,57),(75,38))[right][is_value]
            edit(width,base[width:width+1],bytes([new_width]))
            if name == b'Prime Rate' and not is_value:
                edit(width+4,b'\x01',b'\x00')
            # Inherit the normal dashboard font as Active Entity does. Skip
            # only the explicit WM_SETFONT block, retaining its relocation sites.
            font = base.index(bytes.fromhex('8b0d30356c00b8'),start,start+65)
            if not base.startswith(bytes.fromhex('506a306a05'),font+16):
                raise ValueError('Unexpected chart font block.')
            edit(font,b'\x8b\x0d',b'\xeb\x2c')
    # The player reaches MOV EDX,caption via JL, corporations via fallthrough
    # after JLE. MOV and CALL preserve these flags. Keep the relocated pointer
    # and use LEA to reach the corporate caption even if the image is rebased.
    # Row offset 3 means the corporate bond layout already uses V.
    code += bytes(-(0x6c2135+len(code)) % 4)
    corp = 0x6c2139 + len(code)
    label = b'Ad&vanced Option Trading'
    code += struct.pack('<I', len(label)) + label + b'\0'
    stub = 0x6c2135 + len(code)
    call = 0x13db4
    resume = 0x400c00 + call + 5
    edit(call, bytes.fromhex('e8 07 a7 2a 00'), struct.pack('<Bi',0xe8,stub-resume))
    code += bytes.fromhex('7c 0f 83 bd 50 ff ff ff 03 74 06 8d 92')
    code += struct.pack('<i',corp-0x6ce358)
    code += struct.pack('<Bi',0xe9,resume+0x2aa707-(0x6c2135+len(code)+5))
    # Extend the raw section without moving virtual addresses.
    if len(code)>0x2c1e00-0x2c1535:
        raise ValueError('Insufficient space for captions.')
    header = struct.unpack_from('<I',base,60)[0]+248
    def field(offset, old, new):
        edit(offset,struct.pack('<I',old),struct.pack('<I',new))
    # Copy import descriptors into .link padding, retaining every original IAT.
    # Add USER32.GetKeyState to read Shift at message time.
    link = 0x35cc00
    descriptors = base[link:link+240]
    extra = struct.pack('<5I',0x3613b0,0,0,0x36071a,0x3613b8)
    directory = descriptors + extra + bytes(20)
    edit(link+0x1294,bytes(len(directory)),directory)
    thunks = struct.pack('<4I',0x3613c0,0,0x3613c0,0) + b'\0\0GetKeyState\0'
    edit(link+0x13b0,bytes(len(thunks)),thunks)
    field(header-120,0x360000,0x361294)
    field(header-116,0x1292,len(directory))
    field(header+80+8,0x1292,0x1400)
    for offset in (header-220,header+8):
        field(offset,0x2c1135,0x2c1135+len(code))
    field(header+16,0x2c1200,0x2c1a00)
    for i,raw in enumerate((0x2c1600,0x35cc00,0x35e000,0x3b4600),1):
        field(header+40*i+20,raw,raw+2048)
    patched[0x2c1600:0x2c1600]=bytes(2048)
    edit(0x2c1535,bytes(len(code)),code)
    for addr,entry,old in [(0x6bacba,0,'8b4b20e318'),(0x6bc2f5,16,'b920000000')]:
        edit(addr-0x400c00,bytes.fromhex(old),struct.pack('<Bi',232,0x6c2135+entry-addr-5))
    return bytes(patched)


def quick_search(data):
    """Extend the existing dashboard lookup after any skin layout changes."""
    # Dashboard caption operands, control IDs and explicit two-line labels.
    buttons = [
        (0x475f, 130, b'&Research\r\nReport'),
        (0x46ef, 128, b'E&xamine\r\nPortfolio'),
        (0x45a5, 125, b'List F&utures\r\nContracts'),
        (0x483f, 131, b'&View Financial\r\nProfile'),
        (0x48af, 132, b'List Pu&t and\r\nCall Options'),
        (0x4612, 126, b'Recall DB\r\n&Query List'),
        (0x467f, 127, b'E&arnings\r\nReport'),
        (0x47cf, 129, b'List\r\n&Shareholders'),
        (0x491f, 134, b'M&y\r\nCorporations'),
    ]
    def read(pos):
        return struct.unpack_from('<I', data, pos)[0]

    def write(pos, value):
        struct.pack_into('<I', data, pos, value)

    # The lookup pops its CALL return address as the table pointer. Move
    # the CALL and table together and adjust the relative USER32 base.
    start = read(0x1b4)
    table = 0x2c1535 + 43
    lookup = table + 63
    keys = data[table:table+21]
    if keys != b'1234567890KBFMOIH DN\t' or data[lookup:lookup+3] != b'\x5f\x8d\xaf':
        raise ValueError('Unexpected dashboard lookup')
    extra = bytes(label.split(b'&')[1].upper()[0] for _, _, label in buttons)
    # REPNE SCASB leaves the remaining count as the reverse control index.
    block = bytearray(struct.pack('<Bi', 0xe8, lookup-start-5))
    block += keys + extra
    block += b''.join(struct.pack('<H', cid) for _, cid, _ in reversed(buttons))
    block += data[table+21:lookup]
    data[table-5:lookup] = struct.pack('<Bi', 0xe9, start-table) + bytes(63)
    write(lookup+3, 0x760600-(0x400c00+start+5))
    count = data.index(b'\x6a\x15\x59\xfc\xf2\xae', lookup, lookup+32)
    data[count+1] = len(keys) + len(extra)

    for ref, cid, label in buttons:
        push = bytes([106, cid]) if cid < 128 else struct.pack('<BI', 104, cid)
        if data[ref-len(push)-1:ref] != push + b'\xba':
            raise ValueError('Unexpected Quick Search control')
        block += bytes(-len(block) % 4)
        write(ref, 0x400c00 + start + len(block) + 4)
        block += struct.pack('<I', len(label)) + label + b'\0'

    # One file-aligned block fits before .data without moving any RVA.
    size = start + 512 - 0x400
    if len(block) > 512 or size + 0x1000 > read(0x1ac):
        raise ValueError('Insufficient Quick Search space')
    data[start:start] = block.ljust(512, b'\0')
    for field in (0x9c, 0x180, 0x188):
        write(field, size)
    for field in (0x1b4, 0x1dc, 0x204, 0x22c):
        write(field, read(field) + 512)
