#!/usr/bin/env python3
"""One-time export of whisperingwhiskers.eu (Shopify) into ./content and ./site/img.

Run this BEFORE the Shopify store is closed — afterwards the data and the
images on Shopify's CDN are gone. Re-running is safe: images that are already
downloaded are skipped.

    python3 tools/export_shopify.py
"""
import html
import json
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

SHOP = "https://whisperingwhiskers.eu"
ROOT = Path(__file__).resolve().parent.parent
CONTENT = ROOT / "content"
IMG = ROOT / "site" / "img"
UA = "Mozilla/5.0 (static-site export)"

LARGE, THUMB = 1600, 600


def get(url, accept="*/*"):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": accept})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001 - retry anything network-ish
            if attempt == 3:
                raise
            print(f"  retry {url}: {e}", file=sys.stderr)
            time.sleep(2 * (attempt + 1))


def get_json(path):
    return json.loads(get(SHOP + path))


def save(name, data):
    CONTENT.mkdir(parents=True, exist_ok=True)
    (CONTENT / name).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


# --------------------------------------------------------------------------- images
images = {}  # canonical source url -> local file name (without dir)


def canon(url):
    """Normalise every flavour of Shopify image URL to one key."""
    url = html.unescape(url).split("?")[0].split(" ")[0]
    if url.startswith("//"):
        url = "https:" + url
    elif url.startswith("/"):
        url = SHOP + url
    url = url.replace("https://cdn.shopify.com/s/files/1/0728/9362/8758/", SHOP + "/cdn/shop/")
    url = re.sub(r"_(\d+x\d*|\d*x\d+)(?=\.\w+$)", "", url)  # strip legacy _600x size suffix
    return url


def local_name(url):
    stem = url.rsplit("/", 1)[-1].rsplit(".", 1)[0]
    stem = re.sub(r"_[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", "", stem)
    stem = re.sub(r"[^A-Za-z0-9]+", "-", stem).strip("-").lower() or "image"
    name, n = stem, 2
    while name in images.values():
        name, n = f"{stem}-{n}", n + 1
    return name


def img(url):
    """Register an image and return its local base name (e.g. 'sunflower')."""
    key = canon(url)
    if key not in images:
        images[key] = local_name(key)
    return images[key]


def download_images():
    (IMG / "thumb").mkdir(parents=True, exist_ok=True)
    total = len(images)
    for i, (url, name) in enumerate(images.items(), 1):
        for width, folder in ((LARGE, IMG), (THUMB, IMG / "thumb")):
            out = folder / f"{name}.webp"
            if out.exists() and out.stat().st_size > 0:
                continue
            data = get(f"{url}?width={width}", accept="image/webp,*/*")
            if not data.startswith(b"RIFF"):
                # The CDN sometimes answers with JPEG (e.g. for .heic) — convert locally.
                tmp = out.with_suffix(".tmp")
                tmp.write_bytes(data)
                done = subprocess.run(["cwebp", "-quiet", "-q", "82", str(tmp), "-o", str(out)]).returncode == 0
                tmp.unlink()
                if not done:
                    print(f"  ! could not convert to webp (install cwebp): {url}", file=sys.stderr)
                continue
            out.write_bytes(data)
        print(f"  [{i}/{total}] {name}")


# --------------------------------------------------------------------------- html helpers
def main_html(page_html):
    m = re.search(r"<main.*?</main>", page_html, re.S)
    return m.group(0) if m else page_html


def imgs_in(fragment):
    found = []
    for src in re.findall(r'<img[^>]*?\ssrc="([^"]+)"', fragment):
        if "/cdn/shop/" in src or "cdn.shopify.com" in src:
            name = img(src)
            if name not in found:
                found.append(name)
    return found


