#!/usr/bin/env python3
"""Build the static website in ./site from the content in ./content.

    python3 build.py                       # (re)generate every page
    python3 -m http.server -d site 8000    # preview on http://localhost:8000

Pages keep the old Shopify URLs (/pages/…, /blogs/news/…, /collections/…,
/products/…) so existing links and search results keep working.
Only Python 3 is needed — no packages.
"""
import html
import json
import re
import shutil
from datetime import date
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent
CONTENT = ROOT / "content"
SITE = ROOT / "site"

DOMAIN = "https://whisperingwhiskers.eu"
SITE_NAME = "Whispering Whiskers"
OWNER = "Katrice Krijnen"
EMAIL = "info@whisperingwhiskers.eu"
INSTAGRAM = "https://www.instagram.com/whispering.whiskers/"
FACEBOOK = "https://www.facebook.com/kolorkat"

GEISTESBLITZE = [
    "geistesblitze-fur-eine-grunere-welt",
    "geistesblitze-fur-peace",
    "geistesblitze-zum-nachdenken",
    "geistesblitze-fur-eine-priese-leichtigkeit",
    "geistesblitze-fur-neues-leben",
    "geistesblitze-zum-abschied",
]
GALLERIES = ["pinselschwunge", "pixel-kreationen", "abstrakte-farbkleckse"]
MONTHS = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli",
          "August", "September", "Oktober", "November", "Dezember"]
# Shopify product boilerplate that only made sense while the cards were for sale
BOILERPLATE = re.compile(r"(<br>\s*)?This card is printed on recycled paper[^<]*", re.I)


def load(name):
    return json.loads((CONTENT / name).read_text(encoding="utf-8"))


products = {p["handle"]: p for p in load("products.json")}
collections = load("collections.json")
pages = {p["handle"]: p for p in load("pages.json")}
posts = sorted(load("blog.json"), key=lambda p: p["published"], reverse=True)
home = load("home.json")
sitemap = []


# --------------------------------------------------------------------------- helpers
def esc(s):
    return html.escape(s or "", quote=True)


def plain(fragment, limit=None):
    t = html.unescape(re.sub(r"<[^>]+>", " ", fragment or ""))
    t = re.sub(r"\s+", " ", t).strip()
    if limit and len(t) > limit:
        t = t[:limit].rsplit(" ", 1)[0] + " …"
    return t


def de_date(iso):
    y, m, d = (int(x) for x in iso.split("-"))
    return f"{d}. {MONTHS[m - 1]} {y}"


_sizes = {}


