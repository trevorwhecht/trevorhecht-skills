# Hero animation catalog

Pick up to 3 patterns that fit the brand, preview them in `gallery.html` (open it in a browser, upload the customer's logo, type their name and headline), then port the chosen one into the app as a component with the CSS variables `--brand`, `--ink`, `--bg` mapped to the app's theme tokens.

When you port a demo into an app component, turn every `vh` into `dvh` (UB-9), including the `min(..., vh)` caps and full-height stages, so the hero fits the visible screen when a phone's browser bar shows or hides.

## How to add one

A new reel is one demo file plus one catalog line.

1. Find the site's own write-up (for example Codrops on Telha Clarke, 2026-02-25, and Better Off, 2026-03-03) and an open source demo of the effect.
2. Copy code only from a repo whose licence allows it (Codrops demos are MIT). Otherwise learn the motion from the write-up, the live site and the reel, and write our own. Never copy a named site's code, fonts, images or branding.
3. Save it as `<id>.html` in this folder: CSS and vanilla JS only, no libraries, CDNs, web fonts or network requests. Brand through `--brand`, `--ink`, `--bg`; text and logo through the URL params `logo`, `name`, `headline`, `subline`, `brand`, `ink`, `bg`. Plays on load, has a replay control, shows the end state under `prefers-reduced-motion`, animates only `transform`, `opacity` and `clip-path`, causes no layout shift. It must also fit the gallery's 340x213 px frame (cap the logo, type and gaps with `min(..., vh)` as the other demos do) and hide its replay control when framed, since the gallery has Replay all.
4. Add the id to the list in `gallery.html`.
5. Add one line below: id | name | what moves | best for | cost | source reel | live site | source link (write-up or open source demo, with its licence).

Also add or update the reel's line in `../inspiration.md`, with its `used in` set to `hero-library/<id>` for the new pattern.

## Patterns

- `expanding-reveal` | Expanding reveal | A small rounded window in the brand colour grows to fill the screen, then the logo, name and headline rise in. | Bold brand-first landing pages | css | reel 1 | https://cominvi.com.mx | source: own build from the reel
- `shrinking-hero` | Shrinking hero | A full-screen hero clips down into a framed card as the visitor scrolls, and the subline fades in below. | Story pages with a scroll hand-off | css+js (scroll) | reel 2 | https://lassie.ai | source: own build from the reel
- `minimal-reveal` | Minimal reveal | A thin line draws across, then name, headline and subline slide up out of masks. | Quiet, premium, text-led brands | css | reel 3 | https://icomat.co.uk | source: own build from the reel
- `bold-type-reveal` | Bold type reveal | A brand bar wipes in, then each headline word rises out of its mask in a stagger. | Loud, type-heavy studios and shops | css+js (word split) | reel 4 | https://betteroff.studio | source: own build from the reel; Codrops write-up on Better Off, 2026-03-03
- `media-in-shape` | Media in a shape | An arch-shaped window opens upward while the image inside settles from a zoom, with copy beside it. | Brands with a strong photo or logo image | css+js | reel 5 | https://orchid.ai | source: own build from the reel
- `letter-logo-reveal` | Letter logo reveal | The shop name drops in letter by letter, then the logo pops and the headline follows. | Name-led brands, loading screens | css+js (letter split) | reel 6 | https://telhaclarke.com.au | source: own build from the reel; Codrops write-up on Telha Clarke, 2026-02-25
- `circular-reveal` | Circular reveal | A brand-colour circle expands from the centre to cover the screen with a ring pulse, then the text rises in. | Short intros and loading screens | css | reel 7 | https://unitedcarriers.com/about | source: own build from the reel
