#!/usr/bin/env python3
"""Build the BG60Day article index (docs/article-index/article-index.json and .md).

Lists the lessons, reviews, guides and practice exams a writer could send a
reader to, with title, URL, date, topic, key entities, type and a short summary.
Python 3.9+, standard library only.

  Refresh:   python docs/article-index/build-article-index.py
             (default: reads the live sitemap and pages on https://bg60day.com,
             because the GitHub copy of this repo lags the live site)
  From files: python docs/article-index/build-article-index.py --local
             (reads sitemap.xml and the .html files in this checkout; use it once
             the checkout matches the live site)
  Suggest:   python docs/article-index/build-article-index.py --suggest <draft.html>

--suggest prints ranked candidate internal links for a writer or agent to accept
or reject. It never edits a file. Rules: docs/INTERNAL-LINKING.md.

This repository is PUBLIC. The index holds only public page titles, URLs and
descriptions. Never add anything private here.
"""
# ---------------------------------------------------------------------------
# Shared core: the same code is copied into each of Adrian's site repos so the
# script stays self-contained (Python 3.9+, standard library only, no installs).
# The site-specific part is the collect() function further down.
# ---------------------------------------------------------------------------
import argparse
import datetime as dt
import html
import json
import math
import re
import sys
import time
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen

USER_AGENT = "Mozilla/5.0 (compatible; adrian-article-index/1.0)"


def fetch(url, timeout=30, retries=2):
    """GET a URL and return text. Raises on repeated failure."""
    last = None
    for attempt in range(retries + 1):
        try:
            req = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
            with urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
                charset = resp.headers.get_content_charset() or "utf-8"
                return raw.decode(charset, errors="replace")
        except Exception as exc:  # network errors are retried, then raised
            last = exc
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"could not fetch {url}: {last}")


def fetch_json(url, timeout=30):
    return json.loads(fetch(url, timeout=timeout), strict=False)


def sitemap_urls(xml_text):
    """Return [(loc, lastmod)] from a sitemap or urlset document."""
    out = []
    for block in re.findall(r"<url>(.*?)</url>", xml_text, flags=re.S):
        loc = re.search(r"<loc>\s*([^<]+?)\s*</loc>", block)
        mod = re.search(r"<lastmod>\s*([^<]+?)\s*</lastmod>", block)
        if loc:
            out.append((html.unescape(loc.group(1)), iso_date(mod.group(1)) if mod else ""))
    return out


DASHES = {"—": ", ", "–": "-", "‒": "-", "―": ", "}


def no_dashes(text):
    """Adrian's house rule: no em or en dashes in written output."""
    for k, v in DASHES.items():
        text = text.replace(" " + k + " ", v if v != "-" else " - ").replace(k, v)
    return re.sub(r"\s+,", ",", text)


