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
  stay intact for Calibre). `empty --remove-empty` removes
  only folders verified to hold 0 files; `purge` is the tool's
  only permanent file deletion, and it only ever deletes files
  inside `_similar/` and `_duplicates/` older than the days
  set, only with `--apply` after a preview (see section 14).
- The GUI (`gui.py`) needs a display to open its window; on a
  headless machine it cannot be opened (Tk raises `TclError`),
  so use the command-line tool there. Its underlying logic
  was tested headless — see section 10 above. The Compare
  window is the same: it needs a display, and without Pillow
  it shows filenames/details instead of thumbnails.
- The tool works on local folders only. It does not connect
  to Google Drive or Google Photos. The sync bridge
  (`sync_bridge.py`) is the exception in workflow only: it
  writes a manifest for Neil to share via Drive/GitHub
  himself — it makes no network connection of its own.
  `takeout` likewise does not download from Google Photos —
  the Takeout export must be downloaded and unzipped first
  (see section 15 for its limitations), and `schedule` only
  generates the schtasks / cron command on this Linux machine
  — the Windows task creation itself was not run end-to-end
  here.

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

## 14. v1.2.0 — side-by-side compare + purge/retention (tested 2026-12-07, Python 3.12.3, Pillow 10.2.0)

Test script: `/tmp/test_v12.py` (not in the repo — it creates its
own sample folders under `test-data/`, which is git-ignored, and
removes them afterwards). **51 checks, all PASS** after one fix
(see "Bugs found" below). The original sections 1–13 were also
re-run and still pass (`report` on the sample still shows 14
files, `duplicates` still finds 2 groups, `organise` dry-run
still plans 14 moves).

### 14.1 Compare — CLI and details

On a folder with a same-time burst pair (`2021-06-01-a.jpg` /
`2021-06-01-a2.jpg`, mtimes 1 s apart), an exact-duplicate
pair (`note.txt` / `note-copy.txt`), a dark singleton and a
normal photo:

- `image_details()` returns name, size, filename date
  (`2021-06-01`) and dimensions (`120x80`) for a JPEG, and
  does not crash on a missing file (size 0).
- `find_compare_pairs()` finds the similar pair and the
  duplicate pair; the dark singleton is not a pair;
  `--source similar` / `--source duplicates` filter correctly.
- `compare` (list mode) prints both pairs with details and
  moves nothing; `compare --keep … --move …` dry-run moves
  nothing; `--apply` keeps the first file and moves the other
  to `_similar/` (similar) or `_duplicates/` (duplicates),
  and logs the move in `.organiser-moves.json`.
- `--keep` without `--move` exits 2; `--keep` on a missing
  file exits 2; `--move` naming the kept file moves nothing.
- A 3-member similar group is one pair; `--move` repeated
  moves both others to `_similar/`.
- Tags follow a compare move (`tag find burst` returns the
  `_similar/` path), and `undo --apply` restores the file.

### 14.2 Purge — retention, scope and logs

On a folder with `_similar/` and `_duplicates/` holding old
(40 days) and young files, an old file at the top level, an
old photo in `Photos/`, and a file whose mtime is recent but
whose undo-log moved date is 40 days old:

- `find_purge_candidates(days=30)` returns exactly the old
  files in the holding folders — including the moved-date
  case (basis `moved`) — and never the young files, never the
  old files outside the holding folders.
- `--days 90` returns nothing for 40-day-old files;
  `--folder similar` lists only `_similar/`; `--days -1`
  raises `ValueError` in the library and exits 2 on the CLI.
- `purge` dry-run deletes nothing; `purge --folder similar
  --apply` deletes only the old `_similar/` files; a second
  `purge --apply` deletes the old `_duplicates/` file; a
  third reports "nothing to purge". The young files, the
  top-level old file and the old photo in `Photos/` all
  survive every run.
- `.organiser-purged.json` is written, valid JSON, listing the
  purged files; the purged files' entries are removed from
  `.organiser-moves.json` while other entries are kept.
- `quarantine_summary()` counts the files left in quarantine;
  `report --export report.json` includes `quarantine` and
  `purgeable_30d_plus` fields, and the text report has a
  quarantine line.
- `organise` on the same folder does not re-move files out of
  `_similar/` / `_duplicates/` (regression fix in v1.2.0 —
  both holding folders are now skipped, as `_duplicates/`
  already was).

### 14.3 GUI (gui.py) — logic only, window not opened

No display was available, as in section 10. The new headless
wrappers (`compare_pairs`, `compare_details`, `compare_keep`,
`preview_purge`, `apply_purge`) all return exit code 0 and
behave as the CLI does: `compare_pairs` finds a burst pair,
`compare_keep` moves the other file to `_similar/`,
`preview_purge` is a dry-run, and `apply_purge` deletes only
the old quarantined file. `make_thumbnail()` returns `None`
without a display instead of crashing (it checks for a Tk
root first, so Pillow's `PhotoImage` is never created
headless). `CompareWindow` and `open_compare_window` exist;
the window itself was not opened here, as it needs a display.

