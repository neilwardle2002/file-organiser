# Tests

Tested 2026-12-05, Python 3.12.3, Pillow 10.2.0 installed (but the
tool was also tested with Pillow blocked, to check the stdlib
EXIF fallback). All tests used sample files only, under
`test-data/` — no real user files, Google Drive or Google Photos
were touched. `test-data/` is git-ignored.

## Test data

Created with `/tmp/make_test_data.py` in `test-data/sample/`:

- `2020-12-29-swan.jpg` — fake photo, filename date 2020-12-29
- `IMG_20201227_grogu.jpg` — fake photo, filename date 2020-12-27
- `undated.jpg` — fake photo, no date in name, mtime 2019-06-01
- `exif-photo.jpg` — real 10×10 JPEG made with Pillow, EXIF
  DateTimeOriginal `2021:05:04 10:00:00`, no date in filename
- `2015-10-13 10.44.02.mp4` — fake video
- `notes.txt`, `report.pdf`, `song.mp3`, `archive.zip`,
  `spreadsheet.xlsx` — one of each type
- `hello.txt` + `hello-copy.txt` — exact duplicates (same content)
- `swan-copy.jpg` — exact duplicate of the swan photo, no date
  in its own filename
- `hello-different.txt` — same size as `hello.txt`, different
  content (must NOT be reported as a duplicate)
- `.hidden.txt` — hidden file, must be skipped by default
- `link-to-notes.txt` — symlink, must be skipped, never followed

## Commands run and results

All commands run from `~/workspace/file-organiser/`.

### 1. Help / compile — PASS

```bash
python3 -m py_compile organiser.py
python3 organiser.py --help
python3 organiser.py organise --help
python3 organiser.py tag --help
```

### 2. Report (read-only) — PASS

```bash
python3 organiser.py report test-data/sample
```

- Total files: 14 (hidden file and symlink correctly excluded)
- Total size: 972 B
- Photos: 5 (2 undated — `undated.jpg` and `swan-copy.jpg`, correct)
- Duplicate groups: 2, 45 B in extra copies
- Largest file correctly listed first: `exif-photo.jpg`, 721 B

### 3. Search — PASS

```bash
python3 organiser.py search test-data/sample --name swan
python3 organiser.py search test-data/sample --ext .jpg
python3 organiser.py search test-data/sample --min-size 20 --after 2020-01-01
python3 organiser.py search test-data/work --name nomatch
```

- `--name swan`: 2 matches, both swan files.
- `--ext .jpg`: 5 matches, all photos.
- `--min-size 20 --after 2020-01-01`: 6 matches.
- `--name nomatch`: "No files matched."

### 4. Duplicates, dry-run — PASS

```bash
python3 organiser.py duplicates test-data/sample
```

- 2 groups found, 45 B in extra copies.
- Group 1: `hello.txt` (keep) / `hello-copy.txt` (extra).
- Group 2: `2020-12-29-swan.jpg` (keep) / `swan-copy.jpg` (extra).
- `hello-different.txt` correctly NOT grouped.
- Dry-run moved nothing.

### 5. Organise, dry-run — PASS

```bash
python3 organiser.py organise test-data/sample
```

- 14 planned moves: 5 photos, 9 files.
- `2020-12-29-swan.jpg` → `Photos/2020/12/`
- `IMG_20201227_grogu.jpg` → `Photos/2020/12/`
- `exif-photo.jpg` → `Photos/2021/05/` (EXIF date, correct)
- `undated.jpg` → `Photos/2019/06/` (modified-date fallback, correct)
- `report.pdf` / `spreadsheet.xlsx` → `Documents/`
- `2015-10-13 10.44.02.mp4` → `Videos/`
- `song.mp3` → `Audio/`, `archive.zip` → `Archives/`
- Dry-run moved nothing.

### 6. Organise + duplicates, --apply on a copy — PASS

```bash
rm -rf test-data/work && cp -a test-data/sample test-data/work
python3 organiser.py organise test-data/work --apply
python3 organiser.py duplicates test-data/work --apply
```

- Organise moved 14 files, skipped 0. Tree verified with `find`:
  photos in `Photos/2019/06`, `Photos/2020/12`, `Photos/2021/05`;
  documents in `Documents/`; video in `Videos/`; audio in
  `Audio/`; archive in `Archives/`.
