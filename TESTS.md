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
- Videos: 1
- Duplicate groups: 2, 45 B in extra copies
- Similar-photo groups: 3, 4 files (heuristic — see section 13;
  the 10×10 EXIF test photo is solid-coloured, so it is flagged
  blank/tiny, and the two swan copies form a same-time group)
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

- 14 planned moves: 5 photos, 1 video, 8 files.
- `2020-12-29-swan.jpg` → `Photos/2020/12/`
- `IMG_20201227_grogu.jpg` → `Photos/2020/12/`
- `exif-photo.jpg` → `Photos/2021/05/` (EXIF date, correct)
- `undated.jpg` → `Photos/2019/06/` (modified-date fallback, correct)
- `report.pdf` / `spreadsheet.xlsx` → `Documents/`
- `2015-10-13 10.44.02.mp4` → `Videos/2015/10/` (v1.1: videos by date)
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
  documents in `Documents/`; video in `Videos/2015/10` (v1.1);
  audio in `Audio/`; archive in `Archives/`.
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

**Fixed in v1.1.0** — see section 13: moves now update the
tags store, and `tag find` / `tag list` repair a stale entry
when the file is found under the tags folder.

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
  **Fixed in v1.1.0 for moves made by the tool:** `organise`,
  `duplicates`, `similar`, `sort`, `rename` and `undo` update
  the tags store to the file's new path, and `tag find` /
  `tag list` repair a stale entry when a file with the same
  name is found under the tags folder. An entry whose file
  cannot be found anywhere is shown as `[file not at this path]`.
- Similar-photo detection is a heuristic, not an exact test:
  same-time groups need sizes within 20%, and dark/blank
  detection needs Pillow for real pixel measurements (without
  Pillow it is skipped, never guessed). A solid-colour test
  photo is correctly flagged blank, but a genuinely plain
  photo (e.g. a clear sky) could be flagged too — always
  check the preview before `--apply`.
- `sort` only sorts loose files at the top of the folder;
  subfolders are left alone (by design — a book folder must
  stay intact for Calibre). `empty --remove-empty` is the only
  removal in the tool, and it only removes folders verified
  to hold 0 files.
- The GUI (`gui.py`) needs a display to open its window; on a
  headless machine it cannot be opened (Tk raises `TclError`),
  so use the command-line tool there. Its underlying logic
  was tested headless — see section 10 above.
- The tool works on local folders only. It does not connect
  to Google Drive or Google Photos. The sync bridge
  (`sync_bridge.py`) is the exception in workflow only: it
  writes a manifest for Neil to share via Drive/GitHub
  himself — it makes no network connection of its own.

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

## 12. Sync bridge (sync_bridge.py) — PASS

Tested 2026-12-05, Python 3.12.3, on sample files only
(`test-data/sample/`, the same 14 files as above). No real
user files, Drive or Photos were touched. Test copies
(`test-data/work-sync*`, `test-data/sync-test`,
`test-data/sync-contents`) were removed afterwards.

```bash
python3 -m py_compile sync_bridge.py organiser.py   # OK
python3 sync_bridge.py --help                       # OK

# 1. Snapshot (manifest only, no contents copied)
python3 sync_bridge.py snapshot test-data/sample --out test-data/sync-test
```

- Snapshot found 14 files, 972 B — the same totals as
  `organiser.py report` on the same folder. Hidden file and
  symlink correctly excluded (symlink noted on stderr).
- `manifest.json` is valid JSON, `tool: sync_bridge`,
  with per-file path (forward slashes), name, size,
  modified date, extension, kind, type folder, MD5 and
  `hashed: true` for every sample file (all under the
  100 MB hash limit). Photo dates correct:
  `2020-12-29-swan.jpg` → `Photos/2020/12`,
  `exif-photo.jpg` → `Photos/2021/05` (EXIF),
  `undated.jpg` → `Photos/2019/06` (modified-date fallback,
  counted as undated).
