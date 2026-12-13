# Disk Cleanup Report

A read-only Python tool that inventories large and optionally older files. It scans
a directory you choose, checks file metadata, and reports candidates without
opening file contents or adding, modifying, moving or deleting files.

## Run

Requires Python 3.10 or later; no external packages. Open a terminal in this folder.

    python disk_cleanup_report.py .
    python disk_cleanup_report.py "/path/to/downloads" --min-mib 25 --older-days 30 --limit 15
    python disk_cleanup_report.py "/path/to/downloads" --min-mib 25 --json

On Windows, use a directory such as `"$HOME\Downloads"` in PowerShell. The
default minimum is 50 MiB. With `--older-days 30`, a file must also be at least
30 days past its last modification. Files are sorted by logical byte size
(largest first; ties by descending relative path). The result summary counts
all matching files, even if the display is limited.

## Reading results

- Exit **0**: complete scan; **1**: incomplete scan due to traversal errors;
  **2**: invalid arguments or the starting directory could not be opened.
- The logical byte total is not a guarantee of reclaimable disk space:
  hard links, sparse files, compression, snapshots, and backups can change it.
- The tool skips symbolic links and Windows reparse points encountered inside
  the selected tree. The initial directory itself is resolved before scanning.
  Mounted directories are not automatically excluded. Scan trusted directories
  only; the inventory is a point-in-time observation, not a security boundary.
- Paths can reveal personal data. Review reports before publishing them.

## Verify

    python -m unittest discover -v

Tests cover nested traversal, rank and limit, age cutoff, symlink handling,
invalid arguments, and a real CLI run against local files.
