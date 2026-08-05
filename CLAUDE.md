# sea-partners-website

Total redesign of sea-partners.org (SEA Partners — Donnie Brake's 501(c)(3) serving South Sudan).
Built as a pitch: **never touch the live WP site.** Static site, GitHub Pages, shown to Donnie for approval.

**Client hub:** Obsidian `[[SEA-Partners]]` — org facts, standing rules, open to-dos across
both SEA Partners workstreams. Sibling repo: `cbrake-creator/breakthrough-deck` (private) —
his missions presentation.

**Live for review:** https://cbrake-creator.github.io/sea-partners-website/
Sent to Donnie 2026-07-23. Pushing to `main` redeploys via the Pages Action.

## Ground rules
- Live site is READ-ONLY. All GETs. The `dbrake` app password lives in macOS Keychain
  (`security find-generic-password -s sea-partners-wp-rest -a dbrake -w`) — never in this repo.
- Hand-coded HTML/CSS/JS (house style: Flow Labs / Media Supreme / GoalLine). No frameworks, no builders.
  Only generated pages: `/stories/` blog posts via `scrape/build_posts.py`.
- Blog post slugs must match the live site exactly (SEO-safe future cutover).
- All copy gets Caleb's redline before Donnie sees anything.
- Design direction: charity:water — bold, minimal, photo-led. Keep logo; palette = deep forest green,
  warm clay accent, stone neutrals. NOT the old lime green/red.

## Layout
- `scrape/` — one-time migration tooling (scrape.py pulls WP REST → content/; build_posts.py generates stories)
- `content/` — scraped JSON archive (media files gitignored; re-download with `python3 scrape/scrape.py --media`)
- `site/` — the deployable static site (GH Pages root)

## Integrations (kept from live site)
- Donations: Qgiv iframes — `secure.qgiv.com/for/separ` (SEA), `secure.qgiv.com/for/woj` (Wells of Joy)
- Email list: Constant Contact (inline embed, no popup)
- Contact form: pitch phase = styled UI + mailto; production = Web3Forms (wire at deploy)

## Preview
`python3 -m http.server 8735 -d site/` (or .claude/launch.json → preview_start name "sea-partners").
Cloudflare on the live site intermittently 301s REST calls — scraper handles it (retry + cookie jar + UA).
