## UX Laws

Design checks for a new screen. Where a UB rule already sets the floor, it is cited and not repeated.

- **Fitts:** frequent actions get bigger hit areas placed closer to where the user already is (UB-15 is the floor).
- **Hick:** fewer choices per screen decide faster (UB-24).
- **Miller:** group lists and forms in chunks of about 7 or fewer.
- **Doherty:** respond in under 400 ms or show progress (UB-47).
- **Postel:** accept messy input such as phone formats, spaces and case, and store it clean.
- **Jakob:** work like the sites people already know, for example the logo at top left goes home.
- **Frequency of use:** the most used action is the nearest and largest.
- **Optimistic update:** show the result at once and send the save in the background; if the server refuses, roll back and show an error message (UB-47 still applies to the wait).
- **Progressive disclosure:** rare options sit behind a "More" control, so the common path stays short; this does not conflict with Hick, which counts the choices shown at once.
- **Layout shift:** reserve space for images and late content (a fixed size or aspect ratio, a skeleton), so nothing jumps while the page loads.
