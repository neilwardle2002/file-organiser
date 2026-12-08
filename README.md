# file-organiser

A single multi-purpose command-line tool, written in Python with
only the standard library, that can:

1. **Organise photos by taken date** — EXIF `DateTimeOriginal`,
   else a date in the filename (`YYYY-MM-DD`, `YYYYMMDD`, …),
   else the file's modified date — into `Photos/YYYY/MM/` folders.
   Videos are organised the same way, into `Videos/YYYY/MM/`,
   and a Live Photo's `.mov` travels with its still photo.
2. **Organise other files by type** — into `Documents/`, `Images/`,
   `Videos/`, `Audio/`, `Archives/` and `Other/` folders.
3. **Sort a Downloads-style folder in one go** (`sort`) — Music,
   Games, Films, Work Files for Luceco (EV docs), Learning
   (Tai Chi and Qigong), Books, Apps/Installers, Pictures,
   falling back to the type folders above.
4. **Find exact duplicates** by MD5 hash, and move extra copies
   to a `_duplicates/` folder (never delete them).
5. **Find similar photos** (`similar`) — same-time bursts,
   dark, blank/uniform and tiny (thumbnail-sized) shots.
   Heuristic only, preview first; flagged files go to
   `_similar/`, never deleted.
6. **Search files** by name substring, extension, size and
   modified-date range, and by text inside them (`search
   --contains`, or `content`).
7. **Tag files** with a simple JSON tags store, and find files by tag.
   Tags now follow a file when it moves.
8. **Bulk rename** (`rename`) — strip ` (1)`, ` (2)`, ` - Copy`
   suffixes, or replace text in filenames. Preview first.
9. **List empty folders** (`empty`) and **large files / old
   installers** (`large`). Empty folders are only removed with
   an explicit `--apply --remove-empty`, after being verified
   empty by file count.
10. **Undo** (`undo`) — every applied move is logged to
    `.organiser-moves.json` in the folder, and `undo` moves
    files back to where they were.
11. **Report a summary** — total files and size, largest files,
    undated photos, duplicate groups, similar-photo groups,
    empty folders, large files and old installers, plus what is
    sitting in quarantine (`_similar/` / `_duplicates/`) and how
    much of it is old enough to purge. Export it
    with `report --export report.json`.
12. **Compare images side by side** (`compare`) — see two similar
    or duplicate photos next to each other, with name, size, date
    taken/modified and dimensions under each, and keep one; the
    other moves to `_similar/` (similar) or `_duplicates/`
    (exact duplicates), never deleted.
13. **Purge old quarantined files** (`purge`) — files in
    `_similar/` and `_duplicates/` older than a chosen number of
    days (default 30) can be permanently deleted, preview first,
    only with `--apply` and a confirmation in the GUI. This is
    the tool's only permanent deletion, and it never runs on a
    timer or in the background.
14. **Google Photos Takeout helper** (`takeout`) — sorts a
    Takeout export back into `Photos/YYYY/MM/` (videos into
    `Videos/YYYY/MM/`), using the Takeout JSON sidecars for the
    real taken date where present, falling back to EXIF /
    filename / modified date as `organise` does. Handles
    `-edited` and `(1)` suffixed files. Preview first.
15. **"What's changed" report** (`changes`) — compares a folder
    against a saved snapshot (`.organiser-snapshot.json` in the
    folder) and reports new, moved and deleted files, big new
    files, new duplicate groups and the total size change.
    First run creates the snapshot. Also shown in `report`.
16. **Schedule a weekly preview** (`schedule`) — creates a
    weekly scheduled task (schtasks on Windows, a cron entry on
    Linux/mac) that runs a `report` and saves it to a file.
    Preview/report only — it never moves or deletes anything.
17. **PC health check** (`health`) — disk space per drive
    (PASS/WARN/FAIL: WARN below 15% free or below 15 GB, FAIL
    below 10% free or below 10 GB), biggest folders, largest
    files, old installers, empty folders, totals and uptime.
    Read-only — it points at the Windows checks to run
    yourself (CrystalDiskInfo for SMART, `sfc /scannow`, DISM,
    Windows Memory Diagnostic) and never runs them, and it
    does not read SMART itself. Export it with
    `health --export health.json`.
18. **Broken shortcuts** (`shortcuts`) — finds Windows `.lnk`
    and `.url` shortcuts whose target no longer exists.
    Preview first; `--apply` moves only the broken ones to a
    `_broken-shortcuts/` folder (never deleted, logged for
    `undo`). Shortcuts whose target cannot be read are listed
    as "unknown target", not moved; web `.url` links are
    listed, not moved.

## What's new in v1.4.0

Items 17 and 18 above are new in v1.4.0. The GUI has a
"Health check" button and a "Broken shortcuts" button.
See "New in v1.4.0" near the end of this file for the details
and the limitations.

## What's new in v1.3.0

Items 14, 15 and 16 above are new in v1.3.0. The GUI has a
"Takeout (preview)" button, a "What's changed" button and a
"Schedule" button. See "New in v1.3.0" near the end of this
file for the details and the limitations.

