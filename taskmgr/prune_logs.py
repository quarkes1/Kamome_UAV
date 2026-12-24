"""Apply Jetson task log retention using allocated disk bytes."""
import argparse
from collections import defaultdict
import os
from pathlib import Path
import stat
import time

GB = 10**9


def prune(roots, apply):
    files = defaultdict(list)
    for root in roots:
        for folder, _, names in os.walk(root):
            for name in names:
                path = Path(folder) / name
                try:
                    info = path.lstat()
                except FileNotFoundError:
                    continue
                if stat.S_ISREG(info.st_mode):
                    files[info.st_dev, info.st_ino].append((path, info))
    total = sum(group[0][1].st_blocks * 512 for group in files.values())
    print(f'allocated={total} bytes')
    if total <= 20 * GB:
        return

    open_files = set()
    for proc in Path('/proc').glob('[0-9]*/fd'):
        try:
            for fd in proc.iterdir():
                try:
                    info = fd.stat()
                except (FileNotFoundError, PermissionError, ProcessLookupError):
                    continue
                open_files.add((info.st_dev, info.st_ino))
        except (FileNotFoundError, PermissionError, ProcessLookupError):
            continue

    removed = 0
    cutoff = time.time() - 120
    for identity, group in sorted(files.items(), key=lambda item: item[1][0][1].st_mtime):
        info = group[0][1]
        # Count actual disk bytes once and remove all in-scope hard links.
        if identity in open_files or info.st_mtime >= cutoff or info.st_nlink != len(group):
            continue
        if not info.st_blocks:
            continue
        current = [path.lstat() for path, _ in group]
        if any((s.st_dev, s.st_ino, s.st_mtime_ns, s.st_size, s.st_nlink) !=
               (*identity, info.st_mtime_ns, info.st_size, info.st_nlink) for s in current):
            continue
        for path, _ in group:
            print(f'{"remove" if apply else "would remove"} {path}')
            if apply:
                path.unlink()
        removed += info.st_blocks * 512
        if removed >= max(5 * GB, total - 20 * GB):
            break
    print(f'{"removed" if apply else "would remove"}={removed} bytes; remaining={total-removed} bytes')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    state = Path.home() / '.local/state/kamome'
    prune([Path.home() / 'uav/logs', *(state / name for name in ('maps', 'height', 'voltage'))], args.apply)
