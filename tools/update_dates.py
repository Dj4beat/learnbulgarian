#!/usr/bin/env python3
"""Sync JSON-LD dateModified/datePublished and sitemap <lastmod> with git history.

Re-runnable: run from the repo root before any deploy. Uses the last commit
date of each page as dateModified and its first commit date as datePublished.
Commit content changes BEFORE running, so dates reflect the real history.
"""
import re
import subprocess
import glob
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)

PAGES = sorted(glob.glob("day*.html")) + [
    "index.html", "module01.html", "module02.html", "module03.html",
    "exam-b1.html", "media.html", "feedback.html",
]


def git_dates(fn):
    last = subprocess.run(["git", "log", "--format=%cs", "-1", "--", fn],
                          capture_output=True, text=True).stdout.strip()
    first = subprocess.run(["git", "log", "--format=%cs", "--reverse", "--", fn],
                           capture_output=True, text=True).stdout.strip().splitlines()
    return (first[0] if first else last), last


def main():
    changed = 0
    dates = {}
    for fn in PAGES:
        pub, mod = git_dates(fn)
        if not mod:
            print(f"skip {fn}: no git history", file=sys.stderr)
            continue
        dates[fn] = (pub, mod)
        src = open(fn, encoding="utf-8", newline="").read()
        if '"datePublished"' in src:
            new = re.sub(r'"datePublished":\s*"[^"]+"', f'"datePublished": "{pub}"', src)
            new = re.sub(r'"dateModified":\s*"[^"]+"', f'"dateModified": "{mod}"', new)
        else:
            new = re.sub(r'"dateModified":\s*"[^"]+"',
                         f'"datePublished": "{pub}",\n      "dateModified": "{mod}"',
                         src)
        if new != src:
            open(fn, "w", encoding="utf-8", newline="").write(new)
            changed += 1
    print(f"pages updated: {changed}/{len(PAGES)}")

    # sitemap <lastmod>
    sm = open("sitemap.xml", encoding="utf-8", newline="").read()

    def add_lastmod(m):
        loc = m.group(1)
        fn = "index.html" if loc.rstrip("/").endswith("bg60day.com") else loc.rsplit("/", 1)[-1]
        mod = dates.get(fn, (None, None))[1]
        if not mod:
            pub, mod = git_dates(fn)
        rest = re.sub(r"<lastmod>[^<]*</lastmod>", "", m.group(2))
        return f"<url><loc>{loc}</loc><lastmod>{mod}</lastmod>{rest}</url>" if mod else m.group(0)

    new_sm = re.sub(r"<url><loc>([^<]+)</loc>(.*?)</url>", add_lastmod, sm, flags=re.S)
    if new_sm != sm:
        open("sitemap.xml", "w", encoding="utf-8", newline="").write(new_sm)
        print("sitemap.xml lastmod updated")
    else:
        print("sitemap.xml unchanged")


if __name__ == "__main__":
    main()
