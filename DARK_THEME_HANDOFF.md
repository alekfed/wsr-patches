# Wall Street Raider 9.85 | Proof to Newspaper Dark

**Approved baseline** · `proof-light-checkpoint` · `6f3714c11f44a99d2831c10ec4733aa14e0f8159`

The user approved Proof after reviewing the Trading Desk, secondary windows and
report selection with arrow keys. This is the final Newspaper light theme.
The existing dark option still renders Rosé Pine Moon. Dark design work starts
in the next chat. Work from current main and use the tag for comparison.

## Scope for the next preview

Build a dark companion to the Financial Times-inspired light design. The
proposed approach replaces Moon within the existing dark option. Keep
`--theme light|dark|system`, automatic switching, optional hotkeys and icons,
and all light outputs intact. Keep QM.EXE and the help viewer in scope.

Restrict changes to presentation. Preserve game logic, licensing, save data,
report generation, printing, row contents, selection indices, keyboard navigation
and click behavior. Never commit retail executables, bottle contents, saves or
registration data. Keep the pristine retail files in the parent directory and
the user's installed bottle untouched. Use a disposable preview for each pass.

Start with warm charcoal paper, slightly lighter heading strips, fine taupe
rules, ivory ink, pale teal gains and soft red losses. Keep deep teal behind
light text for selections, Go and Start Ticker. Check disabled labels against
the surrounding surface. Keep the approved geometry and omit diamonds.
Review the first preview with the user before committing to the palette.

## Where the theme lives

- Read [README.md](README.md), then trace `engine.render()` in `engine.py`.
  Preserve the checked intermediate hashes, patch order and layout guards.
  Several steps currently run only for light, including `newspaper_dashboard`,
  `secondary_windows` and, after icon handling, `dashboard_accents`.
  Share the rendering paths where appropriate and parameterize their colors.
- `palette.py` defines PRESS, MOON, `controls(c)` and the bottle-wide REGISTRY.
  The outline key selects flat styling. Check hardcoded colors in the assembly
  as well as the palette. Win32 COLORREF uses 0x00BBGGRR. Group fills use
  COLOR_BTNSHADOW (16), borders use COLOR_WINDOWFRAME (6) and selection uses
  COLOR_HIGHLIGHT (13). A global change can also affect disabled controls.
  Check `engine.alerts()` separately for QM.EXE.
- [Masthead](screenshots/press-banner.png) and [news title](screenshots/press-headline.png)
  show the supplied artwork. Keep the engraved exchange, skyline and double
  rule legible. Use separate dark assets. Preserve the light bottom-up,
  row-padded BGR files `assets/press-banner.bgr` (998×105) and
  `assets/press-headline.bgr` (449×28).
- `assets/newspaper.s` occupies verified padding that depends on the hotkey
  option. `assets/gazette.s` supplies the appended executable/read-only
  `.paint` section at VA 0x7eb000. Proof uses 2006 bytes padded to 2048.
  Preserve fixed offsets including the import table references at +960,
  commodity painting at +1024 and report painting at +1536. Audit literals
  such as 0x301ca2 for debt, 0xd1e2fa for rules and 0xffffff for Go.
- For those two assembly files, compile with
  `clang -target i686-windows-gnu -c assets/gazette.s -o /tmp/gazette.obj`
  or the corresponding newspaper paths. Verify the COFF .text section has
  zero relocations and extract its raw bytes into the matching .txt file as
  lowercase hex, 16 bytes per line. Check section sizes and offsets.
  Dashboard and chart assets have their own formats. See the README.
- In `install.py`, retain backup, undo, legacy recognition and switch checks.
  When the dark bytes change, preserve recognition of the outgoing Moon
  variants in the legacy mapping. Test migration from the tagged version.
  Some tests currently assume size and layout differences between the themes.
  Replace outdated assumptions with specific regression checks.

## Details that survived visual review

- PT Serif uses grayscale antialiasing (quality 4) to avoid color fringes on
  macOS. Use 12px bold for buttons, news, streaming names and financial
  amounts, 13px bold for section headings and regular for labels and the
  startup quote. Keep Menlo fixed width for reports and ticker.
- Keep vertical centering, native default actions, focus and pressed feedback.
  Preserve seven news rows, borderless news and separators at 15px row height.
  Quote rules are guarded for heights 418–420px. Quote names use
  SS_LEFTNOWORDWRAP at x507 with width 109 before prices at x617. Very long
  names may still clip. Avoid changing the supplied company strings.
