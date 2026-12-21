"""Wine control palette and scoped registry edits."""
import re

# Both editions share flat controls and native Wine selection highlighting.
EVENING = dict(base='24211f', surface='24211f', face='39302b', text='f2e6d7',
               action='f2e6d7', gain='83cec1', loss='ff948c', subtle='b1a398',
               edge='a28a76', shadow='50443c', outline='a28a76', heading='ffe1cb',
               headline='f2e6d7', selection='006d70', selected='fff4e8',
               grid='50443c', rule='423832')
PRESS = dict(base='fff1e5', surface='fff1e5', face='f5d6c0', text='1e1713',
             action='211813', gain='006760', loss='a21c30', rose='993c32',
             subtle='756153', edge='aa8b75', shadow='b8a08d', outline='aa8b75',
             heading='100b08', headline='1e1713', selection='005d60', grid='dfc5b2')


def controls(c):
    # Wine paints raised and inset edges with the same four system colors.
    # Blend one line into the face so only one border line stands out.
    if 'outline' in c:
        # Match both halves of an etched group frame to the heading strip.
        # The button face is paper, with WindowFrame supplying the outline.
        shadow = highlight = c['face']
        dark = light = c['outline']
    else:
        shadow, dark, highlight, light = c['shadow'], c['edge'], c['light'], c['surface']
    return {
        'ButtonFace':c['base'] if 'outline' in c else c['face'], 'ButtonText':c['action'], 'ButtonAlternateFace':c['grid'],
        'ButtonShadow':shadow, 'ButtonDkShadow':dark, 'ButtonHilight':highlight,
        'ButtonLight':light, 'GrayText':c['subtle'], 'Window':c['surface'],
        'WindowText':c['text'], 'WindowFrame':c['edge'], 'Hilight':c['selection'],
        'HilightText':c.get('selected', c['surface']), 'HotTrackingColor':c['gain'], 'Menu':c['surface'],
        'MenuBar':c['surface'], 'MenuText':c['text'], 'MenuHilight':c['selection'],
        'Scrollbar':c['face'], 'AppWorkSpace':c['base'], 'ActiveBorder':c['edge'],
        'InactiveBorder':c['shadow'], 'InfoWindow':c['face'], 'InfoText':c['text'],
    }


def registry(c):
    return {**{k: '"' + ' '.join(map(str, bytes.fromhex(v))) + '"'
               for k, v in controls(c).items()}, 'ThemeActive': '"0"'}


THEMES = {'dark': EVENING, 'light': PRESS}
REGISTRY = {name: registry(colors) for name, colors in THEMES.items()}
COLOR_KEYS = tuple(controls(EVENING))
COLORS = r'Control Panel\\Colors'
THEME = r'Software\\Microsoft\\Windows\\CurrentVersion\\ThemeManager'


def transform(raw, values=None):
    """Edit only these keys in an offline Wine registry, preserving other settings."""
    text = raw.decode('utf-8')
    old = {}
    for section, keys in [(COLORS, COLOR_KEYS), (THEME, ['ThemeActive'])]:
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