- Hidden file `.hidden.txt` stayed in place; symlink stayed in
  place and was not followed.
- Duplicates moved 2 extra copies to `test-data/work/_duplicates/`
  (`hello-copy.txt`, `swan-copy.jpg`); the kept copies stayed.
  Nothing was deleted.
- Report after: duplicate groups 0; total files 15 (the extra
  file is the `tags.json` created by the tag test below).

### 7. Idempotency / _duplicates exclusion — PASS after a fix

Re-running `organise` on the organised copy at first planned
to move the `_duplicates/` files back out. Fixed in
`organiser.py`: `plan_organise()` now skips anything under
`_duplicates/`. After the fix:

```bash
python3 organiser.py organise test-data/work
# Nothing to organise in ... — everything is already in place.
```

### 8. Tag — PASS

```bash
cd test-data/work
python3 ../../organiser.py tag --tags-file tags.json add Photos/2020/12/2020-12-29-swan.jpg lake shrewsbury
python3 ../../organiser.py tag --tags-file tags.json add Documents/notes.txt personal
python3 ../../organiser.py tag --tags-file tags.json list
python3 ../../organiser.py tag --tags-file tags.json find lake
python3 ../../organiser.py tag --tags-file tags.json list --file Photos/2020/12/2020-12-29-swan.jpg
python3 ../../organiser.py tag --tags-file tags.json remove Photos/2020/12/2020-12-29-swan.jpg shrewsbury
python3 ../../organiser.py tag --tags-file tags.json find shrewsbury
```

- Add, list, find, list-for-one-file and remove all worked.
- After removing `shrewsbury`, `find shrewsbury` correctly
  reported "No files tagged 'shrewsbury'." and the file kept
  only the `lake` tag.

### 9. EXIF without Pillow (stdlib fallback) — PASS after a fix

```bash
python3 -c "… block PIL imports …; import organiser; print(organiser.photo_date(Path('test-data/sample/exif-photo.jpg')))"
```

- First run returned `None`: the stdlib JPEG EXIF reader only
  looked in the Exif sub-IFD, but Pillow writes
  DateTimeOriginal directly in IFD0. Fixed in
  `organiser.py`: the stdlib reader now checks IFD0 as well as
  the Exif sub-IFD, for tags 0x9003, 0x9004 and 0x0132.
- After the fix, with Pillow blocked: `photo_date` returned
  `(2021-05-04, 'exif')`. With Pillow on: the same result.
- A fresh organise copy (`test-data/work2`) also placed
  `exif-photo.jpg` in `Photos/2021/05/`.

## Bugs found and fixed during testing

1. Typo `except Value (ValueError):` in `_parse_exif_datetime`
   — fixed to `except ValueError:`.
2. `organise` would re-move files out of `_duplicates/` on a
   second run — fixed by excluding `_duplicates/` in
   `plan_organise()`.
3. Stdlib EXIF reader missed DateTimeOriginal stored directly
   in IFD0 — fixed to check IFD0 and the Exif sub-IFD.

## 10. GUI (gui.py) — PASS (logic), window not opened

Tested 2026-12-05, same environment. No display was available
(`$DISPLAY` unset), so the window itself could not be opened
here — `tk.Tk()` raises `TclError: no display name`, as
expected on a headless machine. Everything except actually
opening the window was tested, on a fresh copy
`test-data/gui-test/` of the sample data (removed afterwards).

```bash
python3 -m py_compile gui.py organiser.py   # OK
python3 -c "import gui"                     # OK, no window launched
```

The GUI's functions in `gui.py` (`preview_organise`,
`apply_organise`, `preview_duplicates`, `apply_duplicates`,
`search_files`, `report_folder`, `tag_file`, `find_tag`,
`validate_folder`) all call `organiser.py` via `run_cli()` and
were tested on `test-data/gui-test/`:

- Organise preview: 14 planned moves, "Dry-run only", and
  no `Photos/` folder was created — preview moved nothing.
- Duplicates preview: 2 groups, 45 B extra, no `_duplicates/`
  folder created — preview moved nothing.
- Search `--name swan`: 2 matches; `--ext .jpg`: 5 matches;
  `--name nomatch`: "No files matched."