## What's new in v1.2.0

Items 12 and 13 above are new in v1.2.0. The GUI has a
"Compare side-by-side" button and a "Purge (preview)" button
with a configurable number of days. See "New in v1.2.0" near
the end of this file for the details and the limitations.

## What's new in v1.1.0

All of the above items 1 (videos / Live Photos), 3, 5, 6
(content search), 7 (tags follow moves), 8, 9, 10 and 11
(export) are new in v1.1.0. The GUI also remembers the last
folder used and has buttons for Similar, Empty folders, Large
files, Sort Downloads, Rename, Content search, Export report
and Undo. See "New in v1.1.0" near the end of this file for
the details and the limitations (similar-photo detection is
a heuristic, not an exact test).

## Safety first

- **Dry-run is the default.** `organise`, `duplicates`, `similar`,
  `sort`, `rename`, `compare`, `takeout` and `purge` only show what they
  *would* do. Nothing is moved or deleted unless you add `--apply`.
  `changes` never moves or deletes anything at all — its first run
  only writes the snapshot file. `schedule` never moves or deletes
  anything either: the scheduled job only runs `report` and saves
  it to a file, and it is never installed without you asking
  (`--script-only` only writes the script and prints the command).
- **Files are never deleted — except by `purge`.** Duplicate extras
  are moved to `_duplicates/`, similar-photo extras to `_similar/`,
  broken shortcuts to `_broken-shortcuts/`,
  where you can check them and restore them with `undo`. Only
  `purge` permanently deletes anything, and only files inside
  those two holding folders that are older than the days you set
  (default 30, counted from when the file was moved into
  quarantine, else its modified date), only with `--apply`, and
  only after a preview — in the GUI it also asks for confirmation.
  There is no timer, no background deletion, and `purge` never
  touches anything outside `_similar/` and `_duplicates/`.
  Purged files are recorded in `.organiser-purged.json`, and
  their undo-log entries are removed so `undo` cannot try to
  restore a deleted file. The only other removal is
  `empty --apply --remove-empty`, which removes only folders
  verified to contain 0 files, and only when you ask for it
  explicitly.
- **Every applied move is logged** to `.organiser-moves.json`
  in the folder, so `undo` can move files back.
- **Hidden files are skipped by default** (use `--include-hidden`
  to include them).
- **Symlinks are never followed.** Symlinked files and folders
  are skipped.
- If a destination file already exists, the moved file is renamed
  with a `(1)`, `(2)`, … suffix instead of overwriting it. If the
  destination is an identical copy (same MD5), the move is skipped.

## Install / run

Requires Python 3.9 or later. No installation is needed.

```bash
python3 organiser.py --help
python3 organiser.py organise --help
```

Pillow is **optional**. If it is installed, EXIF dates are read
with Pillow; if not, a small built-in JPEG EXIF reader is used
instead, and photos without EXIF fall back to the filename date
and then the modified date. To install Pillow:

```bash
pip install -r requirements.txt   # Pillow only, optional
```

## GUI (desktop window)

There is also a simple desktop version, `gui.py`, using Tkinter
only — Tkinter comes with Python, so there are no extra
dependencies to install.

```bash
python3 gui.py
```

The window is titled "File Organiser" and has:

- **Folder + Browse…** — pick the folder to work on.
- **Search** — type part of a filename in "Name contains" and/or
  an extension (e.g. `.jpg`), then press **Search**. Results
  appear in the preview/results area.
- **Tag a file** — pick a file with "Browse file…", type one or
  more tags, then **Add tag**; or type a tag and press **Find tag**
  to list files with that tag. Tags are stored in
  `.organiser-tags.json` inside the chosen folder.
- **Organise (preview)** — shows what would move, exactly as
  `organise` on the command line. Nothing moves yet. Videos go
  to `Videos/YYYY/MM/`; a Live Photo's `.mov` follows its still.
- **Duplicates** — shows the exact-duplicate groups and how much
  space the extra copies use. Nothing moves yet.
- **Sort Downloads** — previews sorting a Downloads-style folder
  into Music / Games / Films / Work Files / Learning / Books /
  Installers. Nothing moves yet.
- **Similar** — previews similar / dark / blank photos. Nothing
  moves yet; Apply moves flagged files to `_similar/`.
- **Empty folders** — lists folders with 0 files. Apply (with a
  confirmation) removes only those verified-empty folders.
- **Large files** — lists the largest files and old installers.
- **Rename (preview)** — previews stripping ` (1)` / ` - Copy`
  suffixes from filenames.
- **Content search** — type the text in "Name contains" and
  press Content search to find files containing it.
- **Export report** — asks where to save the report (JSON).
- **Undo (preview)** — previews moving files back to where
  they were, from `.organiser-moves.json`. Apply reverses them.
- **Compare side-by-side** — opens a window showing the first
  comparable pair: the two images next to each other, with
  name, size, date and dimensions under each, and "Keep left" /
  "Keep right" buttons. The kept file stays where it is; the
  other moves to `_similar/` or `_duplicates/`. Nothing is
  deleted. Needs a display; without one, use `compare` on the
  command line. Thumbnails need Pillow — without it, the window
  still shows the filenames and details.