def rewrite_body(body):
    """Point <img> tags in Shopify rich text to local files, drop Shopify cruft."""
    body = body or ""

    def repl(m):
        name = img(m.group(1))
        return f'<img src="/img/{name}.webp" alt="" loading="lazy">'

    body = re.sub(r'<img[^>]*?\ssrc="([^"]+)"[^>]*>', repl, body)
    body = re.sub(r'\s(class|data-[\w-]+|id)="[^"]*"', "", body)
    body = re.sub(r"<meta[^>]*>", "", body)
    return body


def text(fragment):
    return html.unescape(re.sub(r"<[^>]+>", "", fragment)).strip()


# --------------------------------------------------------------------------- export
def main():
    print("products…")
    products = get_json("/products.json?limit=250")["products"]
    out = []
    for p in products:
        out.append({
            "handle": p["handle"],
            "title": p["title"],
            "body": rewrite_body(p["body_html"]),
            "tags": p["tags"],
            "created": p["created_at"][:10],
            "images": [img(i["src"]) for i in p["images"]],
        })
    save("products.json", out)

    print("collections…")
    cols = []
    for c in get_json("/collections.json?limit=250")["collections"]:
        members = get_json(f"/collections/{c['handle']}/products.json?limit=250")["products"]
        cols.append({
            "handle": c["handle"],
            "title": c["title"],
            "description": rewrite_body(c.get("description")),
            "image": img(c["image"]["src"]) if c.get("image") else None,
            "products": [m["handle"] for m in members],
        })
    save("collections.json", cols)

    print("pages…")
    pages = []
    for p in get_json("/pages.json?limit=250")["pages"]:
        rendered = main_html(get(f"{SHOP}/pages/{p['handle']}").decode("utf-8"))
        body_imgs = set(imgs_in(p["body_html"] or ""))
        pages.append({
            "handle": p["handle"],
            "title": p["title"],
            "body": rewrite_body(p["body_html"]),
            # images placed by the theme (galleries / header image), not in the body text
            "section_images": [n for n in imgs_in(rendered) if n not in body_imgs],
        })
    save("pages.json", pages)

    print("blog…")
    atom = get(f"{SHOP}/blogs/news.atom").decode("utf-8")
    posts = []
    for entry in atom.split("<entry>")[1:]:
        link = re.search(r'<link rel="alternate" type="text/html" href="([^"]+)"', entry).group(1)
        handle = link.rstrip("/").rsplit("/", 1)[-1]
        body = re.search(r"<!\[CDATA\[(.*?)\]\]>", entry, re.S).group(1)
        rendered = main_html(get(link).decode("utf-8"))
        posts.append({
            "handle": handle,
            "title": text(re.search(r"<title>(.*?)</title>", entry, re.S).group(1)),
            "published": re.search(r"<published>(.*?)</published>", entry).group(1)[:10],
            "author": text(re.search(r"<name>(.*?)</name>", entry, re.S).group(1)),
            "image": (imgs_in(rendered) or [None])[0],
            "body": rewrite_body(body),
        })
    save("blog.json", posts)

    print("home…")
    home = main_html(get(SHOP + "/").decode("utf-8"))
    hero = imgs_in(home)[0]
    page_html = get(SHOP + "/").decode("utf-8")
    logo = re.search(r'src="([^"]*logo[^"]*)"', page_html).group(1)
    sections = re.split(r'<section[^>]*id="shopify-section-', home)
    collage = next(s for s in sections if "collage" in s[:120])
    slideshow = next(s for s in sections if "slideshow" in s[:120])
    slides = re.findall(r'<img[^>]*?\ssrc="([^"]+)".*?<h2[^>]*>(.*?)</h2>', slideshow, re.S)
    save("home.json", {
        "hero": hero,
        "logo": img(logo),
        "collage": imgs_in(collage),
        "slides": [{"image": img(u), "title": text(t)} for u, t in slides],
    })

    print(f"downloading {len(images)} images…")
    download_images()
    save("image_sources.json", {v: k for k, v in images.items()})
    print("done")


if __name__ == "__main__":
    main()