def webp_size(path):
    """Read width/height from a WebP header (avoids layout jumps while loading)."""
    if path not in _sizes:
        b = path.read_bytes()[:30] if path.exists() else b""
        size = None
        if b[:4] == b"RIFF" and b[8:12] == b"WEBP":
            kind = b[12:16]
            if kind == b"VP8X":
                size = (1 + int.from_bytes(b[24:27], "little"), 1 + int.from_bytes(b[27:30], "little"))
            elif kind == b"VP8 ":
                size = (int.from_bytes(b[26:28], "little") & 0x3FFF, int.from_bytes(b[28:30], "little") & 0x3FFF)
            elif kind == b"VP8L":
                bits = int.from_bytes(b[21:25], "little")
                size = ((bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1)
        _sizes[path] = size
    return _sizes[path]


def img(name, alt="", thumb=False, eager=False, extra=""):
    folder = "img/thumb" if thumb else "img"
    size = webp_size(SITE / folder / f"{name}.webp")
    dims = f' width="{size[0]}" height="{size[1]}"' if size else ""
    load_attr = ' fetchpriority="high"' if eager else ' loading="lazy"'
    return f'<img src="/{folder}/{name}.webp" alt="{esc(alt)}"{dims}{load_attr} decoding="async"{extra}>'


def zoom(name, alt="", group="g"):
    """Thumbnail that opens the large image in the lightbox."""
    return (f'<a class="zoom" href="/img/{name}.webp" data-group="{group}">'
            f'{img(name, alt, thumb=True)}</a>')


def clean_html(body):
    """Tidy rich text pasted into Shopify: keep only text alignment, drop stray fonts."""
    def keep_align(m):
        align = re.search(r"text-align:\s*(left|right|center)", m.group(1))
        return f' style="text-align: {align.group(1)};"' if align else ""
    body = re.sub(r'\sstyle="([^"]*)"', keep_align, body or "")
    body = re.sub(r"<span>(.*?)</span>", r"\1", body, flags=re.S)
    body = re.sub(r"<(h\d)[^>]*>(\s|<br>)*</\1>", "", body)  # empty headings
    return body.strip()


def fix_body(body):
    """Add size hints to images inside rich text; make them open in the lightbox."""
    def repl(m):
        name = m.group(1)
        return f'<a class="zoom" href="/img/{name}.webp" data-group="body">{img(name)}</a>'
    return re.sub(r'<img src="/img/([\w-]+)\.webp"[^>]*>', repl, clean_html(body))


def split_images(body):
    """Return (body without images, [image names]) for gallery-style pages."""
    names = re.findall(r'<img src="/img/([\w-]+)\.webp"', body or "")
    body = re.sub(r"<p>\s*<img[^>]*>\s*</p>|<img[^>]*>", "", clean_html(body))
    body = re.sub(r"^(\s*<p>(\s|&nbsp;|\xa0|<br>)*</p>)+", "", body)  # leading blank lines
    return body.strip(), names


def page_url(handle):
    return f"/pages/{handle}/"


def short_title(handle):
    return pages[handle]["title"].replace("Geistesblitze ", "")


# --------------------------------------------------------------------------- layout
def nav_html(current):
    def link(href, label):
        cur = ' aria-current="page"' if href == current else ""
        return f'<a href="{href}"{cur}>{esc(label)}</a>'

    def dropdown(label, items):
        active = " is-active" if any(h == current for h, _ in items) else ""
        lis = "".join(f"<li>{link(h, t)}</li>" for h, t in items)
        return (f'<li><details class="dd{active}"><summary>{esc(label)}</summary>'
                f"<ul>{lis}</ul></details></li>")

    geist = [(page_url(h), pages[h]["title"]) for h in GEISTESBLITZE]
    cards = [("/collections/all/", "Alle Karten")] + [
        (f"/collections/{c['handle']}/", c["title"]) for c in collections]
    return "".join([
        f"<li>{link('/', 'Home')}</li>",
        f"<li>{link(page_url('pinselschwunge'), 'Pinsel-Schwünge')}</li>",
        f"<li>{link(page_url('pixel-kreationen'), 'Pixel-Kreationen')}</li>",
        dropdown("Geistesblitze", geist),
        f"<li>{link(page_url('abstrakte-farbkleckse'), 'Abstrakte Farbkleckse')}</li>",
        f"<li>{link('/blogs/news/', 'Blog')}</li>",
        dropdown("Karten", cards),
        f"<li>{link(page_url('contact'), 'Contact')}</li>",
        f"<li>{link(page_url('about-me'), 'About me')}</li>",
    ])


def write_page(path, title, main, description="", image=None):
    """Wrap `main` in the shared header/footer and write it to site/<path>."""
    full_title = SITE_NAME if title == SITE_NAME else f"{title} – {SITE_NAME}"
    description = plain(description, 155) or f"Illustrationen, Karten und Gedichte von {OWNER}."
    og_image = f"{DOMAIN}/img/{image or home['hero']}.webp"
    canonical = DOMAIN + path
    year = date.today().year
    doc = f"""<!doctype html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(full_title)}</title>
<meta name="description" content="{esc(description)}">
<link rel="canonical" href="{canonical}">
<meta property="og:site_name" content="{SITE_NAME}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(description)}">
<meta property="og:image" content="{og_image}">
<meta property="og:url" content="{canonical}">
<meta name="theme-color" content="#ffb85a">
<link rel="icon" href="/favicon.png">
<link rel="preload" href="/fonts/shadows-into-light.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="/style.css">
<script>document.documentElement.classList.add('js')</script>
</head>
<body>
<a class="skip" href="#main">Zum Inhalt springen</a>
<header class="site-header">
  <div class="wrap header-inner">
    <a class="brand" href="/" aria-label="{SITE_NAME} – Startseite">{img(home['logo'], SITE_NAME, eager=True)}</a>
    <button class="menu-btn" type="button" aria-expanded="false" aria-controls="site-nav">
      <span class="menu-icon" aria-hidden="true"></span><span>Menü</span>
    </button>
    <nav id="site-nav" class="site-nav" aria-label="Hauptmenü"><ul>{nav_html(path)}</ul></nav>
  </div>
</header>
<main id="main">
{main}
</main>
<footer class="site-footer">
  <div class="wrap footer-inner">
    <div>
      <p class="footer-name">{SITE_NAME}</p>
      <p>Illustrationen, Karten &amp; Gedichte von {OWNER}</p>
    </div>
    <ul class="footer-links">
      <li><a href="mailto:{EMAIL}">{EMAIL}</a></li>
      <li><a href="{INSTAGRAM}" rel="noopener">Instagram</a></li>
      <li><a href="{FACEBOOK}" rel="noopener">Facebook</a></li>
    </ul>
    <p class="footer-small">© {year} {OWNER} · <a href="/pages/privacy-policy/">Privacy Policy</a></p>
  </div>
</footer>
<dialog class="lightbox" aria-label="Bild">
  <button class="lb-close" type="button" aria-label="Schließen">×</button>
  <button class="lb-prev" type="button" aria-label="Vorheriges Bild">‹</button>
  <img alt="">
  <button class="lb-next" type="button" aria-label="Nächstes Bild">›</button>
</dialog>
<script src="/site.js" defer></script>
</body>
</html>
"""
    out = SITE / path.strip("/") / "index.html" if path.endswith("/") else SITE / path.lstrip("/")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(doc, encoding="utf-8")
    if path.endswith("/"):
        sitemap.append(path)


# --------------------------------------------------------------------------- components
def post_card(p):
    pic = img(p["image"], p["title"], thumb=True) if p["image"] else ""
    return f"""<article class="card">
  <a class="card-link" href="/blogs/news/{p['handle']}/">
    <div class="card-img">{pic}</div>
    <h3>{esc(p['title'])}</h3>
  </a>
  <p class="meta"><time datetime="{p['published']}">{de_date(p['published'])}</time></p>
  <p>{esc(plain(p['body'], 140))}</p>
</article>"""


def tile(href, image, title, thumb=True):
    return f"""<a class="tile" href="{href}">
  <div class="tile-img">{img(image, "", thumb=thumb)}</div>
  <span class="tile-title">{esc(title)}</span>
</a>"""


def product_tile(handle):
    p = products[handle]
    if not p["images"]:
        return ""
    return f"""<a class="product" href="/products/{handle}/">
  <div class="product-img">{img(p['images'][0], p['title'], thumb=True)}</div>
  <span>{esc(p['title'])}</span>
</a>"""


def gallery(names, group="gallery"):
    return '<div class="gallery">' + "".join(zoom(n, "", group) for n in names) + "</div>"


def page_head(title, intro=""):
    return f'<header class="page-head wrap narrow"><h1>{esc(title)}</h1>{intro}</header>'


# --------------------------------------------------------------------------- pages
def build_home():
    posts_html = "".join(post_card(p) for p in posts[:4])
    collage = "".join(zoom(n, "", "collage") for n in home["collage"])
    slides = {s["title"]: s["image"] for s in home["slides"]}
    geist_tiles = []
    for h in GEISTESBLITZE:
        image = slides.get(pages[h]["title"]) or (split_images(pages[h]["body"])[1] or pages[h]["section_images"])[0]
        geist_tiles.append(tile(page_url(h), image, short_title(h)))
    featured = ["autumn-winter-2023", "artists-choice", "christmas-2024", "birth-cards"]
    col_tiles = "".join(tile(f"/collections/{c['handle']}/", c["image"], c["title"])
                        for c in collections if c["handle"] in featured and c["image"])
    main = f"""
<section class="hero">
  {img(home['hero'], 'Illustration: Katrice mit ausgebreiteten Armen vor bunten Farbklecksen', eager=True)}
  <div class="hero-card"><h1>KuckKuck</h1></div>
</section>

<section class="wrap narrow center intro">
  <h2>Schön, dass du da bist</h2>
  <p>Ich freue mich sehr dich auf meiner Seite zu begrüßen.</p>
  <p>Ich hoffe die bunten Illustrationen und Gedichte erfreuen dein Herz.</p>
  <p>Begleite mich auf meinem Weg zu meinem Ersten Kinderbuch und durch den Urwald der Pinsel und Farben, Wörter und Pixel.</p>
  <p>Neben den Illustrationen hoffe ich die Welt etwas grüner und bunter zu zaubern.</p>
  <p>Mit meinen Karten kannst du auch etwas Farbe in die Welt schicken, oder lasse dich inspirieren die Welt mit Pflanzen etwas grüner zu zaubern.</p>
</section>

<section class="wrap section">
  <div class="section-head"><h2>Blog posts</h2><a class="more" href="/blogs/news/">Alle Beiträge →</a></div>
  <div class="grid grid-4">{posts_html}</div>
</section>

<section class="wrap section">
  <div class="section-head"><h2>Pinselschwünge</h2><a class="more" href="{page_url('pinselschwunge')}">Zur Galerie →</a></div>
  <div class="collage">{collage}</div>
</section>

<section class="band">
  <div class="wrap narrow center">
    <h2>Was kann ich für dich tun</h2>
    <p>Mit aller Freude und Hingabe kann ich für dich Illustrationen erschaffen. Hast du Wünsche und Ideen für Karten oder ein Kinderbuch, dann teile sie gerne mit mir.</p>
    <a class="btn" href="{page_url('contact')}">Schreib mir</a>
  </div>
</section>

<section class="wrap section">
  <div class="section-head"><h2>Geistesblitze</h2></div>
  <div class="grid grid-3">{''.join(geist_tiles)}</div>
</section>

<section class="wrap section">
  <div class="section-head"><h2>Card Collections</h2><a class="more" href="/collections/">Alle Kollektionen →</a></div>
  <div class="grid grid-4">{col_tiles}</div>
</section>

<section class="wrap narrow center section cta">
  <h2>Need a custom Birth Announcement card?</h2>
  <p>I can create a birth card according to your wishes. From initial design until print.</p>
  <a class="btn" href="{page_url('contact')}">Contact me</a>
</section>
"""
    write_page("/", SITE_NAME, main,
               "Illustrationen, Karten und Gedichte von Katrice Krijnen – Illustratorin und Kinderbuchautorin.")


def build_about():
    p = pages["about-me"]
    body, body_imgs = split_images(p["body"])
    portrait = (body_imgs or p["section_images"] or [home["hero"]])[0]
    main = f"""
<section class="wrap split section">
  <div class="split-img">{img(portrait, 'Illustriertes Selbstporträt von Katrice Krijnen', eager=True)}</div>
  <div class="split-text poem-text"><h1>{esc(p['title'])}</h1>{body}</div>
</section>"""
    write_page(page_url("about-me"), p["title"], main, p["body"], portrait)


def build_contact():
    p = pages["contact"]
    body, _ = split_images(p["body"])
    picture = (p["section_images"] or [home["hero"]])[0]
    main = f"""
<section class="wrap split section">
  <div class="split-img">{img(picture, '', eager=True)}</div>
  <div class="split-text">
    <h1>{esc(p['title'])}</h1>
    {body}
    <p class="actions">
      <a class="btn" href="mailto:{EMAIL}">{EMAIL}</a>
      <a class="btn btn-outline" href="{INSTAGRAM}" rel="noopener">Instagram</a>
    </p>
  </div>
</section>"""
    write_page(page_url("contact"), p["title"], main, p["body"], picture)


def build_galleries():
    for h in GALLERIES:
        p = pages[h]
        body, body_imgs = split_images(p["body"])
        names = body_imgs + [n for n in p["section_images"] if n not in body_imgs]
        main = page_head(p["title"], f'<div class="lead">{body}</div>') + \
            f'<section class="wrap section">{gallery(names)}</section>'
        write_page(page_url(h), p["title"], main, body, names[0] if names else None)


def build_geistesblitze():
    for h in GEISTESBLITZE:
        p = pages[h]
        body = fix_body(p["body"])
        extra = p["section_images"]
        i = GEISTESBLITZE.index(h)
        others = "".join(
            f'<li><a href="{page_url(o)}">{esc(pages[o]["title"])}</a></li>'
            for o in GEISTESBLITZE if o != h)
        main = f"""{page_head(p['title'])}
<article class="wrap narrow poems">{body}</article>
{'<section class="wrap section">' + gallery(extra) + '</section>' if extra else ''}
<nav class="wrap narrow more-pages" aria-label="Weitere Geistesblitze">
  <h2>Weitere Geistesblitze</h2><ul>{others}</ul>
</nav>"""
        first_img = (re.findall(r"/img/([\w-]+)\.webp", body) or extra or [None])[0]
        write_page(page_url(h), p["title"], main, p["body"], first_img)


def build_privacy():
    src = CONTENT / "privacy-policy.html"
    p = pages["privacy-policy"]
    body = src.read_text(encoding="utf-8") if src.exists() else p["body"]
    main = page_head(p["title"]) + f'<article class="wrap narrow prose">{body}</article>'
    write_page(page_url("privacy-policy"), p["title"], main, body)


def build_blog():
    grid = "".join(post_card(p) for p in posts)
    write_page("/blogs/news/", "Blog",
               page_head("Blog posts") + f'<section class="wrap section"><div class="grid grid-3">{grid}</div></section>',
               "Neuigkeiten, Gedanken und Illustrationen von Katrice Krijnen.")
    for i, p in enumerate(posts):
        newer = posts[i - 1] if i > 0 else None
        older = posts[i + 1] if i + 1 < len(posts) else None
        pager = '<nav class="pager wrap narrow" aria-label="Weitere Beiträge">'
        pager += f'<a href="/blogs/news/{older["handle"]}/">← {esc(older["title"])}</a>' if older else "<span></span>"
        pager += f'<a href="/blogs/news/{newer["handle"]}/">{esc(newer["title"])} →</a>' if newer else "<span></span>"
        pager += "</nav>"
        hero = f'<figure class="post-img">{zoom(p["image"], p["title"], "post")}</figure>' if p["image"] else ""
        main = f"""<article class="post">
  <header class="page-head wrap narrow">
    <p class="meta"><a href="/blogs/news/">Blog</a> · <time datetime="{p['published']}">{de_date(p['published'])}</time></p>
    <h1>{esc(p['title'])}</h1>
  </header>
  <div class="wrap narrow">{hero}</div>
  <div class="wrap narrow prose">{fix_body(p['body'])}</div>
</article>
{pager}"""
        write_page(f"/blogs/news/{p['handle']}/", p["title"], main, p["body"], p["image"])


def build_cards():
    col_tiles = "".join(tile(f"/collections/{c['handle']}/", c["image"], c["title"])
                        for c in collections if c["image"])
    intro = ('<p class="lead">Grußkarten mit meinen Illustrationen – für Geburtstage, Geburten, '
             'Abschied und einfach so. Möchtest du eine Karte oder eine persönliche Version? '
             f'<a href="{page_url("contact")}">Schreib mir gerne.</a></p>')
    write_page("/collections/", "Karten",
               page_head("Card Collections", intro)
               + f'<section class="wrap section"><div class="grid grid-4">{col_tiles}</div>'
               f'<p class="center"><a class="btn" href="/collections/all/">Alle Karten ansehen</a></p></section>',
               "Grußkarten mit Illustrationen von Katrice Krijnen.")

    def products_page(path, title, handles, description=""):
        grid = "".join(product_tile(h) for h in handles if h in products)
        lead = f'<div class="lead">{description}</div>' if plain(description) else ""
        write_page(path, title,
                   page_head(title, lead) + f'<section class="wrap section"><div class="products">{grid}</div></section>',
                   description or f"{title} – Karten von {OWNER}.")

    newest_first = sorted(products, key=lambda h: (products[h]["created"], h), reverse=True)
    products_page("/collections/all/", "Alle Karten", newest_first)
    for c in collections:
        products_page(f"/collections/{c['handle']}/", c["title"], c["products"], c["description"])

    in_cols = {}
    for c in collections:
        for h in c["products"]:
            in_cols.setdefault(h, []).append(c)
    for h, p in products.items():
        if not p["images"]:
            continue
        body = BOILERPLATE.sub("", clean_html(p["body"]))
        body = re.sub(r"<(p|div)>(\s|&nbsp;|\xa0|<br>)*</\1>", "", body).strip()
        pics = "".join(zoom(n, p["title"], "card") for n in p["images"][1:])
        cols = "".join(f'<li><a href="/collections/{c["handle"]}/">{esc(c["title"])}</a></li>'
                       for c in in_cols.get(h, []))
        subject = quote(f"Karte: {p['title']}")
        main = f"""<section class="wrap split section product-page">
  <div class="split-img">
    <a class="zoom" href="/img/{p['images'][0]}.webp" data-group="card">{img(p['images'][0], p['title'], eager=True)}</a>
    {f'<div class="thumbs">{pics}</div>' if pics else ''}
  </div>
  <div class="split-text">
    <p class="meta"><a href="/collections/all/">Alle Karten</a></p>
    <h1>{esc(p['title'])}</h1>
    {body}
    <p>Du interessierst dich für diese Karte oder möchtest eine persönliche Version? Schreib mir gerne.</p>
    <p class="actions"><a class="btn" href="mailto:{EMAIL}?subject={subject}">Schreib mir</a></p>
    {f'<h2 class="small-head">Kollektionen</h2><ul class="chips">{cols}</ul>' if cols else ''}
  </div>
</section>"""
        write_page(f"/products/{h}/", p["title"], main, body or f"Karte „{p['title']}“ von {OWNER}.",
                   p["images"][0])


def build_404():
    main = (page_head("Seite nicht gefunden",
                      '<p class="lead">Diese Seite gibt es (nicht mehr). Der Webshop ist geschlossen – '
                      'alle Illustrationen und Karten findest du aber weiterhin hier.</p>')
            + '<p class="center section"><a class="btn" href="/">Zur Startseite</a></p>')
    write_page("/404.html", "Seite nicht gefunden", main)


def build_extras():
    urls = "\n".join(f"  <url><loc>{DOMAIN}{u}</loc></url>" for u in sitemap)
    (SITE / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"{urls}\n</urlset>\n", encoding="utf-8")
    (SITE / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {DOMAIN}/sitemap.xml\n")
    (SITE / "CNAME").write_text("whisperingwhiskers.eu\n")  # GitHub Pages custom domain
    (SITE / ".nojekyll").write_text("")                      # serve files as-is on GitHub Pages
    for name in ("style.css", "site.js"):
        shutil.copy(ROOT / "assets" / name, SITE / name)
    if (CONTENT / "favicon.png").exists():
        shutil.copy(CONTENT / "favicon.png", SITE / "favicon.png")


def clean():
    """Remove previously generated HTML so deleted pages don't linger."""
    for d in ("pages", "blogs", "collections", "products"):
        shutil.rmtree(SITE / d, ignore_errors=True)
    for f in ("index.html", "404.html"):
        (SITE / f).unlink(missing_ok=True)


if __name__ == "__main__":
    clean()
    build_home()
    build_about()
    build_contact()
    build_galleries()
    build_geistesblitze()
    build_privacy()
    build_blog()
    build_cards()
    build_404()
    build_extras()
    n = len(list(SITE.rglob("*.html")))
    print(f"Built {n} pages into {SITE}")
