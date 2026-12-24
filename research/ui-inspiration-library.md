# UI inspiration library

A running list of cool UI and web design videos, saved for when we want ideas for a site or an app. One entry per video,
newest at the bottom. Each entry gets the link, the date saved, what the video shows and what could be borrowed. Only
what the video itself shows or says goes in: nothing here was built or tested.

## How to add one

Add a `###` entry under **Entries** with these lines:

- **Link:** the video URL.
- **Saved:** the date.
- **Shows:** what the UI does, in a sentence or two.
- **Borrow:** the idea worth reusing, or `none noted`.
- **Gaps:** what the video did not show (the prompt, code, tools), so nobody assumes it was seen.

## Entries

### Orbiting portfolio site (2027 style)

- **Link:** https://fb.watch/LmFSQsANGa/?mibextid=wwXIfr (Facebook video)
- **Saved:** 2026-12-07
- **Shows:** A promo for a portfolio site where the content orbits around the viewer instead of scrolling down a page.
  It flashes sample names and ends on a sign up pitch.
- **Borrow:** Orbit navigation in place of a vertical scroll, as a portfolio or showcase layout idea.
- **Gaps:** The video says to copy the prompt from "uberdesigner" and build the site in Claude, but it does not show the
  prompt, the code or the tools. The audio is background song lyrics with no technical detail, so how the orbit is built
  (CSS 3D transforms, WebGL or a library) is not known. To reuse the idea, find the prompt at the source first.

### Ten component transitions to ask AI for (reel 1)

- **Link:** https://www.instagram.com/reel/Dg_YniKNg2k/ (Instagram reel)
- **Saved:** 2026-12-19
- **Shows:** A list of ten high-craft transitions on small UI demos: toggle squash, hold to confirm, magnetic button, tab pill glide, skeleton handoff, button to progress, origin-aware menu, search expand, velocity tilt and liquid heart.
- **Borrow:** Name the motion when asking for a control, since an unnamed request gets a plain fade. Each of the ten became a demo in `nextjs/skills/trevskills-nextjs-ui/references/transition-library/`.
- **Gaps:** The reel gives captions and a voice-over only: no code, easing values or durations. The demos are our own builds from the captions.

### Ten more component transitions (reel 2)

- **Link:** https://www.instagram.com/reel/DhB18uut7Kn/ (Instagram reel)
- **Saved:** 2026-12-19
- **Shows:** Ten more transitions on small UI demos: dark mode wipe, number odometer, text decode, drag lift, avatar fan-out, toast stack, swipe actions, checkmark draw, carousel depth and delete collapse.
- **Borrow:** The same idea as reel 1: a named, runnable transition per control. Each of the ten became a demo in `nextjs/skills/trevskills-nextjs-ui/references/transition-library/`.
- **Gaps:** The reel gives captions and a voice-over only: no code, easing values or durations. The demos are our own builds from the captions.