- **Purge (preview)** — type the number of days (default 30) and
  preview the files in `_similar/` and `_duplicates/` older than
  that. Press Apply and confirm to permanently delete them.
- **Report** — shows the folder summary, including what is in
  quarantine and how much of it is older than 30 days, and what
  has changed since the last snapshot (see `changes`).
- **Takeout (preview)** — previews sorting a Google Photos
  Takeout export into `Photos/YYYY/MM/` using the JSON sidecars
  for the taken dates. Nothing moves yet; Apply sorts the export.
  The sidecars and `archive_browser.html` stay where they are.
- **What's changed** — reports new, moved and deleted files, big
  new files, new duplicate groups and the size change since the
  folder's last snapshot. The first press creates the snapshot;
  later presses diff against it. Nothing moves.
- **Schedule** — shows the current weekly preview schedule and
  creates a ready-made script (`.bat` on Windows, `.sh` on
  Linux/mac) that runs a weekly `report` and saves it to a file,
  plus the schtasks / cron command to install it. Preview/report
  only — nothing is installed until you run the command shown.
- **Health check** — read-only report: disk space on every drive
  (C:, D:, E:, … on Windows) with a PASS / WARN / FAIL per drive,
  biggest folders, largest files, old installers, empty folders
  and uptime, plus the Windows checks to run yourself
  (CrystalDiskInfo for SMART, `sfc /scannow`, DISM, Windows
  Memory Diagnostic). It never runs any of those checks itself.
  Use "Export report" for `report`; for health, run
  `health <folder> --export health.json` on the command line.
- **Broken shortcuts** — lists `.lnk` / `.url` shortcuts whose
  target is gone, with the target shown. Press Apply (after a
  confirmation) to move only the broken ones to
  `_broken-shortcuts/`; shortcuts with an unknown target and web
  links are listed, not moved. Nothing is deleted.
- **Apply** — only enabled after an Organise, Duplicates, Sort,
  Similar, Empty folders, Rename, Undo or Purge preview, and only
  applies that previewed action. It asks "are you sure?" first.
  Duplicates are moved to `_duplicates/`; files are never deleted,
  except by Purge (see above).
- **Clear** — empties the results area and disarms Apply.
- The GUI remembers the last folder used (saved in
  `~/.file-organiser.json`) and re-opens on it next time.
- A **status bar** at the bottom says what just happened.

The GUI does not duplicate any of the tool's logic: every button
calls the same functions in `organiser.py` and shows exactly the
output the command-line tool would show. If a preview looks
wrong, just close the window — nothing has moved.

On a computer with no display (e.g. a server over SSH), the
window cannot open; use the command-line tool instead.

## Download the Windows .exe

You do not need Python installed to run the Windows version —
the `.exe` files are built with PyInstaller and include
everything they need.

- **Released version (recommended):** go to the repository's
  **Releases** page and download `FileOrganiser.exe` (the GUI),
  `organiser.exe` (the command-line tool) and/or
  `sync_bridge.exe` (the sync bridge — see "Sync with Muse"
  below) from the latest release. Double-click
  `FileOrganiser.exe` to open the window; run `organiser.exe`
  or `sync_bridge.exe` from a terminal for the command-line
  tools.
- **Development build:** on the repository's **Actions** tab,
  open the latest "Build Windows exe" run and download the
  `FileOrganiser-windows` artifact. It contains the same three
  `.exe` files, built from the latest code on `main`, and is
  kept for 30 days.

The `.exe` files are built automatically by GitHub Actions
(see `.github/workflows/build-exe.yml`) on every push to
`main`, every pull request to `main`, and every tag matching
`v*`.

### Making a release build

To make a new release with the `.exe` files attached:

```bash
git tag v1.0.0
git push origin v1.0.0
```

Pushing the tag starts the workflow, which builds both `.exe`
files and attaches them to the GitHub Release for that tag.
Use a new tag each time, e.g. `v1.0.1`, `v1.1.0`.

Windows may show a SmartScreen warning the first time you run
an `.exe` downloaded from the internet — that is normal for a
newly built, unsigned program. Click "More info" then "Run
anyway" if you trust the download (it came from your own
repository's Releases page).

## Sync with Muse

Muse runs in the cloud and **cannot reach your PC directly** —
there is no Muse program sitting on your computer, and your PC
does not expose its files to the internet. So the PC pushes
information *out* instead, and that is what `sync_bridge.py`
(`sync_bridge.exe` on Windows) does. It lets Muse help organise
your Desktop or Downloads without Muse ever touching the PC.

**The flow, in plain language:**

