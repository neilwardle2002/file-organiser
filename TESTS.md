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

## 17. v1.5.0 — button descriptions + grouped GUI (tested 2026-12-08, Python 3.12.3, no Pillow needed for the checks)

Test scripts: `/tmp/test_v15.py` (headless, 85 checks) and
`/tmp/test_v15_gui.py` (opens the real window under Xvfb and
inspects its widgets, then closes it). Neither is in the repo.
Both test on copies under `/tmp` — `test-data/sample` is
copied, never modified in place, and no real files are touched.

### 17.1 Descriptions

- `gui.BUTTON_DESCRIPTIONS` covers all 25 buttons in the
  window, including Browse… and Browse file… — every
  description is 5–13 words, plain English, no jargon.
  The full list is in "New in v1.5.0" in README.md.
- Every `_action_cell()` call in `gui.py` uses a button text
  that is a key in that table, so no button can be added
  without a description, and no button in the table is
  unused — the render test asserts every description is
  actually visible as a label in the window.
- All 24 buttons from v1.4.0 are still present with the
  exact same text (checked by name), and all 22 button
  handlers from v1.4.0 are still defined. No handler was
  changed; only the layout code in `OrganiserApp.__init__`
  moved, plus the new `_action_cell()` / `_section()`
  helpers.

### 17.2 Grouping and layout

- Sections present in the window: "Tidy up", "Photos",
  "Find things", "Check the PC", "Finish — apply, undo or
  clear", "Clean up safely — purge".
- Window size is 880×800 (was 780×620) so the description
  labels fit; the render test checks the window is that
  size, Apply starts disabled, and the purge days box
  still defaults to 30.
- The render test found one real gap before it was fixed:
  "Browse file…" had a description in the table but no
  label showing it in the window. Fixed by adding it to
  the tag row's description label; the render test now
  passes with all 25 descriptions visible.

### 17.3 Behaviour unchanged (headless wrappers)

On a copy of `test-data/sample` under `/tmp`:
`report_folder`, `preview_organise`, `similar_files`,
`compare_pairs`, `preview_sort` and `preview_changes` all
return exit code 0. The dry-run previews moved and deleted
nothing — the only file added was `.organiser-snapshot.json`
from the first `preview_changes` run, which is its normal
first-run behaviour. `organiser.py --version` reports 1.5.0,
as does `gui.__version__`.

## Limitations added in v1.5.0

- None in behaviour: v1.5.0 changes only the GUI layout
  and the words under the buttons. The window has not been
  visually checked by a person on a Windows PC with a
  screen — it was checked under Xvfb on this Linux machine,
  where every button and description was found in the
  rendered window. If the 880×800 window feels too tall on
  a small screen, it can be resized as usual.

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

## 18. v1.6.0 — Advanced fixer & useful tools (tested 2026-12-08, Python 3.12.3, Pillow 10.2.0)

Test scripts: `/tmp/test_v16.py` (headless, 51 checks) and
`/tmp/test_v16_gui.py` (opens the real window under Xvfb and
inspects its widgets, 57 checks). Neither is in the repo.
Both test on copies under `/tmp` — `test-data/sample` is
copied, never modified in place, and no real files are touched.
The fixture adds, on the copy only: an empty folder, a 0-byte
file, an old installer (`SetupOld.exe`, modified 2020-01-01),
a broken `.url` shortcut, a photo with a filename date of
2020-12-29 but a modified date of 2025-06-01, a file dated
1903-01-01, a file down a path over 240 characters long, and
two folders both called "Photos".

### 18.1 New commands (headless)

- `repair` (dry-run): exit 0, lists the empty folder, the
  broken shortcut and the old installer, prints `sfc /scannow`
  and says the Windows repairs are not run — and changes
  nothing on disk (file list identical before/after).
- `repair --apply`: exit 0, removes the empty folder, moves
  the broken shortcut to `_broken-shortcuts/`, moves the old
  installer to `_archive/` (file intact, not deleted), logs
  the moves to `.organiser-moves.json`; `undo --apply` then
  restores both files to where they were.
