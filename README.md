# Learn Bulgarian — 60-Day Course (BG60Day)

Free Bulgarian-language course taking absolute beginners from zero to CEFR B1 in 60 daily 60-minute lessons. Static HTML PWA, author Adrian Dane.

## What's here

| Path | Purpose |
|------|---------|
| `index.html` | Course homepage |
| `day01.html` – `day60.html` | 60 daily lessons (each ~100-200KB of HTML) |
| `module01.html` – `module03.html` | Module review pages (Days 1-5, 6-10, 11-15) |
| `about.html` | About the author (E-E-A-T page, Person schema) |
| `404.html` | Branded not-found page (`ErrorDocument` in `.htaccess`) |
| `exam-b1.html` | CEFR B1 practice exam |
| `feedback.html` | Learner feedback collection |
| `media.html` | Bulgarian TV / radio / news directory for listening practice |
| `audio/` | Per-lesson audio assets (TTS via `generate_pro_audio.py`) |
| `media/` | Video and other rich media |
| `icons/` | PWA icons |
| `manifest.json`, `sw.js` | Progressive Web App config + service worker |
| `sitemap.xml`, `robots.txt`, `.htaccess` | Standard web hygiene |
| `generate_pro_audio.py` | Script that builds lesson audio |
| `Not Needed/` | Archive — files no longer wired into the course |
| `venv/` | Python virtualenv for `generate_pro_audio.py` (gitignored) |

## Course structure

- **Days 1-20** — Module 1: Cyrillic alphabet, sounds, basic phrases, present tense
- **Days 21-40** — Module 2: Past and future tenses, vocabulary expansion, real-world dialogues
- **Days 41-60** — Module 3: B1 preparation, complex grammar, idiomatic speech, exam practice
- **Day 60 → exam-b1.html** — CEFR B1 self-assessment

## Tech stack

- Plain HTML + CSS + JS (no framework)
- PWA via `manifest.json` + `sw.js` for offline study
- TTS audio pre-generated via `generate_pro_audio.py` (committed to `audio/`)
- Google Analytics (`G-FKB7EWJX2T`)
- Theme: dark navy `#1a1f4e`, Cyrillic-friendly typography
- Hosted on IONOS (SFTP deploy via paramiko to `/REDACTED_IONOS_ACCOUNT_DIR/bulgarian`, creds in `.env`)

## Reference docs in this directory

- **`platforms.md`** — full software-stack and third-party service overview. Read this first if you're new to the project.
- **`infra_credentials.md`** — inventory of every credential in `.env` (names + purposes only, no values). Tells you what's available and what's still missing.
- **`avatar.md`** — planned avatar + video layer. Five production lanes mapped, costed in Hypereal credits, and prioritised.
- **`.env`** — actual credential values (gitignored). Mirrors the TSG `.env`; same Hypereal pool, same MailerLite account, same cPanel account.

## Roadmap / open work

See `avatar.md` for the planned avatar + video layer that would lift this from a text-and-audio resource into a fully multimedia course. Five lanes mapped, costed, and prioritised.

Other ideas worth capturing as separate MDs when they're ready to plan:
- **SEO follow-up** — Bulgarian + Cyrillic SEO is its own discipline; keyword research, schema.org `Course` markup, lesson-as-`LearningResource` schema.
- **Newsletter / MailerLite integration** — daily-reminder drip campaign for sign-ups.
- **Spaced-repetition vocabulary tool** — Anki-style flashcards generated from each day's new vocab.
- **Mobile app wrap** — the PWA is most of the way there; could wrap with Capacitor for App Store / Play Store presence.

## Conventions

- Each daily lesson is a self-contained HTML file (no shared layout extraction yet) — keeps the file fully cache-able by service worker and editable in isolation.
- Audio files are named `audio/dayXX-<topic>.mp3` and referenced relatively.
- Author attribution is `Adrian Dane` across `<meta>` tags and `article:author`.

---

*Last reviewed 13 May 2026.*