def clean_text(text):
    text = html.unescape(text or "")
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)  # markdown links
    text = re.sub(r"[*_`#>]+", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return no_dashes(text)


def summarise(text, limit=240):
    """One or two sentences, cut at a sentence end where possible."""
    text = clean_text(text)
    if len(text) <= limit:
        return text
    cut = text[:limit]
    end = max(cut.rfind(". "), cut.rfind("? "), cut.rfind("! "))
    if end > limit * 0.45:
        return cut[: end + 1]
    return cut.rsplit(" ", 1)[0].rstrip(",;:") + "..."


def iso_date(value):
    """Normalise a date-ish string to YYYY-MM-DD, or ''."""
    if not value:
        return ""
    value = str(value).strip().strip("'\"")
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", value)
    if m:
        return "-".join(m.groups())
    for fmt in ("%d %B %Y", "%d %b %Y", "%B %d, %Y"):
        try:
            return dt.datetime.strptime(value, fmt).date().isoformat()
        except ValueError:
            pass
    return ""


class PageMeta(HTMLParser):
    """Collects title, meta tags, canonical, h1, JSON-LD and the first paragraphs."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.meta = {}
        self.canonical = ""
        self.h1 = ""
        self.jsonld = []
        self.paragraphs = []
        self.descriptions = []
        self._stack = []
        self._buf = []
        self._in_title = self._in_h1 = self._in_ld = self._in_p = False
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v or "") for k, v in attrs}
        if tag in ("script", "style", "nav", "header", "footer", "noscript"):
            if tag == "script" and "ld+json" in a.get("type", ""):
                self._in_ld = True
                self._buf = []
            else:
                self._skip += 1
            return
        if tag == "title":
            self._in_title = True
        elif tag == "meta":
            key = (a.get("name") or a.get("property") or a.get("itemprop") or "").lower()
            if key and "content" in a and key not in self.meta:
                self.meta[key] = a["content"]
            if key in ("description", "og:description", "twitter:description") and a.get("content"):
                self.descriptions.append(a["content"])
        elif tag == "link" and "canonical" in a.get("rel", "").lower():
            self.canonical = a.get("href", "")
        elif tag == "h1" and not self.h1:
            self._in_h1 = True
            self._buf = []
        elif tag == "p" and not self._skip and len(self.paragraphs) < 6:
            self._in_p = True
            self._buf = []

    def handle_endtag(self, tag):
        if tag == "script" and self._in_ld:
            self._in_ld = False
            raw = "".join(self._buf).strip()
            try:
                self.jsonld.append(json.loads(raw))
            except ValueError:
                pass
            return
        if tag in ("script", "style", "nav", "header", "footer", "noscript"):
            self._skip = max(0, self._skip - 1)
            return
        if tag == "title":
            self._in_title = False
        elif tag == "h1" and self._in_h1:
            self._in_h1 = False
            self.h1 = clean_text("".join(self._buf))
        elif tag == "p" and self._in_p:
            self._in_p = False
            text = clean_text("".join(self._buf))
            if len(text) > 60:
                self.paragraphs.append(text)

    def handle_data(self, data):
        if self._in_ld or self._in_h1 or self._in_p:
            self._buf.append(data)
        if self._in_title:
            self.title += data


def jsonld_nodes(blocks):
    """Flatten JSON-LD blocks (including @graph) into a list of dicts."""
    out = []

    def walk(node):
        if isinstance(node, list):
            for n in node:
                walk(n)
        elif isinstance(node, dict):
            out.append(node)
            if "@graph" in node:
                walk(node["@graph"])

    walk(blocks)
    return out


def parse_page(text):
    """Return a dict of useful metadata from an HTML page."""
    p = PageMeta()
    try:
        p.feed(text)
    except Exception:
        pass
    nodes = jsonld_nodes(p.jsonld)
    published = modified = ""
    ld_entities = []
    ld_types = []
    ld_people = []
    for n in nodes:
        t = n.get("@type")
        t = t if isinstance(t, list) else [t] if isinstance(t, str) else []
        ld_types.extend(t)
        if any(x in ("Person", "Athlete") for x in t) and isinstance(n.get("name"), str):
            ld_people.append(n["name"])
        published = published or iso_date(n.get("datePublished", ""))
        modified = modified or iso_date(n.get("dateModified", ""))
        for key in ("about", "mentions"):
            val = n.get(key)
            for item in val if isinstance(val, list) else [val]:
                if isinstance(item, dict) and isinstance(item.get("name"), str):
                    ld_entities.append(item["name"])
    m = p.meta
    junk = re.compile(r"(\.\.\.|…)\s*$|›|written by|last updated", re.I)
    good = [clean_text(d) for d in p.descriptions if not junk.search(clean_text(d))]
    paras = [x for x in p.paragraphs if not junk.search(x)]
    best_desc = good[0] if good else (paras[0] if paras else clean_text(m.get("description", "")))
    return {
        "title": clean_text(m.get("og:title") or p.title or p.h1),
        "html_title": clean_text(p.title),
        "h1": p.h1,
        "description": best_desc,
        "canonical": p.canonical,
        "robots": m.get("robots", "").lower(),
        "published": published or iso_date(m.get("article:published_time", "")),
        "modified": modified or iso_date(m.get("article:modified_time", "") or m.get("og:updated_time", "")),
        "ld_entities": ld_entities,
        "ld_types": ld_types,
        "ld_people": ld_people,
        "first_para": p.paragraphs[0] if p.paragraphs else "",
    }


def parse_frontmatter(text):
    """Minimal YAML front matter reader: scalars, inline lists and block lists of scalars."""
    m = re.match(r"^﻿?---\s*\n(.*?)\n---\s*\n", text, flags=re.S)
    if not m:
        return {}, text
    data, key = {}, None
    for line in m.group(1).splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        top = re.match(r"^([A-Za-z0-9_\-]+):\s*(.*)$", line)
        if top:
            key, val = top.group(1), top.group(2).strip()
            if val.startswith("[") and val.endswith("]"):
                data[key] = [v.strip().strip("'\"") for v in val[1:-1].split(",") if v.strip()]
            elif val in ("", "|", ">", "|-", ">-"):
                data[key] = []
            else:
                data[key] = val.strip("'\"")
            continue
        item = re.match(r"^\s+-\s+(.*)$", line)
        if item and key and isinstance(data.get(key), list):
            val = item.group(1).strip()
            if re.match(r"^[A-Za-z0-9_]+:\s", val):  # list of mappings: keep the first value
                val = val.split(":", 1)[1].strip()
            data[key].append(val.strip("'\""))
    return data, text[m.end():]


ENTITY_STOP = {
    "the", "a", "an", "and", "or", "of", "in", "on", "at", "to", "for", "with", "how", "what", "why",
    "when", "where", "which", "who", "is", "are", "do", "does", "your", "you", "my", "our", "it", "its",
    "this", "that", "these", "best", "guide", "complete", "full", "every", "all", "new", "latest", "top",
    "can", "should", "will", "not", "no", "yes", "if", "from", "by", "as", "but", "more", "most", "free",
    "live", "today", "tonight", "watch", "tv", "news", "update", "updates", "explained", "i", "we",
    "here", "there", "after", "before", "one", "two", "three", "first", "last", "about", "inside",
    "compare", "comparing", "any", "choose", "choosing", "buy", "buying", "find", "check", "read",
    "see", "use", "get", "make", "learn", "discover", "follow", "why", "plus", "also", "every",
    "ai", "image", "images", "video", "videos", "photo", "photos", "film", "clip", "clips", "page",
    "january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
    "november", "december", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday",
    "four", "five", "six", "seven", "eight", "nine", "ten", "twenty", "starter", "templates", "blocks",
    "studio", "plus", "standard", "premium", "basic", "day", "week", "module", "lesson", "let",
    "coverage", "history", "format", "event", "events", "women", "men", "season", "slam", "slams", "uk tv coverage",
    "channel", "channels", "schedule", "game", "games", "match", "matches", "ultimate", "profile", "guides",
}


def guess_entities(*texts, limit=8):
    """Capitalised phrases (people, teams, places, products) from titles and summaries."""
    found = []
    for text in texts:
        if not text:
            continue
        for match in re.finditer(r"(?:\b[A-ZЀ-Я][\w'’&.\-]*(?:\s+(?:of|de|van|der|la|le|&)?\s*[A-ZЀ-Я][\w'’&.\-]*){0,3})", text):
            phrase = match.group(0)
            before = text[: match.start()].rstrip()
            if " " not in phrase.strip() and (not before or before[-1] in ".:!?\"'“(") and not re.search(r"[A-Z].*[A-Z0-9]", phrase):
                continue  # a lone capitalised word opening a sentence is usually not a name
            words = []
            for w in phrase.split():
                if re.search(r"['’]s$", w) and not re.match(r"(Law|Act|Day|Cup|Rule|Trophy|Park|Road)\b", phrase.split(w, 1)[1].strip()):
                    words.append(w[:-2])  # "Runway's Gen-4.5" -> "Runway", but "Awaab's Law" stays whole
                    break
                words.append(w)
                if w.endswith(".") and not re.fullmatch(r"(?:[A-Z]\.)+|St\.|Mr\.|Dr\.", w):
                    break  # sentence end inside a run of capitals
            while words and words[0].lower().strip(".'") in ENTITY_STOP:
                words = words[1:]
            while words and words[-1].lower().strip(".'") in ENTITY_STOP:
                words = words[:-1]
            cand = re.sub(r"['’]s$", "", " ".join(words)).strip(" .,'’-&")
            if len(cand) < 3 or cand.lower() in ENTITY_STOP or re.fullmatch(r"[\d\W]+", cand):
                continue
            if cand not in found:
                found.append(cand)
    return found[:limit]


def merge_entities(*lists, limit=10):
    seen, out = set(), []
    for lst in lists:
        for e in lst or []:
            e = clean_text(str(e))
            if e and e.lower() not in seen:
                seen.add(e.lower())
                out.append(e)
    return out[:limit]


def topic_for(text, rules, default):
    """First matching (regex, topic) rule wins."""
    low = (text or "").lower()
    for pattern, topic in rules:
        if re.search(pattern, low):
            return topic
    return default


def make_entry(title, url, date="", updated="", topic="", entities=None, type_="", summary="", stale=False, note=""):
    entry = {
        "title": no_dashes(clean_text(title)),
        "url": url,
        "date": iso_date(date),
        "updated": iso_date(updated) or iso_date(date),
        "topic": topic,
        "entities": entities or [],
        "type": type_,
        "summary": summarise(summary),
    }
    if stale:
        entry["stale"] = True
        entry["stale_reason"] = note or "dated content"
    return entry


def write_index(meta, entries, out_json, out_md):
    # grouped by topic; within a topic newest first, stale entries last
    grouped = {}
    for e in entries:
        grouped.setdefault(e["topic"], []).append(e)
    ordered = []
    for topic in sorted(grouped, key=str.lower):
        items = grouped[topic]
        items.sort(key=lambda e: (bool(e.get("stale")), "".join(chr(255 - ord(c)) for c in (e["updated"] or e["date"] or "0"))))
        ordered.extend(items)
    payload = dict(meta)
    payload["count"] = len(ordered)
    payload["count_current"] = sum(1 for e in ordered if not e.get("stale"))
    payload["articles"] = ordered
    out_json.parent.mkdir(parents=True, exist_ok=True)
    with open(out_json, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")

    lines = [
        f"# {meta['site']} article index",
        "",
        f"Generated {meta['generated']} from {meta['source']}. {len(ordered)} entries"
        + (f" ({payload['count_current']} current, {len(ordered) - payload['count_current']} marked stale)" if payload["count_current"] != len(ordered) else "")
        + ".",
        "",
        f"- Refresh: `{meta['refresh']}`",
        f"- Suggest links for a draft (prints candidates, never edits files): `{meta['suggest']}`",
        f"- Linking rules: {meta['guidance']}",
        f"- Machine-readable copy: `{meta['json_path']}`",
        "",
        "Link only when the target genuinely helps the reader at that point. Usually 2 to 4 internal links per article.",
        "",
    ]
    for topic in sorted(grouped, key=str.lower):
        items = [e for e in ordered if e["topic"] == topic]
        current = [e for e in items if not e.get("stale")]
        stale = [e for e in items if e.get("stale")]
        lines.append(f"## {topic} ({len(items)})")
        lines.append("")
        for e in current:
            lines.append(md_line(e))
        if stale:
            lines.append("")
            lines.append(f"Stale, do not link without a specific reason ({len(stale)}):")
            lines.append("")
            for e in stale:
                lines.append(md_line(e) + f" Stale: {e.get('stale_reason', '')}.")
        lines.append("")
    with open(out_md, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines).rstrip() + "\n")
    return payload


def md_line(e):
    bits = [e["type"]] + ([e["updated"] or e["date"]] if (e["updated"] or e["date"]) else [])
    ents = f" Entities: {', '.join(e['entities'][:6])}." if e["entities"] else ""
    summ = f" {e['summary']}" if e["summary"] else ""
    title = e["title"].replace("[", "(").replace("]", ")")
    return f"- [{title}]({e['url']}) ({', '.join(b for b in bits if b)}).{summ}{ents}"


# ---------------------------------------------------------------- suggest-links
SUGGEST_STOP = ENTITY_STOP | {
    "also", "than", "then", "they", "them", "their", "has", "have", "had", "was", "were", "been", "be",
    "into", "over", "out", "up", "down", "just", "very", "much", "many", "some", "any", "each", "own",
    "same", "so", "too", "only", "other", "such", "may", "might", "could", "would", "must", "per",
    "html", "https", "http", "www", "com", "uk", "co", "page", "pages", "click", "read", "see",
    "get", "got", "make", "made", "use", "used", "using", "one", "time", "year", "years", "day", "days",
}


def stem(t):
    """Crude stemming so 'residence' meets 'residency' and 'pensions' meets 'pension'."""
    if len(t) > 3 and t.endswith("s") and not t.endswith("ss"):
        t = t[:-1]
    return t[:6]


def tokens(text):
    return [stem(t) for t in re.findall(r"[\wЀ-ӿ']+", (text or "").lower())
            if len(t) > 2 and t not in SUGGEST_STOP and not t.isdigit()]


def suggest(index_path, draft_text, top=8, include_stale=False, self_url="", self_slug=""):
    """Rank index entries for a draft. Prints only. It never edits any file."""
    data = json.loads(Path(index_path).read_text(encoding="utf-8"))
    entries = data["articles"]
    linked_paths = set()
    for m in re.finditer(r"https?://[^\s\"')>\]]+|\]\((/[^\s)]+)\)|href=\"(/[^\"]+)\"", draft_text):
        raw = m.group(1) or m.group(2) or m.group(0)
        linked_paths.add(urlparse(raw).path.rstrip("/"))
    draft_plain = clean_text(draft_text).lower()
    dtoks = tokens(draft_plain)
    tf = {}
    for t in dtoks:
        tf[t] = tf.get(t, 0) + 1
    docs = []
    for e in entries:
        fields = {
            "title": set(tokens(e["title"])),
            "entities": set(tokens(" ".join(e["entities"]))),
            "topic": set(tokens(e["topic"])),
            "summary": set(tokens(e["summary"])),
        }
        docs.append(fields)
    n = len(entries)
    df = {}
    for d in docs:
        for t in set().union(*d.values()):
            df[t] = df.get(t, 0) + 1
    today = dt.date.today()
    scored = []
    for e, d in zip(entries, docs):
        if e.get("stale") and not include_stale:
            continue
        path = urlparse(e["url"]).path.rstrip("/")
        if self_url and path == urlparse(self_url).path.rstrip("/"):
            continue
        if self_slug and path.rsplit("/", 1)[-1].rsplit(".", 1)[0] == self_slug:
            continue
        score, reasons = 0.0, []
        for field, weight in (("title", 3.0), ("entities", 3.0), ("topic", 1.0), ("summary", 1.0)):
            for t in d[field]:
                if t in tf:
                    score += weight * math.log(1 + n / df[t]) * min(tf[t], 4) ** 0.5
        for ent in e["entities"]:
            if len(ent) > 3 and re.search(r"\b" + re.escape(ent.lower()) + r"\b", draft_plain):
                score += 12.0 if " " in ent else 6.0
                reasons.append(ent)
        if not score:
            continue
        score /= (1 + len(d["summary"]) / 40) ** 0.5
        if d["topic"] & set(tf):
            score *= 1.5  # same subject area as the draft (for example the same sport)
        when = e["updated"] or e["date"]
        if when:
            try:
                age = (today - dt.date.fromisoformat(when)).days
                if age > 540:
                    score *= 0.8
            except ValueError:
                pass
        shared = sorted((d["title"] | d["entities"]) & set(tf), key=lambda t: -tf[t])[:5]
        scored.append((score, e, reasons or shared, path in linked_paths))
    scored.sort(key=lambda x: -x[0])
    if not scored:
        print("No candidates. Do not force a link.")
        return
    best = scored[0][0]
    shown = [s for s in scored if s[0] >= best * 0.35][:top]
    print(f"Candidate internal links from {data['site']} ({len(shown)} of {len(scored)} with any overlap).")
    print("Accept a link only if it genuinely helps the reader at that point. Usually 2 to 4 per article.")
    print("This helper never edits the draft.\n")
    for score, e, why, already in shown:
        flag = " [already linked in draft]" if already else ""
        when = e["updated"] or e["date"] or "undated"
        print(f"{score:6.1f}  {e['title']}{flag}\n        {e['url']}  ({e['type']}, {when})\n        matched: {', '.join(why)}\n")


def run_cli(site_meta, collect, default_out_dir, description):
    ap = argparse.ArgumentParser(description=description)
    ap.add_argument("--out-dir", type=Path, default=default_out_dir, help="where article-index.json and .md are written")
    ap.add_argument("--suggest", metavar="DRAFT", help="path to a draft (Markdown or HTML) to suggest links for; '-' reads stdin")
    ap.add_argument("--suggest-text", metavar="TEXT", help="draft text given inline instead of a file")
    ap.add_argument("--self-url", default="", help="the draft's own URL, so it is never suggested")
    ap.add_argument("--top", type=int, default=8)
    ap.add_argument("--include-stale", action="store_true", help="also rank entries marked stale")
    extra = site_meta.pop("_add_args", None)
    if extra:
        extra(ap)
    args = ap.parse_args()
    out_json = args.out_dir / "article-index.json"
    out_md = args.out_dir / "article-index.md"
    if args.suggest or args.suggest_text:
        if args.suggest_text:
            text = args.suggest_text
        elif args.suggest == "-":
            text = sys.stdin.read()
        else:
            text = Path(args.suggest).read_text(encoding="utf-8", errors="replace")
        if not out_json.is_file():
            sys.exit(f"No index at {out_json}. Build it first (run without --suggest).")
        slug = Path(args.suggest).stem if args.suggest and args.suggest != "-" else ""
        suggest(out_json, text, top=args.top, include_stale=args.include_stale, self_url=args.self_url, self_slug=slug)
        return
    entries, source = collect(args)
    # An entity on most pages (the site's own subject) tells a writer nothing: drop it.
    if len(entries) >= 10:
        freq = {}
        for e in entries:
            for ent in {x.lower() for x in e["entities"]}:
                freq[ent] = freq.get(ent, 0) + 1
        common = {k for k, v in freq.items() if v > 0.4 * len(entries)}
        for e in entries:
            e["entities"] = [x for x in e["entities"] if x.lower() not in common]
    seen, unique = set(), []
    for e in entries:
        key = e["url"].rstrip("/")
        if key not in seen:
            seen.add(key)
            unique.append(e)
    meta = dict(site_meta)
    meta["generated"] = dt.date.today().isoformat()
    meta["source"] = source
    payload = write_index(meta, unique, out_json, out_md)
    print(f"Wrote {out_json} and {out_md}: {payload['count']} entries ({payload['count_current']} current).")


# ------------------------------------------------------------ site-specific part
REPO = Path(__file__).resolve().parents[2]
BASE = "https://bg60day.com"

# Not reader destinations for an internal link
SKIP = {"feedback.html", "privacy.html", "about.html", "404.html"}


def add_args(ap):
    ap.add_argument("--local", action="store_true", help="read sitemap.xml and pages from this checkout instead of the live site")


def lesson_topic(n):
    lo = (n - 1) // 10 * 10 + 1
    return f"Lessons, days {lo} to {lo + 9}"


def collect(args):
    if args.local:
        sitemap = (REPO / "sitemap.xml").read_text(encoding="utf-8")
        source = "sitemap.xml and pages in this checkout"
    else:
        sitemap = fetch(BASE + "/sitemap.xml")
        source = "the live sitemap and pages on https://bg60day.com"
    entries = []
    for loc, lastmod in sitemap_urls(sitemap):
        name = urlparse(loc).path.strip("/") or "index.html"
        if name in SKIP:
            continue
        if args.local:
            f = REPO / name
            if not f.is_file():
                print(f"warning: {name} is in sitemap.xml but not in this checkout", file=sys.stderr)
                continue
            page = f.read_text(encoding="utf-8", errors="replace")
        else:
            page = fetch(loc)
            time.sleep(0.2)
        meta = parse_page(page)
        if "noindex" in meta["robots"]:
            continue
        title = re.sub(r"\s*\|\s*(Free Bulgarian Course|BG60Day).*$", "", meta["html_title"] or meta["title"])
        day = re.match(r"day(\d+)\.html$", name)
        mod = re.match(r"module(\d+)\.html$", name)
        if day:
            topic, typ = lesson_topic(int(day.group(1))), "lesson"
        elif mod:
            topic, typ = "Reviews and practice exams", "review"
        elif "exam" in name:
            topic, typ = "Reviews and practice exams", "practice exam" if name.startswith("exam") else "exam guide"
        elif name == "index.html":
            topic, typ = "Course guides", "course home"
        elif name == "media.html":
            topic, typ = "Course guides", "listening practice"
        else:
            topic, typ = "Course guides", "guide"
        ents = merge_entities(meta["ld_entities"], guess_entities(f"{title}. {meta['description']}"))
        ents = [e for e in ents if not re.match(r"(bg60day|free bulgarian course|day \d+)$", e, re.I)]
        entries.append(make_entry(title, loc, meta["published"], meta["modified"] or lastmod, topic, ents, typ,
                                  meta["description"] or meta["first_para"]))
    return entries, source


SITE_META = {
    "site": "BG60Day (bg60day.com)",
    "base_url": BASE,
    "refresh": "python docs/article-index/build-article-index.py",
    "suggest": "python docs/article-index/build-article-index.py --suggest <draft>",
    "guidance": "docs/INTERNAL-LINKING.md",
    "json_path": "docs/article-index/article-index.json",
    "_add_args": add_args,
}

if __name__ == "__main__":
    run_cli(SITE_META, collect, Path(__file__).resolve().parent, "Build or query the BG60Day article index.")
