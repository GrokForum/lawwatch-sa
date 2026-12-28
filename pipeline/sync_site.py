#!/usr/bin/env python3
"""Copy a built LawWatch SA site into the site repository checkout (RFC-003).

Usage: python pipeline/sync_site.py <build_dir> <site_repo_checkout>

Everything in the site checkout is replaced by the build, except the files and
folders the site repository keeps for itself: .git, CNAME, LICENSE, DATA-LICENSE,
LICENSE-DATA, COMMERCIAL.md, README.md, _config.yml and changes/. Those are never
deleted, and the build never overwrites them. changes/ is never copied from the
build. Run the site gate on the build before syncing.
"""
import os
import shutil
import sys

KEEP = {".git", "CNAME", "LICENSE", "DATA-LICENSE", "LICENSE-DATA", "COMMERCIAL.md", "README.md", "_config.yml", "changes"}
NEVER_COPY = {".git", "CNAME", "changes", ".github"}


def sync(src: str, dst: str) -> list:
    if not os.path.isfile(os.path.join(src, "robots.txt")):
        raise SystemExit("source does not look like a built site (no robots.txt)")
    if not os.path.isdir(os.path.join(dst, ".git")):
        raise SystemExit("destination is not a git checkout")
    for name in os.listdir(dst):
        if name in KEEP:
            continue
        p = os.path.join(dst, name)
        shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
    copied = []
    for name in sorted(os.listdir(src)):
        if name in NEVER_COPY:
            print("skip", name)
            continue
        if name in KEEP and os.path.exists(os.path.join(dst, name)):
            print("keep", name)
            continue
        s, d = os.path.join(src, name), os.path.join(dst, name)
        shutil.copytree(s, d) if os.path.isdir(s) else shutil.copy2(s, d)
        copied.append(name)
    return copied


def main(argv) -> int:
    if len(argv) != 3:
        raise SystemExit(__doc__)
    copied = sync(argv[1], argv[2])
    print(f"synced {len(copied)} entries")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
