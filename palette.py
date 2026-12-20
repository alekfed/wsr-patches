"""Wine control palette and scoped registry edits."""
import re

palette={
 'ButtonFace':'20303d','ButtonText':'64e3bb','ButtonAlternateFace':'263b49',
 'ButtonShadow':'354957','ButtonDkShadow':'2c3d4b','ButtonHilight':'506876','ButtonLight':'415865',
 'GrayText':'91a5b2','Window':'182531','WindowText':'edf4f8','WindowFrame':'425968',
 'Hilight':'226950','HilightText':'ffffff','HotTrackingColor':'64e3bb',
 'Menu':'182531','MenuBar':'182531','MenuText':'edf4f8','MenuHilight':'226950',
 'Scrollbar':'293d4c','AppWorkSpace':'141d26','ActiveBorder':'506876','InactiveBorder':'354957',
 'InfoWindow':'20303d','InfoText':'edf4f8'
}


COLORS = r'Control Panel\\Colors'
THEME = r'Software\\Microsoft\\Windows\\CurrentVersion\\ThemeManager'
DARK = {key: ' '.join(map(str, bytes.fromhex(val))) for key, val in palette.items()}
DARK['ThemeActive'] = '0'


def transform(raw, values=None):
    """Edit only these keys in an offline Wine registry, preserving other settings."""
    text = raw.decode('utf-8')
    old = {}
    for section, keys in [(COLORS, list(palette)), (THEME, ['ThemeActive'])]:
        header = '[' + section + ']'
        matches = list(re.finditer('^' + re.escape(header) + r'[^\n]*\n', text, re.M))
        if len(matches) > 1 or not text.startswith('WINE REGISTRY Version'):
            raise ValueError('Unrecognized Wine user.reg')
        if not matches:
            if values is None or all(values[k] is None for k in keys):
                old.update(dict.fromkeys(keys))
                continue
            text += '\n' + header + '\n'
            start = len(text)
        else:
            start = matches[0].end()
        end = text.find('\n[', start)
        if end == -1:
            end = len(text)
        part = text[start:end]
        for k in keys:
            pattern = re.compile('^"' + k + r'"=(.*)$', re.M)
            found = pattern.findall(part)
            if len(found)>1:
                raise ValueError('Duplicate registry key ' + k)
            old[k] = found[0] if found else None
            if values is None or old[k] == values[k]:
                continue
            new = values[k]
            if new is not None and not re.fullmatch(r'"[0-9 ]+"', new):
                raise ValueError('Unexpected palette value ' + k)
            line = '' if new is None else '"' + k + '"=' + new
            if found:
                part = pattern.sub(line, part)
            elif line:
                part = part.rstrip('\n') + '\n' + line + '\n'
        text = text[:start] + part + text[end:]
    return old if values is None else text.encode('utf-8')


DARK = {k: '"' + v + '"' for k, v in DARK.items()}


def light_palette():
    colors = {
        'ButtonFace':'e2edea', 'ButtonText':'075942', 'ButtonAlternateFace':'d5e6e1',
        'ButtonShadow':'afc3be', 'ButtonDkShadow':'819b96', 'ButtonHilight':'ffffff',
        'ButtonLight':'f4faf8', 'GrayText':'596e74', 'Window':'ffffff',
        'WindowText':'162e38', 'WindowFrame':'788f94', 'Hilight':'106650',
        'HilightText':'ffffff', 'HotTrackingColor':'006549', 'Menu':'f5faf9',
        'MenuBar':'f5faf9', 'MenuText':'162e38', 'MenuHilight':'106650',
        'Scrollbar':'d6e4e3', 'AppWorkSpace':'eff5f5', 'ActiveBorder':'819b96',
        'InactiveBorder':'afc3be', 'InfoWindow':'e2edea', 'InfoText':'162e38',
    }
    return {**{k: '"' + ' '.join(map(str, bytes.fromhex(v))) + '"'
               for k, v in colors.items()}, 'ThemeActive': '"0"'}


LIGHT = light_palette()
