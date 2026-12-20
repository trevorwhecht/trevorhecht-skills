# UI library

Plug and play pieces: copy one file into a site, pass it the site's own looks and words, and it works. The library copy is the source; a site's copy stays byte for byte the same, so `check` can tell which copies have drifted.

## What a piece must be

- One file, `<piece>.tsx`, in this folder.
- First line `// ui-library: <piece>`. `check` finds copies by that line, whatever the file is called.
- Imports only `react`.
- Tailwind classes that mean the same in Tailwind 3 and 4.
- Looks passed in as props (class names, link component, labels).
- No site's colour, font or name.

## How to add a piece

1. Save it here as `<piece>.tsx`, meeting every line above.
2. Add its entry under `## Pieces`: the name, every prop (required ones marked), what it needs, and a short wrapper example with generic names.

## How to drop one in

Add a piece to a site (it goes to `src/components/ui/` when the repo has `src/`, else `components/ui/`):

```
python3 $HOME/.claude/skills/trevskills-nextjs-ui/references/ui-library/ui_library.py add <piece> <repo folder>
```

`add` will not overwrite a file that differs from the library (an older copy or an edited one) unless you pass `--force`. Set the site's looks in a wrapper of its own, never by editing the copy.

List the copies that differ from the library (the default folder is `~/Developer/repos`):

```
python3 $HOME/.claude/skills/trevskills-nextjs-ui/references/ui-library/ui_library.py check [folder]
```

## Pieces

### `phone-menu`

The standard phone menu (UB-55): a two line hamburger that turns into an X, and a full width panel of big links that drops from under the bar. Needs React 19 (it uses the boolean `inert` attribute).

Props of `PhoneMenuProps`:

| Prop | Required | What it is |
|------|----------|------------|
| `closeLabel` | yes | Button label while the menu is open |
| `linkComponent` | yes | The component that renders a link, such as the framework's `Link`; gets `href`, `className`, `children` and `aria-current` |
| `links` | yes | `PhoneMenuLink[]`: `href`, `label` and optional nested `links` |
| `openLabel` | yes | Button label while the menu is closed, and the panel's accessible name |
| `barSelector` | no | CSS selector for the bar around the button; the panel drops from its bottom edge. Default `header, nav` |
| `bottom` | no | Content pinned to the bottom of the panel. Tab reaches the links, buttons, inputs and selects in it, in page order, and skips any that are disabled or not displayed |
| `currentLinkClassName` | no | Classes for the current page's link. Default is an underline (`underline decoration-1 underline-offset-8`); passing it replaces that |
| `currentPath` | no | The current path; its link gets the current link look, and a change closes the menu |
| `linkClassName` | no | Classes for each link |
| `listClassName` | no | Classes for the top level list of links |
| `navLabel` | no | The panel's accessible name. Default is `openLabel` |
| `panelClassName` | no | Classes for the panel. It has no background of its own, so set one here |
| `panelId` | no | The panel's `id`, which the button's `aria-controls` points at. Default is a generated one |
| `toggleClassName` | no | Classes for the hamburger button |

A site's wrapper, placed inside the site's `<header>`:

```tsx
"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { PhoneMenu, type PhoneMenuLink } from "@/components/ui/phone-menu";

const LINKS: PhoneMenuLink[] = [
  { href: "/", label: "Home" },
  { href: "/about", label: "About" },
];

export function SiteMenu() {
  const currentPath = usePathname();
  return (
    <PhoneMenu
      closeLabel="Close menu"
      currentPath={currentPath}
      linkComponent={Link}
      links={LINKS}
      openLabel="Open menu"
      panelClassName="bg-background px-5 text-3xl md:hidden"
      toggleClassName="md:hidden"
    />
  );
}
```
