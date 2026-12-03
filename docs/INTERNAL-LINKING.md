# Internal linking on BG60Day: reader first

Adrian's rule (as of 3 December 2026): an internal link must genuinely help the learner at that point in the page. Never add links for links' sake.

## Before you add a link

1. Look in the article index: [article-index/article-index.md](article-index/article-index.md) (machine-readable copy: `article-index/article-index.json`). It lists the 60 lessons, the reviews and practice exams and the course guides on https://bg60day.com, with URL, date, topic, key entities, type and a one-line summary.
2. Refresh it when pages change: `python docs/article-index/build-article-index.py` (Python 3.9+, no installs). It reads the live sitemap because the GitHub copy of this repo lags the live site; add `--local` to read this checkout instead once it is in sync.
3. Optional: `python docs/article-index/build-article-index.py --suggest <page.html>` prints ranked candidates. It never edits a file. You accept or reject each one.

## Rules

- Link only where the target helps the learner right there: the lesson that first taught a word or grammar point, the next lesson that builds on it, the alphabet or grammar guide for a rule just used, or the practice exam when the learner is ready to test.
- Anchor text says what the learner gets ("Day 12: present tense verbs"), not "click here" or a bare URL.
- Usually 2 to 4 links in the body of a lesson or guide, not a pile. Course navigation (previous and next day, module menus) is separate and stays as it is.
- No thin, off-topic or only vaguely related targets. If nothing fits, add no link.
- Prefer relevant and recent pages; check the date in the index.

This repository is public. Keep anything private (credentials, account details, personal notes) out of it.
