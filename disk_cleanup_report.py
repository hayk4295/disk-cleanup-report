#!/usr/bin/env python3
"""Report large/old regular files without reading or changing their contents."""
import argparse
import heapq
import json
import math
import os
import stat
import sys
import time
from datetime import datetime, timezone
from pathlib import Path


def scan(root, min_bytes, older_days, limit, now=None):
    """Return a size-ranked preview and summary using bounded result storage."""
    root = Path(root).resolve(strict=True)
    if not root.is_dir():
        raise NotADirectoryError(root)
    cutoff = (time.time() if now is None else now) - older_days * 86400
    result = {
        "mode": "preview", "root": str(root), "scanned": 0,
        "matched": 0, "matched_logical_bytes": 0, "skipped_symlinks": 0,
        "errors": 0, "error_examples": [], "files": []
    }
    heap = []

    def record_error(exc, path):
        result["errors"] += 1
        if len(result["error_examples"]) < 10:
            result["error_examples"].append({
                "path": os.fsdecode(path), "type": type(exc).__name__
            })

    # DFS avoids Python recursion and does not retain all directory entries.
    with os.scandir(root) as top:
        stack = [top]
        try:
            while stack:
                try:
                    ent = next(stack[-1])
                except StopIteration:
                    stack.pop().close()
                    continue
                except OSError as exc:
                    record_error(exc, getattr(exc, "filename", None) or root)
                    stack.pop().close()
                    continue
                try:
                    info = ent.stat(follow_symlinks=False)
                    if stat.S_ISLNK(info.st_mode) or (
                            getattr(info, "st_file_attributes", 0)
                            & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)):
                        result["skipped_symlinks"] += 1
                    elif stat.S_ISDIR(info.st_mode):
                        stack.append(os.scandir(ent.path))
                    elif stat.S_ISREG(info.st_mode):
                        result["scanned"] += 1
                        if info.st_size < min_bytes or (older_days and info.st_mtime > cutoff):
                            continue
                        relative = os.path.relpath(ent.path, root)
                        result["matched"] += 1
                        result["matched_logical_bytes"] += info.st_size
                        item = (info.st_size, relative, info.st_mtime)
                        if len(heap) < limit:
                            heapq.heappush(heap, item)
                        elif item > heap[0]:
                            heapq.heapreplace(heap, item)
                except OSError as exc:
                    record_error(exc, ent.path)
        finally:
            for it in stack:
                it.close()

    for size, name, mtime in sorted(heap, reverse=True):
        try:
            modified = datetime.fromtimestamp(mtime, timezone.utc).isoformat()
        except (OverflowError, OSError, ValueError):
            modified = None
        result["files"].append({"path": name, "bytes": size, "modified_utc": modified})
    return result


def human(n):
    value = float(n)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB", "PiB"):
        if value < 1024 or unit == "PiB":
            return f"{value:,.1f} {unit}"
        value /= 1024


def non_negative(value):
    try:
        n = float(value)
    except ValueError:
        raise argparse.ArgumentTypeError("expected a non-negative number") from None
    if not math.isfinite(n) or not 0 <= n <= 1e12:
        raise argparse.ArgumentTypeError("expected a number between 0 and 1,000,000,000,000")
    return n


def positive_int(value):
    try:
        n = int(value)
    except ValueError:
        n = 0
    if not 1 <= n <= 100_000:
        raise argparse.ArgumentTypeError("expected an integer from 1 to 100,000")
    return n


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory", type=Path, help="directory you want to inventory")
    p.add_argument("--min-mib", type=non_negative, default=50, help="minimum size (default: 50)")
    p.add_argument("--older-days", type=non_negative, default=0,
                   help="minimum time since last modification (default: no age filter)")
    p.add_argument("--limit", type=positive_int, default=25, help="maximum files shown (default: 25)")
    p.add_argument("--json", action="store_true", help="print structured JSON to stdout")
    args = p.parse_args(argv)
    try:
        report = scan(args.directory, math.ceil(args.min_mib * 1024 ** 2),
                      args.older_days, args.limit)
    except (OSError, RuntimeError) as exc:
        print(f"Cannot scan directory: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(f"PREVIEW ONLY | {str(report['root'])!r}")
        print(f"Scanned {report['scanned']:,}; matched {report['matched']:,}; "
              f"showing {len(report['files']):,}; skipped links {report['skipped_symlinks']:,}; "
              f"errors {report['errors']:,}.")
        print(f"Matching logical size: {human(report['matched_logical_bytes'])}")
        for row in report["files"]:
            print(f"{human(row['bytes']):>12}  {row['path']!r}")
        if report["errors"]:
            print("Incomplete scan. Use --json to see example errors.", file=sys.stderr)
    return 1 if report["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