- `zerobyte`: lists the 0-byte file; `--apply` moves it to
  `_zero-byte/` and logs the move for `undo`. Nothing deleted.
- `longpaths`: lists the deep file (path over 240 characters).
  Read-only — no rename, no move.
- `dates`: lists the 2020-12-29 photo (taken date vs modified
  date) and the 1903 file. `--apply` sets the photo's modified
  date to 2020-12-29, leaves the 1903 file alone (no better
  date known), writes `.organiser-date-fixes.json`; `dates
  --restore` puts the 2025 date back.
- `dupfolders`: lists "Photos" in 2 places, with sizes.
  Read-only — nothing moved or merged.
- `manifest --export manifest.json`: exit 0, lists every file
  with size, modified date and MD5; the MD5 for `hello.txt`
  matches a freshly computed hash.
- `organiser.py --version` reports 1.6.0, as does
  `gui.__version__`. The v1.5 headless suite still passes
  except its two version assertions (now 1.6.0, as expected).

### 18.2 GUI (render check under Xvfb)

- All 32 buttons present (25 from v1.5.0 plus the 7 new
  ones), all 7 new descriptions visible as labels, and the
  new section "Advanced — fixer & useful tools" present
  alongside the six v1.5.0 sections. Window is 880×980,
  Apply still starts disabled, purge days still defaults
  to 30.
- "Windows repair commands" opens a window listing
  `sfc /scannow`, DISM and `chkdsk`, with 6 "Copy command"
  buttons and an Admin warning; clicking a Copy button
  updates the status line ("Copied: ...") and does not
  raise. Nothing is run from that window.

### 18.3 Bugs found and fixed during v1.6 testing

- Two failures in the first run of `/tmp/test_v16.py` were
  test bugs, not tool bugs: `run_cli(["--version"])` returns
  an empty string (argparse `--version` exits via
  SystemExit, which `run_cli` catches), so the version check
  now uses a real subprocess; and the "Admin for sfc" check
  read the wrong field of the `REPAIR_GUIDE` tuple (the
  "needs" text is the fourth field, not the first). Both
  fixed in the test; the tool was not changed. Final run:
  51/51 headless, 57/57 GUI.

## Limitations added in v1.6.0

- `repair` only does the safe fixes (empty folders, broken
  shortcuts, old installers to `_archive/`). It never runs
  `sfc`, DISM, `chkdsk` or the Memory Diagnostic, and never
  will — those need Admin rights, can take 10-30+ minutes,
  can ask for a reboot, and can change system files, so
  they are shown with their exact command for Neil to run
  himself, on purpose. `chkdsk C: /f` is shown with C: as
  the example drive letter — use the letter of the drive
  that has the problem.
- `longpaths` and `dupfolders` are read-only on purpose:
  renaming a too-long path can break a program that still
  expects the old name, and two folders with the same name
  can hold quite different things, so both only list what
  they find.
- `dates` fixes a date only when the photo's own taken date
  is known (EXIF or filename). A file dated before 1980
  with no EXIF or filename date is listed but left alone.
  The fix sets the modified date to noon on the taken date
  (the exact time of day is not stored in the taken date
  alone). The old dates are saved so `--restore` can put
  them back; if the log file is deleted, the old dates are
  gone with it.
- `manifest` lists files over 100 MB without an MD5 (same
  limit as snapshots) — they can be checked by size, not
  fingerprinted. The manifest itself is written after the
  folder is walked, so it is not listed inside itself.
- `zerobyte --apply` moves 0-byte files to `_zero-byte/`
  rather than deleting them, because some programs use a
  0-byte file as a placeholder — check the preview list
  before applying.
- As with v1.5.0, the window was checked under Xvfb on this
  Linux machine, not visually by a person on a Windows PC
  with a screen. The 880×980 window is taller than before;
  it can be resized as usual.