## Bugs found and fixed during v1.2 testing

1. `image_details()` crashed with `FileNotFoundError` on a
   missing file, because `photo_date()` / `video_date()` call
   `stat()` on the file. Fixed: the date lookup is wrapped
   in `try/except OSError` and returns date `None`, source
   `"missing"`.
2. `organise` would re-move files out of `_similar/` on a
   second run (it already skipped `_duplicates/`). Fixed:
   `plan_organise()` now skips both holding folders, and
   `find_duplicate_groups()` likewise skips `_similar/`.
3. `make_thumbnail()` created a `PhotoImage` with no Tk root
   on a headless machine, which Pillow only reported later
   as an ignored `__del__` exception on stderr. Fixed: it
   returns `None` immediately when `tk._default_root is None`.

## 15. v1.3.0 — Google Photos Takeout helper, "what's changed", schedule (tested 2026-12-07, Python 3.12.3, Pillow 10.2.0)

Test script: `/tmp/test_v13.py` (not in the repo — it creates its
own sample folders under `test-data/`, which is git-ignored, and
removes them afterwards). **75 checks, all PASS.** The v1.2 test
script (`/tmp/test_v12.py`) was also re-run: 50/51 pass, the one
failure being its version check expecting 1.2.0 (now 1.3.0) —
not a regression. The v1.1 script (`/tmp/test_v11.py`) still
passes fully (47 checks, no failures). The original sections
1–12 were spot-checked again (`organise` dry-run still plans
14 moves on the sample, `duplicates` still finds 2 groups,
`report` still shows 14 files, `similar` still runs).

### 15.1 Takeout

Test folder with a photo whose sidecar says 2019-03-04 while
its filename says 2021-01-15, an `-edited` file whose only
sidecar belongs to the original (2020-07-07), a `(1)` copy
with the `IMG_1234.jpg(1).json` sidecar (2018-01-02), a photo
with no sidecar, a video with a `creationTime`-only sidecar
(2017-05-05), a photo with a broken sidecar, a photo with a
sidecar holding no date keys, a Live Photo pair
(`IMG_20210122.jpg` + `.mov`) with a sidecar for the still
(2020-02-02), plus `archive_browser.html` and `metadata.json`:

- `takeout_sidecar_candidates()` returns the `-edited` fallback,
  the `(1)` quirk name and the ` (1)` fallback in the right order.
- `takeout_json_date()` prefers `photoTakenTime` over
  `creationTime`, falls back to `creationTime`, and returns None
  for a broken sidecar or one with no date keys.
- `takeout_date()` returns the JSON date (2019-03-04, 2020-07-07,
  2018-01-02) where a sidecar exists and the filename date
  otherwise (2021-01-18, and for the broken/empty sidecars).
- Dry-run plans 9 moves (7 photos, 1 video, 1 live-photo `.mov`),
  reports "5 file(s) dated from their Takeout JSON sidecar", and
  creates no `Photos/` folder — nothing moved. Sidecars,
  `archive_browser.html` and `metadata.json` are not planned moves.
- `--mode photos` plans no video.
- `--apply` moves all 9 files to the JSON-dated folders
  (`Photos/2019/03`, `Photos/2020/07`, `Photos/2018/01`,
  `Photos/2020/02` with both Live Photo files,
  `Videos/2017/05`); sidecars, the index and the metadata stay
  in place; moves are logged to `.organiser-moves.json`.
- `undo --apply` restores the files to the top level.
- A folder with no sidecars at all behaves like `organise`
  (filename dates, other files to `Documents/`).

### 15.2 Changes

Test folder starting with `a.txt` and `b.txt`, plus an
`organiser-weekly-report.json` that must be excluded:

- First `changes` run creates `.organiser-snapshot.json` (valid
  JSON: `created`, `root`, `total_files: 2`, per-file size/mtime/
  MD5; the snapshot itself and the weekly report are excluded).
- A 101 MB sparse file is listed with `"md5": null` (the 100 MB
  hash limit); it was removed again after that check.
- After adding `c.txt` (same content as `a.txt`), renaming
  `b.txt` to `b-renamed.txt`, adding identical `d.txt`/`e.txt`
  and a 2 KB `big.bin`, `changes --big-size 1KB` reports:
  4 new files, 1 moved (`b.txt -> b-renamed.txt`), 0 deleted,
  1 big new file, 2 new duplicate groups (a/c and d/e),
  total files 2 -> 6, size change +2.0 KB, and "Snapshot not
  updated".
- `--since <today>` still lists the 4 new files; `--since
  <tomorrow>` lists 0; `--since LAST` matches the plain diff;
  `--since not-a-date` exits 2.