- Report list 301 reads visible rows via LB_GET* during painting. It visually
  masks padded trailing @C plus four digits after column 100. Preserve the
  original markers for selection and printing. Suppress the stray focus outline
  only on the initial empty row. Arrow navigation must still paint a full-width
  teal highlight including the five-pixel inset, even on a selected blank row.
- Check the Commodity Trading Desk selected label and disabled short actions.
  The Buy/Sell advice scrollbar's disabled arrows were intentionally left
  faint because they use shared system colors.

## Verification

Run from `/Users/alekfed/tmp/wsr/wsr-patches`. The parent holds the matching
retail WSR.EXE, QM.EXE and wsrhelp.exe. The last two tests use Unicorn.
The temporary library path below worked for Proof. If gone, locate an
environment with Unicorn before running those tests.

```sh
git diff --check
python3 -B test_local.py ..
export PYTHONPATH=/tmp/wsrpress/lib
python3 -B test_dashboard.py ..
python3 -B test_charts.py ..
```

All three passed for Proof. The default generated light WSR.EXE and QM.EXE
matched the reviewed preview byte for byte and its registry palette matched
light. Compare light against these SHA-256 values for every skin combination.
The last column identifies outgoing dark builds for migration.

| Options | Proof light | Moon dark |
|---|---|---|
| skin | 1feb25d37891766ab65f60f337ac125f2b08f283bf2f937c03382c264036f1f5 | 68f9b6f349f3bcf29cb2a4b4e3dc48529d77bd22f219a410428f6859410c42b2 |
| skin + hotkeys | bdaffd9e50880fcad81313927dbc28591e049b8c266dc3967f432cdab6522333 | 6cfac1673fee53125663adf4f65bc0287e0af8688cb4de1bfc4cc40fbd7da666 |
| skin + icon | 16e251279e9f3b9b385aab7963e2b26c48971399430d43669fe230af6fe5b444 | 12698fc7a52271964658dd172f3bcb8f5380ca1473407d4bede6af29f9d17eb7 |
| skin + hotkeys + icon | 8c491aa1cc9fc19f1ab3771d806ac2f60b7567a3a50cc9a9ecb2c6eae39c515d | 06daf661e7ac30e7875621091fe1b7bf744ac404321107b8d06deaa6230b88da |

Recompute with `engine.digest(engine.render(base, options, theme))` using
pristine WSR.EXE bytes, a list of option names and light or dark.

## Isolated CrossOver preview

Confirm the source bottle is stopped. Temporary files can disappear.
If Proof is gone, locate a stopped dedicated WSR 9.85 bottle and verify its
game directory before adapting the copy step. Use a fresh name each time.
Only reset inherited patch state inside the copy.

```sh
(
  set -eu
  export CX_BOTTLE_PATH=/private/tmp/wsrpress
  name=NewspaperDark01
  dest="$CX_BOTTLE_PATH/$name"
  test -d "$CX_BOTTLE_PATH/Proof"
  test ! -e "$dest"
  test ! -e "$dest-cloned-backups"
  cp -cR "$CX_BOTTLE_PATH/Proof" "$dest"
  game="$dest/drive_c/Program Files (x86)/wsr"
  test "$(cd "$game" && pwd -P)" = "$game"
  if test -d "$game/.wsr-patches"; then
    mv "$game/.wsr-patches" "$dest-cloned-backups"
  fi
  cp ../WSR.EXE ../QM.EXE ../wsrhelp.exe "$game/"
  python3 -B install.py --path "$dest" --theme dark --yes
  python3 -B wsr-fonts.py newspaper --bottle "$name"
  cd "$game"
  /Applications/CrossOver.app/Contents/SharedSupport/CrossOver/bin/wine --bottle "$name" "$PWD/WSR.EXE"
)
```

The optional font command sets persistent 9pt menu and message fonts in
the copy. Launch in a separate long-running GUI session. Leave startup
prompts, save loading and gameplay to the user. Ask for screenshots of QM,
the Trading Desk, Research, Portfolio, Profile, Buy/Sell, Commodity and a
chart. Compare reports both on opening and after arrow navigation. Confirm
quote alignment, ticker states, disabled controls, chart wicks and grid.
Save a new checkpoint after approval.