## 19. v1.7.0 — warmer, less clinical GUI (tested 2026-12-08, Python 3.12.3, Pillow 10.2.0)

Test scripts: `/tmp/test_v17.py` (headless, 68 checks) and
`/tmp/test_v17_gui.py` (opens the real window under Xvfb and
inspects its widgets, 169 checks). Neither is in the repo.
Both test on copies under `/tmp` — `test-data/sample` is
copied (symlinks preserved), never modified in place, and no
real files are touched. No organiser.py logic was changed in
this version: only colours, fonts, spacing and the header in
`gui.py`, plus the version bump and the docs.

### 19.1 Palette and contrast (headless)

- `gui.THEME` holds the whole palette in one table: warm
  cream window background `#FBF3E4`, soft-white section
  cards `#FFFDF7`, warm-brown header band `#8A4B1F` with
  cream title `#FFF6E8` and pale-peach subtitle `#F5D9B8`,
  dark warm-brown text `#3B2F2F`, muted warm-brown
  descriptions `#6B5D4F`, warm-sand buttons `#F6EAD3`, and
  a terracotta accent `#B4551F` with white text.
- Every text/background pair in the palette was checked
  against WCAG contrast and is at least 4.5:1: main text on
  cream and on soft white, descriptions on both, headings
  on soft white, header title and subtitle on the header
  band, white text on terracotta, button text on sand, and
  results/status text on their backgrounds.
- `gui.PRIMARY_BUTTONS` is exactly `{"Organise (preview)",
  "Apply"}` — only those two get the terracotta accent.
- No `"grey"` colour remains anywhere in `gui.py`.
- `organiser.py --version` and `gui.__version__` both report
  1.7.0.

### 19.2 Nothing else changed (headless)

- `BUTTON_DESCRIPTIONS` holds all 33 buttons (32 from
  v1.6.0 plus "Photo gallery") with exactly the same words
  as before — the test compares the whole table, word for
  word, against the v1.5.0/v1.6.0 text.
- All 33 button handlers are still defined on
  `OrganiserApp`, including `on_gallery`.
- On a copy of `test-data/sample`: `report_folder` reports
  14 files, `preview_organise` plans 14 moves and creates
  no `Photos/` folder, `preview_duplicates` finds 2 groups,
  `health_folder` and `preview_repair` exit 0. Nothing was
  moved or deleted.

### 19.3 Render check under Xvfb

- Header present: a warm-brown band with the title
  "File Organiser" (16pt bold, cream) and the subtitle
  "Sort your photos and files, safely — preview first,
  nothing moves until you say so." (10pt, pale peach).
- Window is 880×980, resizable, minimum size 880×800;
  root background is the warm cream.