- `changes --update` refreshes the snapshot to 6 files; the
  next run reports "Nothing changed since the snapshot."
  (0 new, 0 moved, 0 deleted, +0 B).
- Deleting `a.txt` is then reported as 1 deleted file,
  total files 6 -> 5.
- `report` on the folder includes a "Changes since snapshot"
  line, and `report --export report.json` includes
  `changes_since_snapshot` (`new_files: 0`, `gone_files: 1`);
  `report` on a folder with no snapshot says "no snapshot yet".

### 15.3 Schedule

Generation only — the real crontab / Task Scheduler was never
modified (the CLI tests use `--script-only`):

- `generate_schedule()` on Linux writes
  `organiser-weekly-preview.sh` (executable bit set) whose
  content runs `report --export …` and contains no `--apply`;
  the cron line is `0 9 * * 0 "<script>"  # file-organiser
  weekly preview` and contains no `--apply`.
- `schedule_report_command()` and the Windows `.bat` text
  (`@echo off`, `report --export`) likewise contain no `--apply`.
- `build_schtasks_command()` for a Windows path returns
  `schtasks /create /tn "File Organiser weekly preview" /tr
  "\"…organiser-weekly-preview.bat\"" /sc weekly /d SUN /st
  09:00 /f`, with no `--apply`; `generate_schedule(...,
  windows=True)` writes the `.bat` and a WED 18:30 command.
- `parse_schedule_time()` accepts `09:00` / `23:59` and rejects
  `25:00`, `9am`, `09:60`, `0900`.
- CLI: `schedule --add --folder … --script-only` exits 0,
  writes the script and prints "Nothing was installed";
  `schedule --list` exits 0 and reports no schedule in this
  VM's crontab; `schedule --remove` with nothing scheduled
  exits 1 and says so; `--add` without `--folder` exits 2;
  `--add` with `--time 99:99` exits 2; bare `schedule` exits 2.
- GUI wrappers (headless): `gui.schedule_list()` exits 0 and
  reports no schedule; `gui.create_schedule()` exits 0, writes
  the script and prints "Nothing was installed".

### 15.4 GUI (gui.py) — logic only, window not opened

No display was available, as in sections 10, 13.6 and 14.3.
The new headless wrappers (`preview_takeout`,
`apply_takeout`, `preview_changes`, `schedule_list`,
`create_schedule`) all return exit code 0 and behave as the
CLI does: `preview_takeout` plans the Takeout moves,
`preview_changes` shows the diff, `schedule_list` reports no
schedule, `create_schedule` writes the script without
installing anything. The new buttons ("Takeout (preview)",
"What's changed", "Schedule") and the Takeout Apply path
exist in `OrganiserApp`; the window itself was not opened
here, as it needs a display.

## Bugs found and fixed during v1.3 testing

1. The `schedule --add --script-only` test asserted `--apply`
   did not appear in the command output — but the output
   itself says "(no --apply anywhere in the script or the
   schedule)", so the check failed on the explanatory text.
   Not a tool bug: the test now asserts on the generated
   script file instead (the script and the cron/schtasks
   command are what must never contain `--apply`).
2. `SNAPSHOT_EXCLUDE` was first placed before
   `DEFAULT_TAGS_FILE` was defined, which would have raised
   `NameError` at import. Fixed by defining the set after
   `DEFAULT_TAGS_FILE`.

## 16. v1.4.0 — health check + broken shortcuts (tested 2026-12-07, Python 3.12.3, Pillow 10.2.0)

Test script: `/tmp/test_v14.py` (not in the repo — it creates its
own sample folders under `test-data/`, which is git-ignored, and
removes them afterwards). **54 checks, all PASS** after one fix
(see "Bugs found" below). The original sections 1–12 were
spot-checked again (`report` still shows 14 files on the sample,
`organise` dry-run still plans 14 moves, `duplicates` still finds
2 groups).

### 16.1 Health check

Thresholds tested directly on `drive_status()` (1 GB = 1024³):

- 20 GB free of 100 GB → PASS; 50 GB of 100 GB → PASS.
- 12 GB free of 100 GB → WARN (below 15 GB); 24 GB free of
  200 GB → WARN (below 15%, even though over 15 GB).
- 9 GB free of 100 GB → FAIL (below 10 GB); 9 GB free of
  200 GB → FAIL (below 10%). 0 total → FAIL.

On a test folder (a 5,000 B file in `big/`, a 2 B file in
`small/`, one empty folder, a 100 B `.exe` with a 2001 mtime):

- `build_health_data()` reports 3 files, 5,102 B total, biggest
  folder `big` (5,000 B), 1 empty folder, the old installer
  listed, uptime known (not "unknown") on this Linux machine,
  drives including `/`, every drive status PASS/WARN/FAIL,
  overall status present, and 5 Windows checks with
  CrystalDiskInfo first (SMART is pointed at, not read).
