# Presses and press setup

What the shop owns and how the auto's heads and screens are planned. Manual/auto fit rules are in `reference.md` §7; the estimator's head budget in `SKILL.md`.

## Equipment (Trevor, onewitharts, 2026-10-24)

- **M&R Kruzer 6C/4S** manual (6 colours / 4 stations), no built-in flash (a manual job that needs one is flashed with a flash that takes no head; 2026-11-18). Max print area 16 x 18 in in OWA's press record (2026-12-09); for width, Trevor's newer 17 in below wins. Side clamps ([placement.md](placement.md)).
- **Brown AP-67J** ("AP67jr") automatic, 6 heads / 7 pallets, flash built in. On the auto a flash takes a head: 6 colours only wet-on-wet (water based: LSA only, never HSA; plastisol has no such limit), 5 with a flash. Prints at most 14 in tall (stroke 10 to 15 in; cut sheet https://www.brownmfg.net/downloads/cut%20sheet/AP67J_cutsheet.pdf; OWA's press record holds maxPrintHeightIn 14). A taller print goes to the Kruzer. The auto has not run yet (2026-11-23); order 546 did not run on it. Its water-based sequences below are plans.
- Presses index to the right by default (some newer ones go either way). The Brown ElectraPrint manual is the claude.ai skill `trevskills-brown-electraprint`.
- Dryers: [dryer.md](dryer.md).
- The AP-67J flash can sit at any station. Printing head 1 twice by indexing all the way round is possible but slow, so it is avoided (2026-10-25). The press configuration is set before the film plan. Extra flashes or full rotations are slow, so the auto plan avoids them.
- On the Brown the flood stroke goes out and the print stroke comes back in (Trevor, 2026-11-17).
- Max print width (Trevor, 2026-12-23): the shop prints up to 17 in wide. A wider print can be sourced out to another shop at an extra cost, amount not set yet. The app's film roll takes art up to 16.7 in wide, so art between 16.7 and 17 in can't be filmed from the app today.
- Flashback / shuttle flash (Workhorse, Lawson autos): print-flash-print at one station. Slower to run, much faster to set up. Two flashed layers of white leave that head, and it needs no separate flash station.
- Ganging: at most 2 designs (3 in a pinch); more means taping off unused designs. Art stays inside the inner 17 in; registration marks may go past it.

## Underbase on each press

- Auto = two screens (UB on head 1, flash head 2, cool-down head 3 if available, colours after). Manual = one screen on the same platen ([ink.md](ink/ink.md)).
- Underbase choke and colour-as-underbase: [ink.md](ink/ink.md).

## Separations (Trevor, 2026-10-25)

- Wet on wet on the auto: smallest area first up to the largest (tiny black detail first, but see the black order in [ink.md](ink/ink.md)). Add at least one choke so wet colours never meet, and ideally the other colours don't touch.
- Colors that touch overlap, with a flash between: [separations.md](separations.md).
- The underbase chokes in the sequences below (0.008 to 0.012 in) are the film plan's defaults, not his starting choke, which is in [ink.md](ink/ink.md).
- The highlight white is always its own film on the auto.
- Manual, white plus a color: the color over the white is choked 0.008 in, so it pops.
- Inner-only offset for LSA black: about 0.006 to 0.01 in (by line thinness), offset inward only, then pathfinder; never outward. A choke is a negative offset.
- **Sequence 1, LSA black and white** (AP-67J, water-based, dark shirt): H1 LSA black, inner offset only (planned 0.008 in); H2 white UB, 200 to 230 mesh, choked at least 0.008 in away from the black (planned 230 mesh, 0.012 in; Trevor's 0.01 to 0.016 in range of 2026-10-25 may have been off), wet on wet; H3 flash; H4 cool-down; H5 highlight white, 160 mesh, no choke or offset. The black and the UB are flashed together, then the highlight prints over both and fills the gap, so wet colors don't smear.
- **Sequence 2, white plus a colour** (AP-67J, dark shirt): H1 white UB, 0.008 to 0.012 in choke (planned 0.01 in); H2 flash; H3 cool-down; H4 the colour (if it has less area than the white); H5 highlight white, wet on wet.
- **All-LSA on a light garment** (AP-67J, planned for order 546, 2026-11-17; not run on it): H1 to H3 the colors wet on wet, smallest open area first; H4 flash; H5 cool-down; H6 black last.
- **Sequence 3, white only, plastisol** (AP-67J, dark shirt; Trevor 2026-12-08, first planned for Bulldog giveaway #559, which moved to the Kruzer on 2026-12-09 at 17 in tall, past the auto's 14 in). The auto's plan: H1 white UB, 230 mesh; H2 flash; H3 cool-down if a head is spare; H4 highlight white, 156 mesh, wet on the flashed UB. No choke on the UB (same art as the highlight; at most 0.5 pt if the edges look heavy). On the Kruzer the white is ONE screen, print, flash, print, one mesh. Trevor: "I am going to use a 230 for underbase i think and what mesh for the highlight? and should we have any choke on the underbase?" A waterbased printer told him to underbase with the higher mesh and put the lower mesh on top for a softer hand; plastisol sources agree: [Lawson mesh guide](https://lawsonsp.com/blogs/education-and-training/screen-printing-mesh-count-production-guide), [Lawson white plastisol](https://lawsonsp.com/blogs/education-and-training/white-plastisol-ink), [ASI white ink](https://members.asicentral.com/news/how-to/march-2018/how-screen-printers-can-effectively-use-white-ink/), [PIA underbases](https://printing.org/docs/default-source/default-document-library/journal/07-1-underbases-why-when-how.pdf), [Ryonet chokes](https://screenprinting.com/blogs/news/mastering-white-base-chokes-in-adobe-photoshop-deep-dive-with-colin), [Shirt Board](https://theshirtboard.com/index.php/topic,16299.0.html).

## Kruzer and Brown handling (Trevor, 2026-11-18)

- The Kruzer holds its screens with side clamps, not rear clamps. The operator rotates heads and makes every stroke; Trevor pushes and has started pulling. Every head not printing rests up at an angle on springs with its screen lifted; only the head in use is pulled down for a stroke.
- Larger automatics have separate load and unload stations, and no control panel over the load station like the Brown automatics.