- All 9 sections present ("Tidy up", "Photos", "Find
  things", "Check the PC", "Advanced — fixer & useful
  tools", "Finish — apply, undo or clear", "Clean up
  safely — purge", "Search", "Tag a file"), each a
  soft-white card with a warm-brown bold heading.
- All 33 buttons present, all 33 descriptions visible as
  labels (the tag-row and purge descriptions share a label
  with neighbouring text, so the test checks the words
  appear in a label rather than matching a label exactly),
  every description label in the muted warm brown at 9pt.
- "Organise (preview)" and "Apply" are terracotta with
  white text; Apply still starts disabled; purge days
  still defaults to 30; the results area is soft white.
- "Windows repair commands" still opens its window (warm
  background, 6 "Copy command" buttons) and clicking Copy
  updates the status without raising.

### 19.4 Bugs found and fixed during v1.7 testing

- Three failures in the first runs were test bugs, not tool
  bugs: `shutil.copytree` without `symlinks=True` turned
  the sample's symlink into a real copy of `notes.txt`,
  adding a file and a third duplicate group; the
  duplicates check looked for "2 group" where the output
  says "2 duplicate group(s)"; and the description check
  required a label to equal the description exactly, where
  the tag-row and purge descriptions share a label with
  other text. All three fixed in the tests; the tool was
  not changed. Final runs: 68/68 headless, 169/169 GUI.
- The older suites were re-run for regression: v1.5
  passes 83/85 and v1.6 passes 48/51, the only failures
  being their version assertions expecting 1.5.0 / 1.6.0
  (now 1.7.0, as expected) — not regressions.

### 19.5 Photo gallery (hover to enlarge)

Test scripts: `/tmp/test_v17_gallery.py` (headless, 23 checks)
and `/tmp/test_v17_gallery_gui.py` (opens the real window
under Xvfb, 16 checks). Neither is in the repo. Both create
their own sample folders under `/tmp` with real Pillow-made
photos, never modify `test-data/sample` in place, and touch
no real files. The gallery reuses the existing
`make_thumbnail()` and `image_details()` helpers and the
existing `CompareWindow` — no compare logic was duplicated.

Headless (`/tmp/test_v17_gallery.py`, 23 checks, all PASS):

- `list_gallery_photos()` on a folder with 3 real photos, a
  broken `.jpg`, a `.txt`, a hidden `.jpg` and a photo in a
  subfolder returns exactly the 4 top-level photos, sorted
  by name — the text file, hidden file and nested photo are
  not listed; a missing folder returns `[]`.
- `gallery_items()` marks the real photos readable with
  dimensions (e.g. `200x150`) and the broken `.jpg`
  unreadable with dimensions `None`.
- `gallery` on the command line exits 0, lists "4 photo(s)",
  and moves/deletes nothing (file list identical before and
  after); a missing folder exits 2.
- `gui.gallery_photos()` / `gallery_count()` / `gallery_details()`
  agree with the organiser functions headless, and
  `make_thumbnail()` returns `None` headless instead of
  crashing.
- `GalleryWindow.show_hover_preview()` called with no Tk root
  returns at once without raising (headless-safe), and
  `hide_hover_preview()` is likewise safe.
- Constants: thumbnails 120px, hover preview 400px, batch 24.
  "Photo gallery" is in `BUTTON_DESCRIPTIONS` with its plain
  description, and both versions still report 1.7.0.

Render check under Xvfb (`/tmp/test_v17_gallery_gui.py`,
16 checks, all PASS):

- "Photo gallery" button is in the main window (33 buttons
  total, 32 from v1.6.0 plus the gallery); Apply still
  starts disabled.
- Opening the gallery on a folder with 30 real photos plus
  a broken one reports "31 photo(s)", opens one gallery
  window, and the first batch of thumbnails is visible at
  once; after the `after()` batches run, all 31 filenames
  are in the grid (lazy loading works, no freeze).
- Simulating `<Enter>` on a thumbnail opens exactly one
  floating preview window with an enlarged image and a
  "Size:" details line; `<Leave>` closes it, and the grid
  does not reflow (the preview is a separate floating
  window, not a resized cell).
- Clicking a thumbnail opens one details window showing
  name/size/dimensions and a "Compare this photo" button.

Regression: the v1.6 GUI suite now reports 56/57 — its one
failure is only its count expecting 32 buttons, now 33 with
the gallery (expected, not a regression). The v1.5 headless
suite passes 83/85 and v1.6 headless 48/51, the only
failures being their version assertions expecting 1.5.0 /
1.6.0 (now 1.7.0). The v1.7 restyle suite still passes
68/68 headless.

## 20. v1.7.0 — Google Drive Photos link (tested 2026-12-08, Python 3.12.3, Pillow 10.2.0)

Test scripts: `/tmp/test_v17_drive_photos.py` (headless, 26
checks) and `/tmp/test_v17_drive_photos_gui.py` (opens the
real window under Xvfb, 12 checks). Neither is in the repo.
Both use their own settings file under `/tmp` (via
`--config` / the organiser helpers) and their own sample
folders with Pillow-made photos — no real files touched,
no browser actually opened (the open call is stubbed in
the headless tests), and no Google account, token or
password is involved anywhere.

### 20.1 CLI + link storage (headless)

- `drive-photos --show` with no link: exit 0, prints "No
  local Google Drive photos folder linked yet", the
  `--link` and `--open` hints, and both URLs
  (https://photos.google.com, https://drive.google.com).
- `drive-photos --link <folder>` on a folder with 3 photos:
  exit 0, prints "Linked Google Drive photos folder: ...",
  and `--show` afterwards reports the folder with
  "3 photo(s)".
- `drive-photos --link <not-a-folder>`: exit 2, prints an
  error, and writes nothing to the settings file.
- `drive-photos --link <folder>` on a folder that was
  deleted afterwards: `--show` reports it as "not found on
  this computer" and asks to link it again.
- Saving the link keeps the other keys in the settings
  file: a file with `{"last_folder": "/tmp/x"}` still has
  `last_folder` after the link is saved, and vice versa —
  `gui.save_last_folder()` now preserves the Drive link
  instead of overwriting the file (bug found by this
  feature's tests; fixed in `gui.py`).
- `open_drive_photos_links()` with a stub opener is called
  with exactly the two URLs, in order, and returns the
  stub's results; the real `webbrowser.open` is never
  called by the tests.
- `drive_photos_status()` on the linked folder agrees with
  `gallery_items()` on the same folder (same photo count),
  so the gallery/viewer reuse is real, not just claimed.
- `drive-photos` moves/deletes nothing: file list identical
  before and after every command above; `organiser.py
  --version` still reports 1.7.0.

### 20.2 GUI (render check under Xvfb)

- "Google Drive Photos" button is in the Photos section
  of the main window, with its plain description
  ("Open your Google Photos online, or link a local Drive
  folder.") visible as a label; total button count is now
  35 (32 from v1.6.0 plus Photo gallery, Photo viewer and
  Google Drive Photos). Apply still starts disabled.
- `open_drive_photos_window()` opens a window titled
  "Google Drive Photos" with the plain-English note that
  it does not download or sync from Google by itself, and
  four buttons: "Open Google Photos in browser",
  "Open Google Drive in browser", "Link a local Drive
  folder…" and "View linked photos", plus both URLs shown.
- With a folder linked, `on_drive_photos` opens the Photo
  gallery on that folder (gallery window title names the
  folder) instead of the dialog window.
- Clicking "Link a local Drive folder…" is covered
  headless by the save/load helpers (the filedialog itself
  needs a person to pick a folder, so it was not clicked
  in the automated test).

### 20.3 Merge note — counts in the older v1.7 suites

v1.7.0 was built by several agents at once (restyle,
Photo viewer, thumbnail gallery, this feature), all
editing the same files. The restyle suite
(`/tmp/test_v17.py`, `/tmp/test_v17_gui.py`) and the
gallery suite hard-code 33 buttons / 33 descriptions
(32 + Photo gallery). With "Photo viewer" and
"Google Drive Photos" added, those suites now fail only
on their count assertions (34/35 instead of 33) — the
words, handlers and colours they check still pass. Their
expected counts need updating to 35 at merge time; that
is a test-count update, not a tool regression. The same
applies to the README/TESTS counts quoted in §19
("33 buttons") — superseded by the 35 above.

## Limitations added in v1.7.0

- v1.7.0 changes only the GUI's look (colours, fonts,
  spacing, header). Tkinter cannot draw truly rounded
  buttons, so the softer feel comes from flat buttons with
  generous padding rather than rounded corners. The exact
  shades may render slightly differently on Windows
  (system font, display scaling) than under Xvfb here.
- As with v1.5.0/v1.6.0, the window was checked under Xvfb
  on this Linux machine, not visually by a person on a
  Windows PC with a screen.
- Photo gallery: thumbnails need Pillow — without it the
  grid shows "(no preview)" placeholders. HEIC photos need
  Pillow (or a system HEIC codec) for a thumbnail. The
  gallery is top level only, not recursive, and shows one
  folder at a time. Hover preview position is clamped to
  the screen, but on a multi-monitor Windows setup the
  preview may appear on the primary monitor's edge rather
  than beside the cursor — it still closes on Leave.

## 21. v1.7.0 — Photo viewer (tested 2026-12-08, Python 3.12.3, Pillow 10.2.0)

Test scripts: `/tmp/test_v17_viewer.py` (headless, 40 checks) and
`/tmp/test_v17_viewer_gui.py` (opens the real window under Xvfb
and inspects its widgets, 26 checks). Neither is in the repo.
Both test on copies under `/tmp` — `test-data/sample` is
copied (symlinks preserved), never modified in place, and no
real files are touched. The headless fixture also builds three
synthetic JPEGs (via Pillow, different colours) with the same
modified time, to make a 3-photo same-time burst group.

### 21.1 New command + viewer pairs (headless)

- `organiser.py --version` and `gui.__version__` both report
  1.7.0.
- `build_viewer_pairs(folder, "compare")` on a copy of
  `test-data/sample` returns 3 pairs, in order: 1 similar
  (swan + swan-copy, both dating to 2020-12-29) and 2 exact
  duplicates (hello.txt / hello-copy.txt, swan /
  swan-copy.jpg) — the same pairs `compare` shows, in the
  same order. A 3-photo burst group expands into 2 sliding
  pairs (a,b), (b,c) sharing the middle photo.
- `build_viewer_pairs(folder, "browse")` on the same copy
  returns 3 pairs covering all 5 photos once, in name order;
  the odd last photo (undated.jpg) is a pair with
  `right=None`. A bad mode raises `ValueError`.
- `viewer <folder>` (list mode) exits 0, lists every pair
  with name, size, taken date, dimensions and modified date,
  and moves nothing (file list identical before/after).
  `viewer --mode browse` lists 3 pairs. `viewer --keep X
  --move Y` without `--apply` prints "Dry-run only" and
  moves nothing.
- `viewer --keep swan-copy.jpg --move 2020-12-29-swan.jpg
  --holding _duplicates --apply` exits 0: the kept file
  stays, the other moves to `_duplicates/` byte-identical
  (MD5 checked), the undo log is written, and `undo --apply`
  puts it back. Nothing was deleted.
- `viewer --mode browse --keep exif-photo.jpg --move
  IMG_20201227_grogu.jpg --apply` moves the loser to
  `_similar/`; a tag put on the loser beforehand is found
  by `tag find` at its new `_similar/` path (tags follow the
  move), and `undo --apply` restores it.
- `gui.viewer_pairs()` / `gui.viewer_keep()` wrappers do the
  same through `run_cli`.
- Regression: `compare` still lists 3 groups, `gallery`
  still exits 0, and the older suites re-run as before —
  v1.5 passes 83/85 and v1.6 passes 48/51, the only failures
  being their version assertions expecting 1.5.0 / 1.6.0
  (now 1.7.0, as expected). The v1.7 restyle suites now
  report 67/68 headless and 176/177 GUI: the single failure
  in each is the "33 buttons" count — the window now has 35
  buttons (Photo viewer and Google Drive Photos were added
  after those tests were written), and all 33 original
  buttons and descriptions are still present and unchanged.
  That is a test-count lag from parallel v1.7.0 work, not a
  regression.

### 21.2 GUI (render check under Xvfb)

- Exactly one "Photo viewer" button in the main window, with
  its description ("Step through photos two at a time, keep
  the better one.") visible as a label. It sits in the Photos
  section at row 1, column 1, in a different cell from
  "Google Drive Photos" (row 1, column 0). Apply still starts
  disabled.
- Pressing it on a 3-photo burst folder opens a
  "Photo viewer — step through two at a time" window,
  900×680, titled "Pair 1 of 2", with two mode radio buttons
  ("Similar & duplicate pairs", "Browse all photos in
  folder") and all six buttons: "← Previous pair",
  "Next pair →", "Keep left", "Keep right", "Skip pair",
  "Close". Both sides show a real thumbnail (Pillow present),
  not a placeholder.
- "Next pair →" moves to "Pair 2 of 2"; "← Previous pair"
  goes back to "Pair 1 of 2".
- "Keep left" on pair 1 keeps a.jpg where it is and moves
  b.jpg to `_similar/`, intact (size > 0), with the move in
  `.organiser-moves.json`.
- Switching the mode radio to "Browse all photos in folder"
  rebuilds the pair list without closing the window (title
  then shows browse mode; with one photo already moved away,
  2 photos remain as "Pair 1 of 1").
- Opening the viewer on an empty folder opens no window and
  reports no pairs.

### 21.3 Bugs found and fixed during v1.7 viewer testing

- Three failures in the first headless run were test bugs,
  not tool bugs: the sample copy has 3 compare pairs, not 2
  (swan + swan-copy are both a similar pair and a duplicate
  pair, as `compare` also shows); the keep test expected the
  loser in `_duplicates/` without passing `--holding`
  (default holding is `_similar/` unless `--source
  duplicates`); and the tag check used the default tags
  file in the working directory instead of the folder's
  `.organiser-tags.json`, while the browse-pair count check
  re-used a folder already changed by an earlier keep. All
  four fixed in the test; the tool was not changed. Final
  runs: 40/40 headless, 26/26 GUI.
- One failure in the first GUI run was also a test bug:
  `grid_info()` on the button itself is empty because
  `_action_cell` grids a cell Frame and packs the button
  inside it — the cell check now reads the parent frame.
  Final run: 26/26.

### 21.4 Limitations (Photo viewer)

- Compare mode follows `compare` exactly: a pair can be any
  exact-duplicate file type, not only photos, and the same
  two photos can appear once as a similar pair and again as
  a duplicate pair. The viewer never hides that — it shows
  both, with the kind in the title.
- HEIC photos need Pillow (or a system HEIC codec) to show
  a thumbnail; without one the side shows "(preview
  unavailable — no Pillow / display)" and the photo can
  still be compared by its details.
- Browse mode is top level only, not recursive, and shows
  one folder at a time; use `organise` first if the photos
  are scattered across subfolders.
- After a Keep, "← Previous pair" cannot go back to a pair
  whose file was moved away — it skips forward again to the
  next pair still in place, which may be "No more pairs to
  view." if that was the last one.
- As with v1.5.0/v1.6.0, the window was checked under Xvfb
  on this Linux machine, not visually by a person on a
  Windows PC with a screen.

## 21. v1.7.0 — optimisation / development pass (tested 2026-12-08, Python 3.12.3, Pillow 10.2.0)

Test script: `/tmp/test_v17_opt.py` (not in the repo — it
creates its own folders under `/tmp/opt-test`, which are
removed at the start of each run). **50 checks, all PASS.**
It also re-checks the sample folder (`test-data/sample`,
never modified): report still 14 files / 2 duplicate
groups / 3 similar groups, duplicates still 2 groups,
organise still plans 14 moves. No organiser.py logic
outside this section was changed except the version
(which stays 1.7.0) — gui.py was not touched at all.

### 21.1 One scan, partial hashing, cached photo data

- `scan_files()` returns the same file set, sizes and
  mtimes as `walk_files()` + `stat()` on the sample.
- Duplicates on a folder with eight 5 MB same-size files
  that differ after 64 KB plus one identical 5 MB pair:
  exactly 1 group (the identical pair), matching a
  full-MD5 reference grouping, in under 2 s.
- `report` / `health` / `duplicates` / `empty` /
  `similar` / `longpaths` / `dupfolders` / `zerobyte` /
  `changes` all still exit 0 on the sample and on a
  1,982-file bench folder, with the same counts as
  before the pass (report: 14 files on the sample,
  1,982 on the bench; duplicates: 2 groups / 13 groups).
  Bench timings (min of 3 subprocess runs, after):
  report 0.69s (was 0.76s), health 0.43s (was 0.52s),
  duplicates 0.30s, empty 0.23s, similar 0.27s,
  longpaths 0.17s, dupfolders 0.27s, zerobyte 0.17s,
  changes 0.33s. The remaining time is mostly Python
  starting up; the algorithmic wins below are bigger
  than the wall-clock change on tiny files.
- `photo_date()` is cached: the cache reports hits on a
  second call for the same file, and a missing file
  still raises OSError (image_details relies on it).

### 21.2 Empty folders, snapshot reuse, apply_moves fix

- `find_empty_dirs()` on a tree with 121 outermost empty
  folders (60 chains, 60 single folders, one empty
  subfolder under a folder with a file) returns exactly
  the brute-force reference list, in about 0.11s warm.
- Snapshot reuse: a snapshot built with
  `reuse=<old snapshot>` is identical to a fresh one;
  changing one file re-hashes only that file; on the
  50 MB duplicate folder above, the reuse run is faster
  than a full re-hash and returns identical hashes.
- `apply_moves()`: moving a file onto an identical copy
  is now skipped (1 skipped, 0 moved, source still
  there) — before this fix the check was dead code and
  a `(1)` copy was created instead. Moving onto a
  different file still creates the `(1)` suffix and
  leaves the old destination untouched.

### 21.3 Developed functions

- Report: `build_report_data()` includes a `summary`
  string ("14 files, 972 B, 5 photos (2 undated), 1
  videos, 2 duplicate groups (45 B in extra copies), 3
  similar-photo groups (4 files), 0 empty folders" on
  the sample), printed as the `Summary:` line.
- Similar: a burst of three photos 1 s apart with sizes
  100 KB / 105 KB / 500 KB now yields one same-time
  group (the 100 KB + 105 KB pair); the old code dropped
  the whole burst because the sizes spanned over 20%.
- Long paths: a file down a 12-folder deep path is
  found, with a suggested name keeping its `.txt`
  extension and a suggested path of 240 characters or
  fewer (the folders are trimmed too — shortening the
  filename alone left it at 358 characters, which is
  what the first version of the suggestion did; fixed
  in the test run). A banned `<` in a name is suggested
  as `_`.
- Duplicate folders: two "Photos" folders sharing only
  `a.txt` report `shared_filenames: ["a.txt"]`,
  `shared_filename_count: 1`, and
  `same_size_and_count: False` (their totals differ).
- Wrong dates: a photo whose Takeout sidecar says
  2019-01-01 is reported with source `takeout-json`
  and taken `2019-01-01`; a file with a modified date
  3 days in the future is flagged; a filename-dated
  photo is still flagged as before.
- Health: `build_health_data()` biggest folders carry
  `share_percent`, summing to ~100% on the sample, and
  totals are unchanged (14 files).
- Content search: `content --text hello` on the sample
  still finds 4 matches; `large --min-size 10` prints
  the new "By file type" breakdown.
- Version: `organiser.py --version` still reports
  1.7.0; `gui.py` imports cleanly and reports 1.7.0.

## Limitations added in v1.7.0 (optimisation pass)

- The speed gains are algorithmic (one walk, partial
  hashing, cached EXIF, snapshot hash reuse) rather
  than a rewrite: on a folder of a few hundred small
  files the wall-clock change is small (about 10% on
  report/health), because Python startup dominates.
  The gains grow with folder size and file size — most
  of all on large same-size files (duplicates), deep
  empty trees (empty/dupfolders) and second `changes`
  runs (snapshot reuse).
- `scan_files()` keeps the whole file list in memory
  (path + size + mtime per file). On a folder with
  hundreds of thousands of files that is a few tens of
  MB; the old per-command walks used less memory at any
  one moment but did the work several times over.
- The photo-date / brightness / dimensions caches live
  for the life of one process only (one CLI run) and are
  keyed by (path, size, mtime), so a file changed
  between runs is never served a stale date.
- `longpaths` suggestions are only suggestions: trimming
  folder names to fit 240 characters can break a program
  that expects the old folder name, so nothing is ever
  renamed by the tool.
