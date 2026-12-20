# Wall Street Raider 9.85 patches

Install your own retail copy of Wall Street Raider through CrossOver or Wine first.
This local installer uses Python 3.9 or newer with only the standard library.
It supports the specific 32-bit 9.85 release identified by the hashes in
`engine.py`. The Steam release and unknown builds are excluded.

## Install

1. Save your game and shut down the selected bottle or Wine prefix.
2. Run `python3 install.py` from this repository.
3. Choose CrossOver, Wine, or a custom path. Select the game if several are found.
4. Press Enter to enable each default patch, or enter `n` to skip it.
5. Review the paths and type `y` to apply. Reopen the game normally.

| Option | What changes |
| --- | --- |
| `hotkeys` | [Extended keyboard controls](HOTKEYS.md) for the dashboard, charts, transactions, quotes and database search. Space and Tab change behavior. |
| `skin` | Version 10 dashboard, banner, news header, fonts, alignment, secondary windows, QM alerts and Windows control colors. |
| `icon` | Green icon inside WSR.EXE and the QM.EXE alert helper and matching CrossOver menu and macOS launcher icon files when detected. |

**The dark skin affects all applications in the selected bottle or prefix.**
Use a dedicated WSR prefix for isolation. The installer edits the Windows color
settings and disables visual styles in that prefix. Font rendering depends on
available fonts, especially Arial, Tahoma and Menlo. The visual preview and
startup tests used macOS CrossOver. Stock Wine on Linux has not been visually tested.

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

Run `python3 test_local.py "/path/to/clean/wsr"` with original WSR.EXE and
QM.EXE. The tests use temporary directories, exercise all patch combinations,
simulate a failed write, and check restore and unsupported builds.

The engine builds from verified local bytes. Hotkey assembly and the skin
font initializer are included as reference source in `assets/`. The text
patches list hexadecimal file offsets and replacement bytes. Skin offsets use
the expanded layout from `engine.skin`. The BGR files contain replacement
dashboard artwork. No game installation, saves, registry, or license data
are required in the repository.