1. **Snapshot — on your PC.** Run the sync bridge on the folder
   you want tidied. This writes a `manifest.json` — a list of
   the files (name, size, modified date, type, photo date, MD5
   hash) — plus a human-readable `summary.txt`, into a sync
   folder of your choice:

   ```bash
   # Windows (Command Prompt / PowerShell)
   sync_bridge.exe snapshot "C:\Users\Neil\Desktop" --out "C:\Users\Neil\Desktop-sync"

   # Or with Python
   python3 sync_bridge.py snapshot ~/Desktop --out ~/Desktop-sync
   ```

   **No file contents leave your PC at this step.** The
   manifest is a description of the files, not the files
   themselves. Only if you add `--include-contents` are small
   files (under 25 MB) copied into `sync-folder/files/` so
   Muse can look inside a specific file — and even then, only
   files you put in that sync folder.

2. **Share the sync folder.** Put the sync folder in Google
   Drive (or push it to a private GitHub repo) and tell Muse
   where it is. Muse reads `manifest.json` and `summary.txt`
   and sends back a `plan.json` — a list of proposed moves,
   using the same rules as `organise` (photos by taken date
   into `Photos/YYYY/MM/`, other files by type).

   You can also make a plan yourself, on the PC, without Muse:

   ```bash
   sync_bridge.exe plan --manifest "C:\Users\Neil\Desktop-sync\manifest.json" --out "C:\Users\Neil\Desktop-sync\plan.json"
   ```

3. **Apply — on your PC.** Save Muse's `plan.json` into the
   sync folder, then run apply. **Dry-run is the default**: it
   prints every move first and moves nothing.

   ```bash
   # Preview only (dry-run)
   sync_bridge.exe apply --plan "C:\Users\Neil\Desktop-sync\plan.json" --root "C:\Users\Neil\Desktop"

   # Actually move the files, after checking the preview
   sync_bridge.exe apply --plan "C:\Users\Neil\Desktop-sync\plan.json" --root "C:\Users\Neil\Desktop" --apply
   ```

**Safety, same as the rest of the tool:**

- Nothing moves without `--apply`, and **nothing is ever
  deleted**.
- Before moving a file, apply re-checks it against the
  manifest: if its size or MD5 hash changed since the snapshot
  (because you edited or replaced it), that move is skipped.
- If a destination file already exists, the moved file is
  renamed with a `(1)`, `(2)`, … suffix instead of overwriting
  it; if the destination is an identical copy, the move is
  skipped.
- Every apply writes `applied.json` (next to the plan) logging
  what moved and what was skipped.
- The sync folder must not be inside the folder being
  snapshotted — the tool refuses that, so a manifest never
  ends up listed as a file to organise.

## Examples

All examples use a test folder. Try them on a **copy** of your
files first.

### Organise — preview, then apply

```bash
# Preview what would move (dry-run, the default)
python3 organiser.py organise ~/Pictures

# Only photos, preview
python3 organiser.py organise ~/Pictures --mode photos

# Actually move the files
python3 organiser.py organise ~/Pictures --apply
```

A photo called `2015-10-13 10.44.02.jpg` goes to
`Photos/2015/10/2015-10-13 10.44.02.jpg`.
A file called `report.pdf` goes to `Documents/report.pdf`.

### Duplicates — preview, then move extras

```bash
# Report duplicate groups and how much space the extras use
python3 organiser.py duplicates ~/Pictures

# Move extra copies to ~/Pictures/_duplicates/ (keeps the
# earliest-modified copy of each group)
python3 organiser.py duplicates ~/Pictures --apply

# Ignore files smaller than 1 KB
python3 organiser.py duplicates ~/Pictures --min-size 1KB
```

### Search

```bash
# By name
python3 organiser.py search ~/Pictures --name swan

# By extension
python3 organiser.py search ~/Pictures --ext .jpg

# By size
python3 organiser.py search ~/Pictures --min-size 1MB --max-size 10MB

# By modified date
python3 organiser.py search ~/Pictures --after 2020-01-01 --before 2020-12-31

# Combine them, show at most 20 results
python3 organiser.py search ~/Pictures --name IMG --ext .jpg --limit 20
```

### Tag

Tags are stored in `.organiser-tags.json` in the current folder
(use `--tags-file` to put the store somewhere else).

```bash
# Tag a file (tags are lower-cased)
python3 organiser.py tag add ~/Pictures/Photos/2020/12/swan.jpg lake shrewsbury

# Remove a tag
python3 organiser.py tag remove ~/Pictures/Photos/2020/12/swan.jpg shrewsbury

# List all tags, or the tags for one file
python3 organiser.py tag list
python3 organiser.py tag list --file ~/Pictures/Photos/2020/12/swan.jpg

# Find files with a tag
python3 organiser.py tag find lake
```

### Report

```bash
python3 organiser.py report ~/Pictures
python3 organiser.py report ~/Pictures --top 5
```

### Google Photos Takeout — sort an export by taken date

```bash
# Preview what would move (dry-run, the default)
python3 organiser.py takeout ~/Takeout/"Google Photos"

# Actually sort the export
python3 organiser.py takeout ~/Takeout/"Google Photos" --apply
```