- CLI: `health` exits 0 and prints the overall status and the
  biggest folders; `--export health.json` writes valid JSON
  (`total_files: 3`); `--export health.txt --format text`
  writes a text report; a missing folder exits 2.

### 16.2 Broken shortcuts

The test builds real Shell Link files with a minimal
hand-written builder (76-byte header + LinkInfo with a
LocalBasePath, ANSI and Unicode variants), plus `.url` files:

- `parse_lnk_target()` returns the target for ANSI and
  Unicode links, and `None` for a junk file and an empty file.
- `parse_url_target()` returns the `URL=` value, and `None`
  when there is no `URL=` line.
- `find_shortcuts()` on a folder with 8 shortcuts reports:
  good ANSI and good Unicode links "ok", an absolute and a
  relative broken link "broken", junk and empty links
  "unknown", a web `.url` "web", and a `.url` with no URL
  "unknown".
- CLI dry-run moves nothing and creates no
  `_broken-shortcuts/` folder; `--apply` moves exactly the
  2 broken shortcuts there, leaves the good / unknown / web
  shortcuts in place, and a second run does not re-report
  the moved ones.
- Tagging a broken shortcut before `--apply`, then
  `tag find`, returns the `_broken-shortcuts/` path — the
  tag followed the move. `undo --apply` restores the broken
  shortcut to the top level.
- A missing folder exits 2.

### 16.3 GUI (gui.py) — logic only, window not opened

No display was available, as in sections 10, 13.6, 14.3 and
15.4. The new headless wrappers (`health_folder`,
`export_health`, `preview_shortcuts`, `apply_shortcuts`) all
return exit code 0 and behave as the CLI does:
`health_folder` reports the folder, `preview_shortcuts`
is a dry-run, `apply_shortcuts` moves the broken shortcuts.
The new buttons ("Health check", "Broken shortcuts") and
the shortcuts Apply path exist in `OrganiserApp`; the window
itself was not opened here, as it needs a display.

## Bugs found and fixed during v1.4 testing

1. The Unicode `.lnk` parser searched for the UTF-16
   terminator `b"\x00\x00"` anywhere in the bytes. The
   trailing `\x00` of the last character plus the first
   `\x00` of the terminator looks like one, so the last
   character was chopped off ("real.txt" → "real.tx").
   Fixed: the terminator is now searched for only on
   2-byte boundaries from the start of the Unicode string.
2. The test itself first expected 7 shortcuts in the test
   folder, which actually holds 8 (good, good-unicode,
   broken, broken-relative, junk, empty, web, bad-url).
   Not a tool bug — the expectation was corrected to 8.

## Limitations added in v1.4.0

- `health` does not read SMART itself and never runs `sfc`,
  DISM or the Windows Memory Diagnostic — it lists them for
  the user to run, because they need Admin rights, a reboot,
  or 10–30 minutes. Uptime on macOS is "unknown" (no
  `/proc/uptime`). On Linux the drives checked come from
  `/proc/mounts`; a mount not listed there is not checked.
- `shortcuts` parses `.lnk` targets from the LinkInfo block
  only: a shortcut whose target is a shell namespace item
  (e.g. a Control Panel item) rather than a file path has
  no usable LocalBasePath and is reported "unknown". A
  shortcut to a disconnected network drive is reported
  "broken" even though the target may return when the drive
  reconnects — check the target before applying. On Linux,
  a shortcut pointing at a Windows path is reported
  "broken" because that path does not exist here.

## Limitations added in v1.3.0

- `takeout` reads the JSON sidecars but never moves them, so
  after sorting they stay in the export folder while the
  photos move — keep the export folder until the sidecars are
  no longer needed. `-edited` files keep their `-edited`
  name; `rename --strip-copies` cleans up `(1)` suffixes
  afterwards. The tool does not download from Google Photos —
  the Takeout export must be downloaded and unzipped first.
- `changes` reports new, moved and deleted files only — a file
  edited in place (same path, changed content) is not
  reported. Moved detection needs the MD5, so files over
  100 MB (stored without a hash) show as deleted + new
  instead of moved. The snapshot is per folder; moving the
  whole folder still works (paths are relative).
- `schedule` on Windows generates the schtasks command but it
  was not run end-to-end from this Linux machine — if
  `schtasks /create` fails on the PC, run the printed command
  in an administrator Command Prompt. The cron entry is
  marked with a `# file-organiser weekly preview` comment so
  `--remove` and a second `--add` can find it; other crontab
  entries are left alone. The scheduled report overwrites the
  same report file each week. The generated script file
  itself shows up once as a new file in `changes` (it is a
  real file in the folder); only the weekly report file is
  excluded from snapshots.
