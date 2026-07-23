#!/usr/bin/env python3
"""Generate site/stories/ from the scraped WP archive.

- One page per post at site/stories/<original-slug>/index.html (slug parity
  with the live site keeps SEO intact for a future cutover).
- Post images are localized: any sea-partners.org/wp-content/uploads reference
  is matched to the downloaded original in content/media (size suffixes like
  -300x225 stripped), resized to <=1400px, and copied to site/stories/media/.
  Unmatched references keep their absolute live-site URL.
- Paginated index at site/stories/ (12 per page).

Run: python3 scrape/build_posts.py
"""
import html
import json
import pathlib
import re
from datetime import datetime

from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent.parent
CONTENT = ROOT / "content"
MEDIA_SRC = CONTENT / "media"
STORIES = ROOT / "site" / "stories"
MEDIA_OUT = STORIES / "media"
PER_PAGE = 12

posts = json.load(open(CONTENT / "posts.json"))
cats = {c["id"]: c["name"] for c in json.load(open(CONTENT / "categories.json"))}
media_meta = {m["id"]: m for m in json.load(open(CONTENT / "media.json"))}

posts.sort(key=lambda p: p["date"], reverse=True)


def esc(s):
    return html.escape(s, quote=True)


def clean_title(p):
    return html.unescape(re.sub(r"<[^>]+>", "", p["title"]["rendered"])).strip()


def excerpt(p, limit=180):
    t = re.sub(r"<[^>]+>", " ", p["excerpt"]["rendered"])
    t = html.unescape(re.sub(r"\s+", " ", t)).strip()
    t = re.sub(r"\s*(read more|\[&hellip;\]|…)\s*$", "", t, flags=re.I).strip()
    return (t[: limit].rsplit(" ", 1)[0] + "…") if len(t) > limit else t


_localized: dict[str, str | None] = {}


def localize_image(url: str) -> str | None:
    """Map a live-site upload URL to a local stories/media file (resized)."""
    if url in _localized:
        return _localized[url]
    name = url.rsplit("/", 1)[-1]
    base = re.sub(r"-\d+x\d+(?=\.\w+$)", "", name)  # strip -300x225 style suffix
    src = MEDIA_SRC / base
    if not src.exists():
        # WP renames large originals to *-scaled.jpg; archive may only have that
        stem, dot, ext = base.rpartition(".")
        for alt in (f"{stem}-scaled.{ext}", f"{stem}.JPG-scaled.{ext}"):
            if (MEDIA_SRC / alt).exists():
                base, src = alt, MEDIA_SRC / alt
                break
    result = None
    if src.exists():
        MEDIA_OUT.mkdir(parents=True, exist_ok=True)
        dest = MEDIA_OUT / base
        if not dest.exists():
            try:
                im = Image.open(src)
                im = im.convert("RGB") if im.mode not in ("RGB", "L") else im
                if im.width > 1400:
                    im = im.resize((1400, round(im.height * 1400 / im.width)),
                                   Image.LANCZOS)
                if dest.suffix.lower() in (".jpg", ".jpeg"):
                    im.save(dest, quality=80, optimize=True, progressive=True)
                else:
                    im.save(dest, optimize=True)
                result = base
            except Exception:
                result = None
        else:
            result = base
    _localized[url] = result
    return result


UPLOAD_RE = re.compile(
    r"https?://(?:www\.)?sea-partners\.org/wp-content/uploads/[^\s\"'<>)]+",
    re.I)


def rewrite_content(html_src: str) -> str:
    # strip Divi shortcodes if any leaked into post content
    html_src = re.sub(r"\[/?et_pb_[^\]]*\]", "", html_src)

    def sub(m):
        local = localize_image(m.group(0))
        return f"media/{local}" if local else m.group(0)

    # srcset entries and src attrs both match the raw URL pattern
    out = UPLOAD_RE.sub(sub, html_src)
    # relative fix: post pages live at stories/<slug>/, media at stories/media/
    out = out.replace('src="media/', 'src="../media/')
    out = out.replace('href="media/', 'href="../media/')
    out = re.sub(r'srcset="[^"]*"', "", out)  # sized variants gone; drop srcset
    # dead Flash embeds (old GoFundMe widgets)
    out = re.sub(r"<object[^>]*>.*?</object>", "", out, flags=re.S | re.I)
    out = re.sub(r"<embed[^>]*Widgetflex[^>]*/?>", "", out, flags=re.I)

    # internal links: point live-site links at their new local homes
    # post pages live at stories/<slug>/ -> site pages are two levels up
    PAGE_MAP = {
        "donate-to-sea-partners": "../../donate/",
        "donate-to-wells-of-joy": "../../donate/#wells-of-joy",
        "donate": "../../donate/",
        "our-projects": "../../our-work/",
        "sustainability": "../../our-work/sustainability/",
        "education": "../../our-work/education/",
        "evangelism": "../../our-work/evangelism/",
        "community-development": "../../our-work/community/",
        "farming-for-peace": "../../our-work/sustainability/",
        "volunteer-opportunities": "../../get-involved/",
        "blog": "../",
        "about": "../../about/",
        "contact": "../../contact/",
        "get-involved": "../../get-involved/",
    }
    POST_SLUGS = {q["slug"] for q in posts}

    def map_link(m):
        slug = m.group(1)
        if slug in PAGE_MAP:
            return f'href="{PAGE_MAP[slug]}"'
        if slug in POST_SLUGS:
            return f'href="../{slug}/"'   # another blog post
        return m.group(0)  # unknown target: leave pointing at live site

    out = re.sub(r'href="https?://(?:www\.)?sea-partners\.org/([a-z0-9_-]+)/?"',
                 map_link, out)
    return out