A photo whose sidecar says it was taken on 2019-03-04 goes to
`Photos/2019/03/`, even if Google stripped the date from the
file itself and its filename says 2021. `-edited` copies use
the original's sidecar, `(1)` copies use the `IMG_1234.jpg(1).json`
sidecar, and files with no sidecar fall back to EXIF / filename /
modified date, exactly as `organise` does. The `.json` sidecars
and Takeout's `archive_browser.html` are left in place, and the
moves are logged for `undo`. Non-photo files in the export go to
their type folders, as `organise` does.

### What's changed — snapshot and diff

```bash
# First run: creates .organiser-snapshot.json in the folder
python3 organiser.py changes ~/Pictures

# Later runs: new / moved / deleted files, big new files,
# new duplicate groups, total size change
python3 organiser.py changes ~/Pictures

# Only changes for files modified on or after a date
python3 organiser.py changes ~/Pictures --since 2026-12-01

# Report, then save a fresh snapshot
python3 organiser.py changes ~/Pictures --update
```

The snapshot records each file's size, modified date and MD5
hash (files over 100 MB are listed without a hash, so they can
be reported as new or deleted but not recognised as moved).
`report` also shows a one-line summary of the changes since
the snapshot, if one exists.

### Schedule — a weekly preview on a timer

```bash
# Create a weekly preview: every Sunday at 09:00, run a report
# on ~/Pictures and save it to organiser-weekly-report.json
python3 organiser.py schedule --add --folder ~/Pictures

# Just generate the script and print the command, install nothing
python3 organiser.py schedule --add --folder ~/Pictures --script-only

# Show the current schedule / remove it again
python3 organiser.py schedule --list
python3 organiser.py schedule --remove
```

`--add` writes a small script — `organiser-weekly-preview.bat`
on Windows, `organiser-weekly-preview.sh` on Linux/mac — into
the folder, and installs it as a weekly scheduled task
(`schtasks` on Windows, a cron entry on Linux/mac). The script
only runs `organiser.py report <folder> --export <report file>`:
preview/report only, never `--apply`, so the scheduled job
never moves or deletes anything. On Windows the schtasks
command it runs is:

```text
schtasks /create /tn "File Organiser weekly preview" /tr "\"C:\Users\Neil\Pictures\organiser-weekly-preview.bat\"" /sc weekly /d SUN /st 09:00 /f
```

If creating the task fails (for example it needs an
administrator Command Prompt), run that command yourself —
`--script-only` prints it without installing anything.
`--day` (MON–SUN) and `--time` (HH:MM) change when it runs;
`--report` and `--script` change where the report and the
script go. `--remove` takes the schedule entry out again; the
script file is left in place for you to delete or keep. The
weekly report file is excluded from `changes` snapshots, so
the scheduled report does not show up as a new file every week.

Example output:

```
Report for /home/neil/Pictures
  Total files: 128
  Total size:  2.4 GB
  Photos:      96 (3 undated — no EXIF or filename date, so modified date would be used)
  Duplicate groups: 4 (18.2 MB in extra copies)
  By extension:
    .jpg: 96
    .mp4: 12
    ...
  Largest 10 file(s):
    ...
```

### Health check — disk space, biggest folders, uptime

```bash
python3 organiser.py health ~/Pictures
python3 organiser.py health ~/Pictures --export health.json
python3 organiser.py health ~/Pictures --export health.txt --format text
```

A drive is **WARN** when free space is below 15% of the drive
or below 15 GB, and **FAIL** when below 10% free or below 10 GB
— either condition alone is enough, so a nearly-full small
drive and a large drive with only a few GB left are both
flagged. On Windows every drive letter that exists is checked
(C:, D:, E:, …); on Linux/mac every mount in `/proc/mounts`
that exists is checked, plus the folder's own mount point.
The report also lists the biggest folders (top 10), largest
files, old installers, empty folders, total files/size and
uptime. It is read-only: it never moves, deletes or repairs
anything.

SMART is deliberately not read by the tool — it needs a
separate library / `smartctl`, and its status is a drive
self-report, not a failure countdown. Instead the report
lists the checks to run yourself:

- **SMART / drive health:** CrystalDiskInfo (free, needs Admin)
- **System files:** `sfc /scannow` (Admin Command Prompt)
- **Windows image:** `DISM /Online /Cleanup-Image /RestoreHealth`
  (Admin, 10–30 min) — only if `sfc` reports problems it
  cannot fix
- **Memory:** Windows Memory Diagnostic (`mdsched`) — needs a
  reboot, 5–10 min
- **Stability:** Reliability Monitor / Event Viewer — recent
  crashes and driver errors

### Broken shortcuts — find them, move them aside

```bash
python3 organiser.py shortcuts ~/Desktop
python3 organiser.py shortcuts ~/Desktop --apply
```

`.lnk` targets are read from the Shell Link file itself
(stdlib only: the LinkInfo block, Unicode base path first,
then the ANSI one, with `%VARIABLES%` expanded). `.url`
targets come from the `URL=` line. A shortcut is reported as:

- **ok** — its target exists (a relative target is resolved
  against the shortcut's own folder);
- **broken** — its target no longer exists;
- **unknown** — the target could not be read (not a Shell Link,
  no LinkInfo, or a `.url` with no `URL=` line);
- **web** — a `.url` pointing at a web address (not a file, so
  it cannot be "broken" as a file link).

Dry-run by default; `--apply` moves only the **broken** ones
to `_broken-shortcuts/` in the folder, logs the moves to
`.organiser-moves.json` (so `undo` restores them) and updates
tags. Unknown-target shortcuts and web links are listed, not
moved — check them by hand. Shortcuts already in
`_broken-shortcuts/` (or `_duplicates/` / `_similar/`) are not
re-reported on a second run. Nothing is ever deleted.

"Undated" means a photo had no EXIF date and no date in its
filename, so the modified date would be used to place it. Those
photos are still organised — just check them afterwards.

## How dates are found for photos

1. EXIF `DateTimeOriginal` (tag 36867), then EXIF `DateTime`
   (tag 306) — via Pillow if installed, otherwise via the
   built-in JPEG EXIF reader.
2. A date in the filename, e.g. `2020-12-29`, `2020_12_29`,
   `20201229`, `2015-10-13 10.44.02.mp4`.
3. The file's modified date (last resort; the photo is then
   counted as "undated" in `report`).

## Credits / inspiration

This tool is **newly written code, inspired by** these projects —
it does not copy code from them:

- **Elodie** (jmathai/elodie) — EXIF-based photo organising.
- **GooglePhotosTakeoutHelper** (TheLastGimbus/GooglePhotosTakeoutHelper)
  — organising a Google Takeout archive into chronological folders.
- **Czkawka** (qarmin/czkawka) — multi-functional duplicate /
  similar-file finder.
- **fclones** (pkolaczk/fclones) — efficient duplicate file finder.
- **TagStudio** (TagStudioDev/TagStudio) — photo and file
  management with tagging.
- **ripgrep** (BurntSushi/ripgrep) — fast recursive file search.
- **Files** (files-community/Files) — a modern file manager.
- **Local-File-Organizer** (QiuYannnn/Local-File-Organizer) —
  AI-assisted local file organisation.
- **llama-fs** (iyaja/llama-fs) — a self-organising file system.

If you reuse or fork any of those projects directly, follow
their licences and keep their credits — do not treat this
tool's MIT licence as covering their code.

## New in v1.1.0

### Videos by date and Live Photos

`organise` now puts videos in `Videos/YYYY/MM/` using the same
date logic as photos (filename date, else modified date), and a
Live Photo's `.mov` (same stem as a `.heic`/`.jpg` in the same
folder) moves with its still into `Photos/YYYY/MM/`. HEIC files
were already treated as photos; without EXIF they fall back to
filename / modified date, as before.

```bash
python3 organiser.py organise ~/Pictures --mode videos
```

### Similar photos

```bash
python3 organiser.py similar ~/Pictures
python3 organiser.py similar ~/Pictures --apply   # moves flagged files to _similar/
```

Groups are: same-time bursts (photos within 2 seconds, sizes
within 20% of each other — use `--within-seconds` to change
this), dark shots (mean brightness under 12), blank/uniform
shots (brightness spread under 5), and tiny shots (under 2 KB
and under 100×100 px). Brightness is measured from real pixels
when Pillow is installed; without Pillow, dark/blank detection
is skipped rather than guessed. This is a heuristic — always
check the preview. Nothing is deleted; flagged files go to
`_similar/`.

### Tags follow the file

The v1.0 bug is fixed: when `organise`, `duplicates`, `sort`,
`rename` or `undo` moves a tagged file, its tag entry is moved
to the new path in `.organiser-tags.json`. `tag find` / `tag list`
also repair a stale entry if a file with the same name is found
under the tags file's folder, and mark entries whose file cannot
be found at all as `[file not at this path]` instead of
pretending the old path is current.

### Sort Downloads

```bash
python3 organiser.py sort ~/Downloads
python3 organiser.py sort ~/Downloads --dest D:/ --apply
```

Loose files at the top of the folder are sorted into Music;
Games/Game Archives, Games/Saves; Films; Work Files for
Luceco/EV Docs; Learning/Tai Chi and Qigong; books; Archive -
Apps & Installers/Installers; Pictures; or the generic type
folders. Subfolders are left alone — a book folder, for
example, stays intact for Calibre. Use `--dest` to sort into a
different root (e.g. the long-term drive).

### Empty folders, large files, old installers

```bash
python3 organiser.py empty ~/Downloads
python3 organiser.py empty ~/Downloads --apply --remove-empty
python3 organiser.py large ~/Downloads --min-size 100MB --installers --older-than 180
```

`empty` lists folders with 0 files, checked by file count
(never by a rounded size). Removal needs both `--apply` and
`--remove-empty`, and each folder is re-verified empty at
removal time. `large` lists the biggest files and, with
`--installers`, installer files older than the given days.

### Bulk rename

```bash
python3 organiser.py rename ~/Downloads --strip-copies
python3 organiser.py rename ~/Downloads --strip-copies --replace "IMG_=Photo_" --apply
```

