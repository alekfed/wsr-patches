# Wall Street Raider 9.85 patches

Install your own retail copy of Wall Street Raider through CrossOver or Wine first.
This local installer uses Python 3.9 or newer with only the standard library.
It supports the specific 32-bit 9.85 release identified by the hashes in
`engine.py`. The Steam release and unknown builds are excluded.

## Trading desk themes

Choose `--theme light` for Proof, `--theme dark` for Evening Edition 02, or
`--theme system` to [follow macOS appearance at launch](#follow-macos-appearance-at-launch).
Both CrossOver screenshots show Dell Computer Corp. (DELL) on May 31, 2029.
The borderless masthead shows the New York Stock Exchange on Broad Street
and One World Trade Center across the Hudson, in daylight and at night.

### Proof · Light

Salmon paper, dark serif lettering and warm outlines frame the news and quotes.
Teal marks gains and deep red marks losses.

![Proof Trading Desk with Dell selected and the daytime masthead](screenshots/proof-desk.png)

### Evening Edition 02 · Dark

Ivory lettering and taupe outlines sit on charcoal paper. Gains appear in pale
teal and losses in soft red. Selections, Go and the ticker switch use light
lettering on deep teal.

![Evening Edition 02 Trading Desk with Dell selected and the nighttime masthead](screenshots/evening-desk.png)

### Shared layout and controls

The `skin` patch keeps the same layout with or without hotkeys. Both themes
use flat buttons, single outlines and a fine rule above each section heading.
Balance sheet and commodity values align to the right. The quote panel draws
row separators only at the tested CrossOver height of 418–420 pixels.

Headings, buttons, news, the active company, financial amounts and streaming
company names use bold PT Serif. Labels, the startup quote and QM alerts use
regular PT Serif. Both themes request grayscale antialiasing without changing
system smoothing settings. Reports and the single-line ticker use fixed-width type.

With hotkeys enabled, press the underlined letter on any of the nine
[Quick Search buttons](HOTKEYS.md#quick-search) while the cursor is outside a text field.

## Install

1. Save your game and shut down the selected bottle or Wine prefix.
2. Run `python3 install.py` from this repository.
3. Choose CrossOver, Wine, or a custom path. Select the game if several are found.
4. Press Enter for each default patch or enter `n` to skip it. Choose dark (default), light or system for the skin.
5. Review the paths and type `y` to apply. Reopen the game normally.

| Option | What changes |
| --- | --- |
| `hotkeys` | [Extended keyboard controls](HOTKEYS.md) for the dashboard, charts, transactions, quotes and database search. Space and Tab change behavior. |
| `skin` | Version 10 dashboard, [monthly candlestick charts](#monthly-candlestick-charts), banner, news header, fonts, alignment, secondary windows, Help viewer (when present), QM alerts and Windows control colors. |
| `icon` | Green icon inside WSR.EXE and the QM.EXE alert helper and matching CrossOver menu and macOS launcher icon files when detected. |

Newspaper replaces Rosé Pine Dawn for `--theme light`. Evening Edition replaces
Rosé Pine Moon for `--theme dark`. The launcher upgrades
previous skins on its next automatic switch. For fixed themes, rerun the installer.

Buy Stock, Sell Stock and all Research Report recommendation states use the
standard button colors in both themes. The recommendation text stays visible
without a separate color code.

**Either skin affects all applications in the selected bottle or prefix.**
Use a dedicated WSR prefix for isolation. The installer edits the Windows color
settings and disables visual styles in that prefix. Font rendering depends on
available fonts, especially PT Serif, Arial and Menlo. The visual preview and
startup tests used macOS CrossOver. Stock Wine on Linux has not been visually tested.

## Optional CrossOver font settings

These scripts target the macOS CrossOver bottle named `WSR 9.85` and affect
every app in it. They run separately from the skin installer and its undo command.

- `python3 wsr-fonts.py check` reads menu and message fonts through CrossOver.
  Run `python3 wsr-fonts.py newspaper` for 9 pt PT Serif menus (bold) and
  message boxes (regular). Use `apply` for Arial Bold or `restore` for the
  original Tahoma settings. Add `--bottle "Name"` to target another bottle.
  Restart the bottle to pick up the fonts. They persist across theme switches.
- After shutting down the bottle, run `python3 wsr-secondary-fonts.py` to
  preview caption, icon and status fonts. Add `apply` to use Arial Bold at
  the existing sizes. Registry backups go in the bottle's `.wsr-font-backups`.

## Monthly candlestick charts

The `skin` option includes candlesticks for stocks, interest rates, bond yields,
commodities and other monthly histories in both themes and chart sizes.

The two charts show the same monthly price history for Worthington Industries (WOR).
Select either image to view it at full size.

| Proof · Light | Evening Edition 02 · Dark |
| --- | --- |
| [![WOR monthly candlesticks on salmon paper](screenshots/proof-chart.png)](screenshots/proof-chart.png) | [![WOR monthly candlesticks on charcoal paper](screenshots/evening-chart.png)](screenshots/evening-chart.png) |

Teal shows a rise and red shows a fall. The wick shows the monthly high
and low. Each body ends at the monthly close and uses the previous close
as an **estimated open** because the game supplies only high, low and close.
A neutral mark indicates the first month of available history, a month after
a gap, or no visible change at the current scale.

Wicks and horizontal gridlines stay one pixel thick. Both axes and the latest
quote use 12px bold PT Serif. Each year is centered under its long tick.
The ownership diagram uses vertically centered bold labels.

## Follow macOS appearance at launch

For automatic switching through CrossOver itself, quit the game, shut down
the bottle and run the following from the repository, adjusting the bottle name.

```sh
bottle="$HOME/Library/Application Support/CrossOver/Bottles/WSR 9.85"
python3 crossover_theme.py "$bottle"
```

Open Wall Street Raider normally from CrossOver. This optional setup uses
CrossOver's Wine BinPath in this bottle only. A small shell script checks
appearance for the game shortcut before handing off to the original loader.
Keep this repository at the same path. When a switch is needed, the launcher waits up to 45 seconds for Wine
to finish shutting down. If the check fails, a dialog lets you cancel or
open with the existing colors.
See `.wsr-theme/last.log` inside the bottle for details. The original bottle
configuration is backed up there. Run `python3 crossover_theme.py "$bottle" --remove`
to disable automatic switching before using a fixed theme or undoing the skin.
Tested with CrossOver 26.3.0 on macOS.

Alternatively, after installing the skin, double-click **Wall Street Raider.command** in this
folder each time you play. Keep it beside install.py. The shortcut opens
Terminal, checks macOS appearance, matches the installed skin and opens the
CrossOver launcher for that bottle. It preserves the hotkey and icon choices.
It expects one detected game and a matching CrossOver launcher. For multiple
games replace `--crossover` in the shortcut with `--path "/path/to/WSR.EXE"`.

Appearance changes take effect on the next configured launch. Save and exit WSR
and shut down the bottle before switching. Both executables contain colors
and Wine can overwrite registry edits while running. Without the optional setup, the ordinary CrossOver
launcher keeps the last applied theme. An unchanged theme needs no writes.
Each actual switch creates a new local backup, so disk usage grows with switches.

To change an installed skin once without launching, run one of these commands
from the repository. Substitute `--wine` or `--path` as needed. Only `system`
requires macOS.

```sh
python3 install.py --crossover --switch --theme light --yes
python3 install.py --crossover --switch --theme dark --yes
python3 install.py --crossover --switch --theme system --yes
```

For a fresh light installation use `python3 install.py --crossover --theme light --yes`.
Running the regular installer without a theme defaults to dark.

## Command line

```sh
python3 install.py --crossover --dry-run --yes
python3 install.py --wine --only hotkeys icon
python3 install.py --path "/path/to/wsr/WSR.EXE" --yes
python3 install.py --path "/path/to/game" --prefix "/path/to/prefix" --only skin
python3 install.py --path "/path/to/game" --undo
```

CrossOver searches `~/Library/Application Support/CrossOver/Bottles`.
Wine searches `$WINEPREFIX` or `~/.wine`. A custom path can be an executable,
game folder, prefix or search root. For a game outside `drive_c`, supply its
prefix with `--prefix` when applying or restoring the skin.

`--only` specifies the entire desired patch set. Rerunning the installer can
remove previously selected patches. `--yes` accepts defaults and skips the
final prompt. Use `--dry-run` to see which files would change without writing.

## Backups and recovery

The installer checks the game build, saves every affected original file under
`.wsr-patches/<timestamp>/` in the game directory, and verifies replacements.
It attempts rollback on a write failure. Keep the backups private. They may
include full executables and a Wine registry snapshot. Never commit them.
If interrupted, preserve the newest backup and its manifest before retrying.

`--undo` restores the state before this installer first changed each file.
Only managed color keys are restored in user.reg. Other settings are preserved.
If you previously applied the legacy hotkeys patch, retain its verified
`WSR.EXE.pre-hotkeys` file. Undo on that installation returns to the previous
hotkey build. Pre-existing launcher overrides also remain as they were.
Unexpected changes to a managed file or color key stop the installer.

CrossOver may cache or regenerate launcher icons. Restart CrossOver to refresh
its menu. Finder custom icon overrides may take precedence. The installer
updates the matching launcher resources and leaves Finder overrides alone.

## Development

The approved Git checkpoints are `proof-light-checkpoint` for Proof and
`evening-dark-checkpoint` for Evening Edition 02. The
[original handoff](DARK_THEME_HANDOFF.md) records the light baseline and
the preview workflow used to develop the dark theme.

Run `python3 test_local.py "/path/to/clean/wsr"` with original WSR.EXE and
QM.EXE. The tests use temporary directories, exercise all patch combinations,
simulate a failed write, and check restore and unsupported builds.

For rendering checks, install the optional Python package `unicorn`.
Run `python3 test_dashboard.py "/path/to/clean/wsr"` to check dashboard
layout, captions and text placement in both themes with and without hotkeys.
Run `python3 test_charts.py "/path/to/clean/wsr"` to check both chart sizes
and themes. The installer itself needs no extra packages.

The engine builds from verified local bytes. The `assets/` directory includes
assembly for hotkeys, font initialization, dashboard text and monthly charts.
`assets/dashboard.txt` contains the hexadecimal bytes of the `.text` section
assembled from `assets/dashboard.s`. Each edition appends a 2,048-byte
read-only executable section named `.paint` from `assets/gazette.txt`,
assembled from `assets/gazette.s`. For `assets/evening.txt`, prepend
`.set EVENING,1` to the assembly before compiling. This variant shares an
ink routine between news and financial fields after the unchanged report painter. It extends the dashboard color handler
for the stock price, balance sheet, status fields, news list and native Go
button. Both themes use 13px bold PT Serif for section captions.
News separators appear only at the tested 15px row height to avoid clipping
other fonts. The Go button keeps its default action and reports its focus and pressed states to the painter.
The Commodity Trading Desk uses the theme’s ink on the heading strip for the selected commodity.
Its disabled buttons use the system gray text color and retain their native
disabled state. Both themes use flat buttons in the transaction, commodity,
report and stock chart dialogs. Report lists retain their fixed-width font and
original row text, including company selection markers. The report painter
masks only space-padded trailing `@C` codes with four digits at column 101 or
later. It masks the focus outline on an empty first row and extends the native
selection color through the five-pixel text inset. Report generation and printing retain the original text. Quote names use a
single line and stop before the price column.
Most text patches list hexadecimal file offsets and replacement bytes. Skin offsets use
the expanded layout from `engine.skin`. The chart file `assets/charts.txt`
uses virtual addresses from the section names in `assets/charts.s`. The BGR
files contain replacement dashboard artwork. No game installation, saves,
registry, or license data are required in the repository.

## Masthead credits

The façade drawings adapt [TomasEE’s view of the New York Stock Exchange](https://commons.wikimedia.org/wiki/File:New_York_Stock_Exchange_-_panoramio_%282%29.jpg)
([CC BY 3.0](https://creativecommons.org/licenses/by/3.0/)).
The waterfront drawings adapt [DavFace’s March 2019 panorama from Jersey City](https://commons.wikimedia.org/wiki/File:Lower_Manhattan_from_Jersey_City_March_2019_Panorama.jpg)
([CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)).
The cropped, re-illustrated waterfront views share that same license.