- Report: 14 files, 2 duplicate groups.
- Tag add (`lake`, `shrewsbury` on the swan photo) then
  `find lake`: 1 file, tags stored in the folder's
  `.organiser-tags.json`.
- Apply organise: "Moved 14 file(s), skipped 0" —
  `Photos/2021/05/exif-photo.jpg` and
  `Photos/2020/12/2020-12-29-swan.jpg` in place.
- Apply duplicates: "Moved 2 extra copy/copies" to
  `_duplicates/` (`hello-copy.txt`, `swan-copy.jpg`).
  Nothing was deleted.
- `validate_folder("")` and `validate_folder("/does/not/exist")`
  return an error message; a real folder returns None.

Known GUI limitation found in testing: after Apply moves a
file, `find tag` still lists the file under its *old* path —
tags are keyed by absolute path (the same limitation as the
CLI, noted below), and `find` does not check whether the file
is still at that path.

## Limitations

- EXIF reading covers JPEG/TIFF-style EXIF (via Pillow, or the
  built-in JPEG reader). PNG, HEIC and other formats rely on
  filename dates or modified dates unless Pillow can read
  their EXIF.
- Duplicate detection is exact-content only (MD5). Similar
  but not identical photos (e.g. burst shots a second apart)
  are not flagged — that is deliberate, to avoid deleting
  distinct photos.
- Search `--after` / `--before` use the file's modified date,
  not its taken date.
- Tags are stored by absolute file path, so a tags store does
  not survive moving the whole folder to a different location.
  `tag find` also lists a stored path even if the file has
  since been moved (e.g. by Organise) — the path shown may
  be stale.
- The GUI (`gui.py`) needs a display to open its window; on a
  headless machine it cannot be opened (Tk raises `TclError`),
  so use the command-line tool there. Its underlying logic
  was tested headless — see section 10 above.
- The tool works on local folders only. It does not connect
  to Google Drive or Google Photos.

## 11. GitHub Actions workflow (build-exe.yml) — PASS (validated, not run)

Tested 2026-12-05. The workflow was **not** run here: it
targets `windows-latest`, and PyInstaller run on Linux cannot
produce a Windows `.exe`, so running it locally would not
test the real build. What was checked instead:

```bash
python3 -c "import yaml; d = yaml.safe_load(open('.github/workflows/build-exe.yml')); print(d['name'], d['on'], d['jobs']['build']['runs-on'])"
python3 -m py_compile gui.py organiser.py   # OK — the entry points the workflow builds
```

- The YAML parses cleanly with `yaml.safe_load`.
- Workflow name is "Build Windows exe"; triggers are push to
  `main`, push of tags matching `v*`, and pull requests to
  `main`.
- Job runs on `windows-latest`, sets up Python 3.12
  (`actions/setup-python@v5`), installs PyInstaller, then
  installs `requirements.txt` (Pillow, optional) in a step
  with `continue-on-error: true`, so a Pillow install failure
  does not fail the build.
- PyInstaller commands are the documented syntax:
  `pyinstaller --onefile --windowed --clean --noconfirm --name FileOrganiser gui.py`
  and `pyinstaller --onefile --clean --noconfirm --name organiser organiser.py`.
  Both entry points exist and compile; `gui.py` imports
  `organiser.py` from the same folder, so PyInstaller will
  bundle it with the GUI exe.
- Artifact upload uses `actions/upload-artifact@v4`,
  `dist/FileOrganiser.exe` and `dist/organiser.exe`,
  `retention-days: 30`.
- Release step uses `softprops/action-gh-release@v2`, gated
  on `startsWith(github.ref, 'refs/tags/v')`, with
  `files:` listing both exes, `fail_on_unmatched_files: true`
  and `generate_release_notes: true`. The workflow sets
  `permissions: contents: write`, which that action needs
  to create a release and upload assets. The `files` input
  is the documented newline-delimited list of asset globs.
- README.md gained a "Download the Windows .exe" section
  explaining the Releases page, the Actions artifact, and
  how to trigger a release build with `git tag v1.0.0` /
  `git push origin v1.0.0`.

Limitations: the workflow has not been executed end-to-end
until it is pushed and a run happens on GitHub. The first
run on `main` (or a tag push) is the real test — check the
Actions tab for a green run and that both `.exe` files
appear as artifacts / release assets.