`--strip-copies` removes ` (1)`, ` (2)`, ` - Copy` and ` Copy`
suffixes; `--replace OLD=NEW` can be repeated. Preview first;
`--apply` renames in place and logs the moves for undo.

### Content search and report export

```bash
python3 organiser.py content ~/Documents --text "invoice"
python3 organiser.py search ~/Documents --contains invoice
python3 organiser.py report ~/Pictures --export report.json
python3 organiser.py report ~/Pictures --export report.txt --format text
```

Content search reads text files (`.txt`, `.md`, `.csv`, `.log`,
`.json`, `.py`, …) up to 1 MB by default (`--max-size`), and
shows `file:line: matching text`. `report --export` writes the
full report as JSON (default) or text.

### Undo

Every applied move (`organise`, `duplicates`, `similar`, `sort`,
`rename`) is appended to `.organiser-moves.json` in the folder.

```bash
python3 organiser.py undo ~/Pictures
python3 organiser.py undo ~/Pictures --apply
python3 organiser.py undo ~/Pictures --last 5 --apply
```

Undo previews first, reverses moves in reverse order, and
removes the undone entries from the log. It does not undo
empty-folder removal (there is no record of a deleted folder
to restore).

## New in v1.2.0

### Compare images side by side

```bash
python3 organiser.py compare ~/Pictures
python3 organiser.py compare ~/Pictures --source duplicates
python3 organiser.py compare ~/Pictures --keep "2021-06-01-a.jpg" \
    --move "2021-06-01-b.jpg" --apply
```

`compare` lists every comparable group — same-time similar
pairs and exact-duplicate groups — with each file's name, size,
date taken/modified and dimensions. With `--keep` and `--move`
it keeps the first file where it is and moves the other(s) to
quarantine (`_similar/` for similar pairs, `_duplicates/` for
exact duplicates, or `--holding` to choose). Dry-run by default;
`--apply` moves them, logs the move for undo, and updates tags.

In the GUI, "Compare side-by-side" opens a window with the two
images next to each other (a thumbnail when Pillow is installed,
filenames and details when it is not — the window never crashes
headless, it simply is not opened there) and "Keep left" /
"Keep right" buttons. Groups with more than two members are
compared again after the first choice, until one file is left.
Nothing is ever permanently deleted by a compare decision.

### Purge — retention for the quarantine folders

```bash
python3 organiser.py purge ~/Pictures
python3 organiser.py purge ~/Pictures --days 60 --folder similar
python3 organiser.py purge ~/Pictures --days 30 --apply
```

`_similar/` and `_duplicates/` are a quarantine, not a bin:
files sit there until you explicitly purge them. `purge`
lists only files inside those two folders that are older than
the days you set (default 30). Age is counted from when the
file was moved into quarantine (from `.organiser-moves.json`)
when that is known, otherwise from the file's modified date.
Preview first; `--apply` permanently deletes the listed files
and records them in `.organiser-purged.json`, and removes their
entries from the undo log so `undo` cannot try to restore them.
There is no timer and no background deletion — `purge` only
runs when you run it, and it never touches anything outside
`_similar/` and `_duplicates/`, however old it is. In the GUI,
"Purge (preview)" takes the number of days from the box next
to it, and Apply asks for confirmation with an explicit
"permanently deleted" warning.

`report` now also shows what is in quarantine and how many
files are older than 30 days, so you can see at a glance
whether a purge is due.

## New in v1.3.0

### Google Photos Takeout helper

```bash
python3 organiser.py takeout ~/Takeout/"Google Photos"
python3 organiser.py takeout ~/Takeout/"Google Photos" --apply
```

`takeout` sorts a Google Photos Takeout export the way
`organise` sorts a folder — photos to `Photos/YYYY/MM/`,
videos to `Videos/YYYY/MM/`, other files to their type
folders, Live Photo `.mov` files travelling with their still
— but the taken date comes from the Takeout JSON sidecar
(`<file>.json`, `photoTakenTime` first, then `creationTime`)
before EXIF / filename / modified date, because Google strips
the date from the exported files. Sidecar quirks handled:

- `IMG_1234-edited.jpg` — usually has no sidecar of its own,
  so the original's `IMG_1234.jpg.json` is used.
- `IMG_1234(1).jpg` — the sidecar may be `IMG_1234.jpg(1).json`
  (the `(1)` after the media extension, before `.json`).
- `IMG_1234 (1).jpg` — falls back to `IMG_1234.jpg.json`.
- A sidecar that is broken, or has no date in it, falls back
  to EXIF / filename / modified date, as `organise` does.

The `.json` sidecars and Takeout's `archive_browser.html` are
left in place (they are metadata, not media), and the preview
says how many files were dated from a sidecar. Dry-run by
default; `--apply` moves the files and logs them for `undo`.
Nothing is deleted. In the GUI, "Takeout (preview)" does the
same, and Apply sorts the export.

