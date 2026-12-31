# Art prep, overlap and chokes

Getting art ready for film and how colors meet. How far to choke an underbase is in [ink.md](ink/ink.md); press sequences are in [presses.md](presses.md); when to flash is in [flash.md](flash.md).

## Art prep

- Expand customer art before resizing (Trevor, 2026-11-10). Get the real font first, then outline the text: outlining in a fallback font changes the letters. Outline every stroke before any resize, because a live stroke keeps its point width (too thick when shrunk, too thin when enlarged). Only then resize, separate and make film.
- One design, any size (Trevor, 2026-11-11). A vector logo is one design for every placement, so ask the customer for one expanded vector, not a file per size (3.5 in left chest and 11 in back come from the same file). Keep one master per design for front and back.

## Raster art to halftone film (Trevor, 2026-11-10)

1. Export at final print size, 300 to 900 dpi; try 900 first.
2. Open up the tones (shadows and highlights, levels) before halftoning, because dot gain fills shadow dots. Check they stay open.
3. In PhotoCraft: Grayscale, then Image, Mode, Bitmap, Halftone Screen. One color: angle 22.5°, round dot, output resolution the same as the export dpi.
4. Max LPI is about the highest mesh divided by 4 (4.5 to 5 is safer). The shop's highest mesh is 305, so about 75 lpi tops. Tested on a 10 in wide design at 900 dpi and 75 lpi.
5. Last, knock out the white (transparent PNG) so it works on any shirt color; for black shirts knock out the black.

The smallest dot that holds on film is about 0.005 in across (2026-11-12; a 9 in film at 67.5 lpi and 900 dpi passed). A few solid black or bare spots are fine, but most areas must still show separate dots.

## Overlap: colors that touch

An overlap is a stroke in the color's own color, growing it under its neighbor. It is not a choke.

- Overlap wherever two colors touch, at least 0.008 in (Trevor, 2026-11-19), because registration never lines up perfectly. Colors that don't touch need none.
- The earlier ink grows under the later one, the later one keeps its exact edge, and a flash goes between them: never a butted exact knockout (Trevor, 2026-12-16, on his butted mint and red for order 592: "way to hard to line up"). The order planned for that job: mint, flash, red, flash, black.
- More overlap makes registration easier, but too much makes inner edges, holes and gaps hard to line up. Take the most the smallest detail allows, never under 0.008 in.
- The exception to test: under a see-through color the overlap can show. Order 592's mint did, and its film was remade with none ([ink-problems.md](ink/ink-problems.md)).
- Index and other dot seps: grow each color into the colors it touches, never into bare shirt. A 0.006 in index dot can't be placed exactly against its neighbor. Their dots are under 0.008 in, so the amount is per design (0.002 and 0.006 in were tried on a test, 2026-11-19).

OPEN: how much overlap index and other dot seps get.

## All-LSA designs: overlap under the black (Trevor, 2026-11-16)

Black prints last and is the trapping key. The other colors print wet on wet, smallest area first, with the screens numbered in that order, then one flash, then black. Each color that meets the black overlaps under it by 0.008 to 0.016 in and ends in the middle of the black line: take 0.016 in, or half the black width it sits under, whichever is less. If 0.016 in would leave its edge 0.008 in from the black's outer edge, cut it to 0.012 in. There is no set-and-forget value; it is per design.

If the other colors overlap each other, they need a flash too: order 546 printed green, red, flash, orange, then black ("I ended up flashing before the orange since there was overlap", 2026-11-23; whether it was also flashed before the black was not said).

## Wet on wet: colors that don't touch

- Wet on wet means a real gap, at least 0.008 in between the wet inks, more is better (Trevor, 2026-10-28). Any overlap means the under layer is flashed first. Example: black, red and cyan on a grey shirt, none touching, no flash.
- On a light shirt every film after the first is choked 0.008 in to keep that gap (2026-10-25); all-LSA designs with a black use the overlap above instead.
- Overlapping wet LSA with no flash is only for when the mix is wanted (Trevor, 2026-11-19): some printers do it on purpose so two colors make an extra one. Per design, never the default: straight edges such as lines start to blur into the next color after about 10 prints.
