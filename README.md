# Whispering Whiskers – static website

The Shopify store at whisperingwhiskers.eu, rebuilt as a plain static website
(no shop, no cookies, no monthly fees).

| Folder / file | What it is |
|---|---|
| `site/` | **The website.** Plain HTML, CSS and images — this is what gets published. |
| `content/` | All texts exported from Shopify (pages, poems, blog, cards, collections). |
| `content/privacy-policy.html` | New privacy policy (replaces the old Shopify one). |
| `assets/` | `style.css` and `site.js` (copied into `site/` by the build). |
| `build.py` | Turns `content/` into the HTML pages in `site/`. |
| `tools/export_shopify.py` | One-time export from Shopify. Only works while the store is still open. |

All old Shopify URLs (`/pages/…`, `/blogs/news/…`, `/collections/…`, `/products/…`)
still exist, so links shared on Instagram or found via Google keep working.
The shop is gone: card pages now show the illustration with a "Schreib mir" email button.

## Preview locally

```bash
python3 build.py
python3 -m http.server -d site 8000
```

Then open http://localhost:8000.

## Changing content

- **Text of a page, poem or blog post:** edit it in `content/pages.json` or
  `content/blog.json` (the `body` field is HTML), then run `python3 build.py`.
- **New blog post:** add an entry to `content/blog.json` (copy an existing one;
  put the image as `.webp` in `site/img/` and `site/img/thumb/`), then build.
- **Look and feel:** `assets/style.css`.

Pushing to GitHub publishes automatically (see below).

## Hosting: GitHub Pages (free)

Why GitHub Pages: €0, HTTPS included, and the domain can stay at Vimexx with only
two DNS changes. Email (Microsoft 365) is not affected.

1. Create a GitHub account and a **public** repository, e.g. `whisperingwhiskers`.
2. Push this folder to it:
   ```bash
   git init -b main && git add . && git commit -m "Static website"
   git remote add origin https://github.com/<account>/whisperingwhiskers.git
   git push -u origin main
   ```
3. In the repository: **Settings → Pages → Source: GitHub Actions**. The workflow in
   `.github/workflows/pages.yml` builds and publishes the site on every push.
4. **Settings → Pages → Custom domain:** `whisperingwhiskers.eu`.
5. At **Vimexx → DNS** for whisperingwhiskers.eu:

   | Type | Name | Value | Action |
   |---|---|---|---|
   | A | `@` | `23.227.38.72` (Shopify) | delete |
   | AAAA | `@` | `2620:127:f00f:c::` (Shopify) | delete |
   | A | `@` | `185.199.108.153` | add |
   | A | `@` | `185.199.109.153` | add |
   | A | `@` | `185.199.110.153` | add |
   | A | `@` | `185.199.111.153` | add |
   | A | `www` | `185.104.28.238` (Vimexx parking page) | delete |
   | AAAA | `www` | `2a06:2ec0:1::ffed` (Vimexx parking page) | delete |
   | CNAME | `www` | `daankrn.github.io.` (with the trailing dot) | add |

   Vimexx refuses the CNAME ("CNAME is niet uniek") while any other `www` record
   exists, and wants hostnames ending in a dot like its other records
   (`autodiscover.outlook.com.`), otherwise "Hostnaam is niet geldig".

   **Do not touch** the MX record (`…mail.protection.outlook.com`), the TXT records
   (`v=spf1 …`, `MS=…`) or any `autodiscover` record — those keep email working.
6. Wait for DNS to update (minutes to a few hours), then tick **Enforce HTTPS** in
   Settings → Pages.

## Closing Shopify — checklist

1. ✅ Content and images exported (`content/`, `site/img/`). The images are
   web-sized (max 1600 px); keep the original artwork files somewhere safe.
2. Export **orders and invoices** from Shopify (Orders → Export, and Settings →
   Billing for Shopify's own invoices). Dutch tax law requires keeping them for 7 years.
3. Put the new site live (steps above) and check it on https://whisperingwhiskers.eu.
4. Only then close the store in Shopify (Settings → Plan → Deactivate store).