- `summary.txt` agrees: 5 Photos, 6 Documents, 1 Videos,
  1 Audio, 1 Archives; 2 undated photos; 2 duplicate
  groups. It states "Contents copied: none (manifest only
  — no file contents left this PC)".

```bash
# 2. Plan (local preview, same rules as organise)
python3 sync_bridge.py plan --manifest test-data/sync-test/manifest.json \
    --out test-data/sync-test/plan.json
```

- 14 moves, 5 photos + 9 files, 0 skipped — identical
  destinations to `organise` dry-run in section 5 above
  (e.g. swan photo → `Photos/2020/12/`,
  `report.pdf` → `Documents/`).

```bash
# 3. Apply, dry-run, on a fresh copy
rm -rf test-data/work-sync && cp -r test-data/sample test-data/work-sync
python3 sync_bridge.py apply --plan test-data/sync-test/plan.json \
    --root test-data/work-sync
```

- Printed all 14 moves, "Dry-run only — nothing was
  moved", and no `Photos/`/`Documents/` folders appeared
  — verified with `ls`. No `applied.json` was written.

```bash
# 4. Apply --apply on the same copy
python3 sync_bridge.py apply --plan test-data/sync-test/plan.json \
    --root test-data/work-sync --apply
```

- "Moved 14 file(s), skipped 0. Nothing was deleted."
  Tree verified with `find`: photos in `Photos/2019/06`,
  `Photos/2020/12`, `Photos/2021/05`; documents in
  `Documents/`; video in `Videos/`; audio in `Audio/`;
  archive in `Archives/`. Hidden file stayed in place.
- `applied.json` written next to the plan, listing all
  14 moves and 0 skipped.

```bash
# 5. Safety: a file changed after the snapshot is skipped
rm -rf test-data/work-sync2 && cp -r test-data/sample test-data/work-sync2
echo "CHANGED CONTENT - longer" > test-data/work-sync2/hello.txt
python3 sync_bridge.py apply --plan test-data/sync-test/plan.json \
    --root test-data/work-sync2 --apply
# Moved 13, skipped 1 — "size changed since snapshot", hello.txt left in place

# Same-size change (first byte replaced, size unchanged)
python3 -c "… replace first byte of hello.txt …"
python3 sync_bridge.py apply --plan test-data/sync-test/plan.json \
    --root test-data/work-sync4 --apply
# Moved 13, skipped 1 — "contents changed since snapshot" (MD5 check)
```

```bash
# 6. --include-contents copies small files only
python3 sync_bridge.py snapshot test-data/sample \
    --out test-data/sync-contents --include-contents
# 14 files copied into sync-contents/files/ (all samples are under 25 MB)

# 7. Sync folder inside the snapshotted folder is refused
python3 sync_bridge.py snapshot test-data/sample --out test-data/sample/sync-here
# Exit code 2, "the sync folder (--out) must not be inside the folder
# being snapshotted"

# 8. A hand-written plan (the format Muse would return) works
# plan.json with 2 moves, md5: null (size-only check)
python3 sync_bridge.py apply --plan /tmp/muse-plan.json \
    --root test-data/work-sync3 --apply
# Moved 2 file(s), skipped 0 — notes.txt → Documents/, song.mp3 → Audio/
```

Limitations specific to the sync bridge:

- A plan is only as fresh as its manifest. If files change
  after the snapshot, `apply` skips those moves (by design)
  — take a new snapshot and ask for a new plan instead of
  forcing the old one.
- Files over the 100 MB hash limit are listed with
  `md5: null`; `apply` then checks their size only.
- `--include-contents` copies only files under 25 MB.
- The bridge does not connect to Google Drive or GitHub
  itself — Neil shares the sync folder (Drive upload or a
  private repo push) and brings `plan.json` back himself.
  Muse never reaches the PC directly.

## 13. v1.1.0 — new features (tested 2026-12-07, Python 3.12.3, Pillow 10.2.0)