Limitations: sidecars are read, never moved, so after sorting
they stay in the export folder while the photos move — keep
the export folder until you no longer need them. `-edited`
files keep their `-edited` name; use `rename --strip-copies`
afterwards if you want the `(1)` suffixes cleaned up. The
tool does not download anything from Google Photos — run the
Takeout export yourself first (Google Takeout, download the
archive, unzip it).

### "What's changed" report

```bash
python3 organiser.py changes ~/Pictures
python3 organiser.py changes ~/Pictures --since 2026-12-01 --update
```

The first run creates `.organiser-snapshot.json` in the folder
(size, modified date and MD5 for every file); later runs diff
against it and report new files, moved files (same content at
a new path), deleted files, big new files (default 100 MB, see
`--big-size`), new duplicate groups, and the total size change.
`--since DATE` limits the new/moved/deleted lists to files
modified on or after that date (`--since LAST` is the default
behaviour); `--update` saves a fresh snapshot after reporting.
`report` shows a one-line changes summary when a snapshot
exists, and `report --export` includes it as JSON.

Limitations: a file edited in place (same path, changed
content) is not reported — only new, moved and deleted files
are. Moved detection needs the MD5, so files over 100 MB
(stored without a hash) show as deleted + new instead of
moved. The snapshot is per folder: moving the whole folder
still works (paths are relative), but the snapshot notes the
old location.

### Schedule a weekly preview

```bash
python3 organiser.py schedule --add --folder ~/Pictures --script-only
python3 organiser.py schedule --list
python3 organiser.py schedule --remove
```

`schedule --add` writes a ready-made script into the folder
(`organiser-weekly-preview.bat` on Windows,
`organiser-weekly-preview.sh` on Linux/mac) and installs it as
a weekly task — `schtasks /create … /sc weekly /d SUN /st 09:00`
on Windows, a cron line (`0 9 * * 0 … # file-organiser weekly
preview`) on Linux/mac. The script only runs `organiser.py
report <folder> --export organiser-weekly-report.json`:
preview/report only, never `--apply`, so the scheduled job
never moves or deletes anything. `--script-only` only writes
the script and prints the command, installing nothing — use it
if creating the task needs an administrator prompt, or to check
the command first. `--day` and `--time` change when it runs
(default Sunday 09:00). `--list` shows the current schedule;
`--remove` takes the entry out again (the script file stays).
In the GUI, "Schedule" shows the current schedule and creates
the script, without installing anything — run the command it
shows to install the schedule.

Limitations: on Windows the schtasks command is generated but
could not be run end-to-end from this Linux machine — if
`schtasks /create` fails on the PC, run the printed command in
an administrator Command Prompt. The cron entry is installed
with `crontab` and marked with a `# file-organiser weekly
preview` comment, so `--remove` (and a second `--add`) can
find it; other crontab entries are left alone. The scheduled
report overwrites the same report file each week.

## New in v1.4.0

### Health check

```bash
python3 organiser.py health ~/Pictures
python3 organiser.py health ~/Pictures --export health.json
```

`health` is a read-only report for a folder and its drives:
disk space per drive with PASS / WARN / FAIL (WARN below 15%
free or below 15 GB, FAIL below 10% free or below 10 GB),
biggest folders, largest files, old installers (180 days+),
empty-folder count, total files/size and uptime
(`/proc/uptime` on Linux, `GetTickCount64` on Windows, else
"unknown"). `--export` writes JSON (default) or text.
In the GUI, "Health check" shows the same report; there is
no Apply for it, because a health check changes nothing.

Limitations: the tool does not read SMART itself and never
runs `sfc`, DISM or the Memory Diagnostic — it lists them
(see the Examples section) for you to run yourself, because
they need Admin rights, a reboot, or 10–30 minutes. Drive
letters on Windows are probed A–Z; on Linux the mounts come
from `/proc/mounts`, so a mount that is not listed there is
not checked. Uptime on macOS is reported as "unknown"
(no `/proc/uptime` there).

### Broken shortcuts

```bash
python3 organiser.py shortcuts ~/Desktop
python3 organiser.py shortcuts ~/Desktop --apply
```

`shortcuts` finds `.lnk` and `.url` shortcuts whose target
is gone. `.lnk` targets are parsed stdlib-only from the
Shell Link LinkInfo block (Unicode base path first, ANSI
fallback); `.url` targets come from the `URL=` line.
Statuses are ok / broken / unknown / web (see the Examples
section). Preview first; `--apply` moves only the broken
ones to `_broken-shortcuts/`, logs them for `undo` and
updates tags. In the GUI, "Broken shortcuts" previews and
Apply moves them after a confirmation.

Limitations: a `.lnk` whose target uses a shell namespace
(e.g. a Control Panel item) rather than a file path has no
usable LocalBasePath and is reported "unknown", not broken.
A shortcut pointing at a network drive that is currently
disconnected is reported "broken" even though the target
may come back when the drive reconnects — check the target
before applying. On Linux, a shortcut pointing at a Windows
path (e.g. `C:\Users\...`) is reported "broken" because that
path does not exist here; that is correct on the PC, where
the same path would be checked against the real drive.

## Licence

MIT — see `LICENSE`.