def featured(p):
    m = media_meta.get(p.get("featured_media") or 0)
    if not m:
        return None
    return localize_image(m["source_url"])


def fmt_date(p):
    return datetime.fromisoformat(p["date"]).strftime("%B %-d, %Y")


def page_shell(depth, title, desc, body, current="stories"):
    r = "../" * depth
    nav = {
        "work": "", "stories": "", "about": "", "involved": "",
    }
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<link rel="icon" href="{r}favicon.png">
<link rel="stylesheet" href="{r}css/main.css">
</head>
<body>
<a class="skip-link" href="#main">Skip to content</a>
<header class="site-header solid" id="header">
  <div class="bar">
    <a class="brand" href="{r}">
      <img src="{r}img/logo-mark.png" alt="SEA Partners logo">
      <span><span class="brand-sea">SEA</span> Partners</span>
    </a>
    <button class="nav-toggle" id="navToggle" aria-label="Menu" aria-expanded="false">
      <span></span><span></span><span></span>
    </button>
    <nav class="nav-links" id="navLinks">
      <a href="{r}our-work/">Our Work</a>
      <a href="{r}stories/" aria-current="page">Stories</a>
      <a href="{r}about/">About</a>
      <a href="{r}get-involved/">Get Involved</a>
      <a class="btn btn-primary" href="{r}donate/">Donate</a>
    </nav>
  </div>
</header>
<main id="main" style="padding-top:5.5rem;">
{body}
</main>
<footer class="site-footer">
  <div class="container-wide">
    <div class="footer-grid">
      <div>
        <div class="footer-brand"><img src="{r}img/logo-full.png" alt="SEA Partners"></div>
        <p class="footer-mission">Serving God through educating children and adults, community development, clean water, healthcare, and evangelism &mdash; for the transformation of the South Sudanese people.</p>
      </div>
      <div>
        <h4>Explore</h4>
        <ul class="footer-links">
          <li><a href="{r}our-work/">Our Work</a></li>
          <li><a href="{r}stories/">Stories</a></li>
          <li><a href="{r}about/">About</a></li>
          <li><a href="{r}get-involved/">Get Involved</a></li>
          <li><a href="{r}donate/">Donate</a></li>
        </ul>
      </div>
      <div>
        <h4>Contact</h4>
        <ul class="footer-links">
          <li>PO Box 271209<br>Flower Mound, TX 75027</li>
          <li><a href="tel:+12147040628">1-214-704-0628</a></li>
          <li><a href="mailto:d.brake@sea-partners.org">d.brake@sea-partners.org</a></li>
        </ul>
      </div>
      <div>
        <h4>Stay in the loop</h4>
        <p style="font-size:0.92rem;">News from Boma and Omiling, a few times a year.</p>
        <form class="signup-form" action="{r}contact/" method="get">
          <input type="email" name="email" placeholder="Email address" aria-label="Email address">
          <button class="btn btn-primary" type="submit">Sign up</button>
        </form>
      </div>
    </div>
    <div class="footer-bottom">
      <span>&copy; 2026 SEA Partners &middot; Sudan Evangelical Alliance Partners, a 501(c)(3) nonprofit</span>
      <span><a href="https://www.facebook.com/SEAPartners">Facebook</a> &middot; <a href="https://x.com/seapartners">X</a></span>
    </div>
  </div>