Test script: `/tmp/test_v11.py` (not in the repo — it creates its
own sample folders under `test-data/`, which is git-ignored, and
removes them afterwards). 46 checks, all PASS after one fix
(see "Bugs found" below). The original sections 1–12 above were
also re-run on 2026-12-07 and still pass, with two expected
v1.1 differences: `organise` now plans 5 photos + 1 video + 8
files (video to `Videos/2015/10/` instead of `Videos/`), and
`report` now lists Videos, similar-photo groups, empty folders,
large files and old installers.

### 13.1 Organise — video by date, Live Photo, undo log, tag follow

On a fresh copy of `test-data/sample` plus a Live Photo pair
(`IMG_20210102.jpg` + `IMG_20210102.mov`):

- `organise --apply`: exit 0, 14+ moves; video in
  `Videos/2015/10/`; both Live Photo files in `Photos/2021/01/`.
- `.organiser-moves.json` written in the folder, with ≥14 entries.
- Tagging the swan photo at its new path, then `tag find lake`,
  returns the new path.
- Tagging `hello.txt` before organising, then `tag find greeting`
  after `--apply`, returns `Documents/hello.txt` — the tag
  followed the move (v1.0 bug fixed).
- `undo` (dry-run) lists the moves; `undo --apply` restores
  `hello.txt` and `2020-12-29-swan.jpg` to the top level.

### 13.2 Similar photos

Test folder with a black 100×100 JPG, a white 100×100 JPG, a
100×100 gradient JPG, a burst pair (copies of the gradient, mtimes
1 second apart), and a 10×10 JPG:

- `similar` (dry-run) finds the black shot (dark), the burst pair
  (same-time), and the 10×10 shot (tiny).
- `similar --apply` moves flagged files to `_similar/`; the
  gradient photo stays in place.

### 13.3 Empty folders, large files, old installers

- `empty` lists two nested empty folders and not the folder
  holding a file; `empty --apply --remove-empty` removes only
  the empty ones.
- `large --min-size 1MB --installers --older-than 180` finds a
  2 MB file and a `.exe` with a 2020-01-01 mtime.

### 13.4 Sort Downloads

Loose files: `song.mp3`, `Cool Game Repack.zip`, `film.mp4`,
`EV Charger Manual.pdf`, `Tai Chi Basics.pdf`, `book.epub`,
`SetupTool.exe`, `notes.txt`, `photo.jpg`.

- Dry-run maps them to `Music/`, `Games/Game Archives/`,
  `Films/`, `Work Files for Luceco/EV Docs/`,
  `Learning/Tai Chi and Qigong/`, `books/`,
  `Archive - Apps & Installers/Installers/`, `Documents/`,
  `Pictures/` respectively.
- `--apply` moves them; `undo --apply` restores them.

### 13.5 Rename, content search, report export

- `rename --strip-copies` previews `report (1).txt -> report.txt`
  and `notes - Copy.txt -> notes.txt`; `--apply` renames them.
- `content --text hello` on the sample folder finds 4 matches
  (`hello.txt:1` etc.); `search --contains hello` also matches.
- `report --export report.json` writes valid JSON with
  `total_files: 14`; `report` output includes Videos,
  Similar-photo groups and Empty folders lines.

### 13.6 GUI (gui.py) — logic only, window not opened

No display was available, as in section 10. The new headless
wrappers (`similar_files`, `empty_folders`, `large_files`,
`preview_sort`, `preview_rename`, `content_search`,
`export_report`, `undo_moves`) all return exit code 0 on the
sample folder, and `save_last_folder` / `load_last_folder`
round-trip the last folder via `~/.file-organiser.json`
(the test config file was removed afterwards).

## Bugs found and fixed during v1.1 testing

1. Same-time similar grouping used a +1 KB size slack, so
   unrelated photos created within 2 seconds of each other
   (black/white/gradient/tiny test shots) were grouped and the
   gradient photo was moved on `--apply`. Fixed: same-time
   groups now need sizes within 20% of each other, no slack.
   After the fix the gradient photo stays in place and the
   burst pair is still found.