</footer>
<script src="{r}js/main.js"></script>
</body>
</html>
"""


# ---------- post pages ----------
STORIES.mkdir(parents=True, exist_ok=True)
for i, p in enumerate(posts):
    slug = p["slug"]
    title = clean_title(p)
    date = fmt_date(p)
    cat_names = [cats.get(c) for c in p.get("categories", []) if cats.get(c)]
    cat_names = [c for c in cat_names if c and c.lower() != "uncategorized"]
    fimg = featured(p)
    body_html = rewrite_content(p["content"]["rendered"])

    newer = posts[i - 1] if i > 0 else None
    older = posts[i + 1] if i < len(posts) - 1 else None
    nav_links = '<div style="display:flex; justify-content:space-between; gap:1rem; flex-wrap:wrap; margin-top:3rem;">'
    if older:
        nav_links += f'<a class="text-link" href="../{older["slug"]}/">&larr; {esc(clean_title(older))}</a>'
    else:
        nav_links += "<span></span>"
    if newer:
        nav_links += f'<a class="text-link" href="../{newer["slug"]}/">{esc(clean_title(newer))} &rarr;</a>'
    nav_links += "</div>"

    hero_img = f"""
  <div class="container" style="max-width:52rem; margin-bottom:2rem;">
    <img src="../media/{fimg}" alt="" style="border-radius:var(--radius); width:100%; max-height:30rem; object-fit:cover; box-shadow:var(--shadow-card);">
  </div>""" if fimg else ""

    meta_line = date + (f' &middot; {esc(", ".join(cat_names))}' if cat_names else "")
    body = f"""
  <article class="section-tight">
    <div class="container" style="max-width:52rem;">
      <p class="eyebrow">{meta_line}</p>
      <h1 style="font-size:var(--text-h1); margin-bottom:1.6rem;">{esc(title)}</h1>
    </div>
{hero_img}
    <div class="container">
      <div class="prose">
{body_html}
{nav_links}
        <p style="margin-top:2.5rem;"><a class="text-link" href="../">&larr; All stories</a></p>
      </div>
    </div>
  </article>"""

    out = STORIES / slug
    out.mkdir(exist_ok=True)
    (out / "index.html").write_text(
        page_shell(2, f"{title} — SEA Partners", excerpt(p) or title, body))

print(f"wrote {len(posts)} post pages")

# ---------- paginated index ----------
pages_count = (len(posts) + PER_PAGE - 1) // PER_PAGE
for n in range(pages_count):
    chunk = posts[n * PER_PAGE:(n + 1) * PER_PAGE]
    cards = []
    for p in chunk:
        fimg = featured(p)
        media_div = (f'<div class="card-media" style="background-image:url(\'media/{fimg}\')"></div>'
                     if fimg else '<div class="card-media"></div>')
        cat_names = [cats.get(c) for c in p.get("categories", []) if cats.get(c)]
        cat_names = [c for c in cat_names if c and c.lower() != "uncategorized"]
        meta = fmt_date(p)
        cards.append(f"""
        <a class="content-card" href="{p["slug"]}/">
          {media_div}
          <div class="card-body">
            <span class="card-meta">{meta}</span>
            <h3>{esc(clean_title(p))}</h3>
            <p>{esc(excerpt(p, 120))}</p>
          </div>
        </a>""")

    pager = '<nav style="display:flex; gap:0.6rem; justify-content:center; margin-top:3rem; flex-wrap:wrap;">'
    for k in range(pages_count):
        href = "./" if k == 0 else f"page/{k+1}/"
        href = ("../../" + href) if n > 0 else href
        cls = "btn btn-dark" if k == n else "btn btn-ghost"
        pager += f'<a class="{cls}" style="padding:0.5em 1.05em;" href="{href}">{k+1}</a>'
    pager += "</nav>"

    header = """
  <section class="section-tight">
    <div class="container center">
      <span class="eyebrow">Stories</span>
      <h1 style="font-size:var(--text-h1); margin-bottom:1rem;">News from the field.</h1>
      <p class="lede" style="margin-inline:auto;">Updates from Boma, Omiling, and Kitale &mdash; written as they happened, 2013 to today.</p>
    </div>
  </section>"""
    grid = f"""
  <section class="section-tight" style="padding-top:0;">
    <div class="container-wide">
      <div class="card-grid" style="grid-template-columns:repeat(auto-fill,minmax(min(19rem,100%),1fr));">
{''.join(cards)}
      </div>
{pager}
    </div>
  </section>"""

    body = header + grid
    if n == 0:
        (STORIES / "index.html").write_text(
            page_shell(1, "Stories — SEA Partners",
                       "News from SEA Partners' work in Boma, Omiling, and Kitale — 2013 to today.",
                       body))
    else:
        d = STORIES / "page" / str(n + 1)
        d.mkdir(parents=True, exist_ok=True)
        # index pages under stories/page/N/ are depth 3
        fixed = body.replace('url(\'media/', 'url(\'../../media/')
        fixed = fixed.replace('href="' + chunk[0]["slug"], 'href="../../' + chunk[0]["slug"])
        # fix all card links for depth
        fixed = re.sub(r'href="([a-z0-9_-]+)/"', r'href="../../\1/"', fixed)
        (d / "index.html").write_text(
            page_shell(3, f"Stories, page {n+1} — SEA Partners",
                       "News from SEA Partners' work in South Sudan.", fixed))

print(f"wrote index + {pages_count-1} extra index pages")
