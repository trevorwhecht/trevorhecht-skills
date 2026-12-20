// ui-library: phone-menu
"use client";

import {
  type ComponentType,
  type MouseEvent,
  type ReactNode,
  useEffect,
  useId,
  useRef,
  useState,
} from "react";

export interface PhoneMenuLink {
  href: string;
  label: string;
  links?: PhoneMenuLink[];
}

export interface PhoneMenuLinkComponentProps {
  "aria-current"?: "page";
  children: ReactNode;
  className?: string;
  href: string;
}

interface PhoneMenuProps {
  barSelector?: string;
  bottom?: ReactNode;
  closeLabel: string;
  currentLinkClassName?: string;
  currentPath?: string;
  linkClassName?: string;
  linkComponent: ComponentType<PhoneMenuLinkComponentProps>;
  links: PhoneMenuLink[];
  listClassName?: string;
  navLabel?: string;
  openLabel: string;
  panelClassName?: string;
  panelId?: string;
  toggleClassName?: string;
}

const LINE_CLASS =
  "absolute left-0 block h-px w-full transition-transform duration-150 motion-reduce:transition-none";
const LINE_STYLE = { backgroundColor: "currentColor" };
const DEFAULT_CURRENT_LINK_CLASS = "underline decoration-1 underline-offset-8";
const TAB_STOPS =
  'a[href], button:not([disabled]), input:not([disabled]):not([type="hidden"]), select:not([disabled])';

function joinClasses(...classes: (string | undefined)[]) {
  return classes.filter(Boolean).join(" ");
}

export function PhoneMenu({
  barSelector = "header, nav",
  bottom,
  closeLabel,
  currentLinkClassName = DEFAULT_CURRENT_LINK_CLASS,
  currentPath,
  linkClassName,
  linkComponent,
  links,
  listClassName,
  navLabel,
  openLabel,
  panelClassName,
  panelId: panelIdProp,
  toggleClassName,
}: PhoneMenuProps) {
  const [open, setOpen] = useState(false);
  const [barBottom, setBarBottom] = useState(0);
  const [seenPath, setSeenPath] = useState(currentPath);
  const generatedId = useId();
  const panelId = panelIdProp ?? generatedId;
  const panelRef = useRef<HTMLElement>(null);
  const toggleRef = useRef<HTMLButtonElement>(null);

  if (seenPath !== currentPath) {
    setSeenPath(currentPath);
    setOpen(false);
  }

  function measureBar() {
    const bar = toggleRef.current?.closest(barSelector);
    setBarBottom(bar?.getBoundingClientRect().bottom ?? 0);
  }

  useEffect(() => {
    if (!open) return;
    const toggle = toggleRef.current;
    const panel = panelRef.current;
    if (!toggle || !panel) return;
    const bar = toggle.closest(barSelector);
    const close = () => setOpen(false);

    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        close();
        toggle?.focus();
        return;
      }
      if (event.key !== "Tab") return;
      // Every Tab is moved by hand: Safari skips links, and may have focused nothing on click.
      event.preventDefault();
      // Controls and links that are not displayed (display: none, or inside such a parent) are skipped.
      const inPanel = Array.from(panel?.querySelectorAll<HTMLElement>(TAB_STOPS) ?? []);
      const stops = [toggle, ...inPanel.filter((el) => el.getClientRects().length > 0)];
      const index = stops.indexOf(document.activeElement as HTMLElement);
      const step = event.shiftKey ? -1 : 1;
      const next = index < 0 && event.shiftKey ? stops.length - 1 : index + step;
      stops[(next + stops.length) % stops.length]?.focus();
    }

    // A click or focus outside the menu, such as a dialog opened by a shortcut, closes it.
    function handleOutside(event: Event) {
      const target = event.target as Node;
      if (!toggle?.contains(target) && !panel?.contains(target)) close();
    }

    function handleResize() {
      // A toggle that is no longer displayed means the window reached the desktop layout.
      if (toggle?.getClientRects().length === 0) close();
      else setBarBottom(bar?.getBoundingClientRect().bottom ?? 0);
    }

    // iOS sends a tap on plain content to `document` only when an element on the way listens.
    const ignore = () => {};
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    bar?.addEventListener("click", ignore);
    // Capture, so the scroll lock is released before the clicked control opens its own overlay.
    document.addEventListener("click", handleOutside, true);
    document.addEventListener("focusin", handleOutside);
    document.addEventListener("keydown", handleKeyDown);
    window.addEventListener("popstate", close);
    window.addEventListener("resize", handleResize);
    return () => {
      document.body.style.overflow = previousOverflow;
      bar?.removeEventListener("click", ignore);
      document.removeEventListener("click", handleOutside, true);
      document.removeEventListener("focusin", handleOutside);
      document.removeEventListener("keydown", handleKeyDown);
      window.removeEventListener("popstate", close);
      window.removeEventListener("resize", handleResize);
    };
  }, [barSelector, open]);

  function handleToggle() {
    if (!open) measureBar();
    setOpen(!open);
  }

  function handlePanelClick(event: MouseEvent) {
    if ((event.target as Element).closest("a")) setOpen(false);
  }

  const LinkComponent = linkComponent;

  function renderLinks(items: PhoneMenuLink[]) {
    return items.map((link, index) => {
      const isCurrent = link.href.split(/[?#]/)[0] === currentPath;
      const className = joinClasses(
        "flex min-h-11 w-fit items-center",
        linkClassName,
        isCurrent ? currentLinkClassName : undefined,
      );
      return (
        <li key={`${index}-${link.href}`}>
          {link.href ? (
            <LinkComponent
              aria-current={isCurrent ? "page" : undefined}
              className={className}
              href={link.href}
            >
              {link.label}
            </LinkComponent>
          ) : (
            <span className={className}>{link.label}</span>
          )}
          {link.links?.length ? (
            <ul className="pl-4 text-[0.75em]">{renderLinks(link.links)}</ul>
          ) : null}
        </li>
      );
    });
  }

  return (
    <>
      <button
        aria-controls={panelId}
        aria-expanded={open}
        aria-label={open ? closeLabel : openLabel}
        className={joinClasses("flex h-11 w-11 items-center justify-center", toggleClassName)}
        onClick={handleToggle}
        ref={toggleRef}
        type="button"
      >
        <span aria-hidden="true" className="relative block h-[9px] w-6">
          <span
            className={joinClasses(LINE_CLASS, "top-0", open ? "translate-y-[4px] rotate-45" : "")}
            style={LINE_STYLE}
          />
          <span
            className={joinClasses(
              LINE_CLASS,
              "top-[8px]",
              open ? "-translate-y-[4px] -rotate-45" : "",
            )}
            style={LINE_STYLE}
          />
        </span>
      </button>
      <nav
        aria-label={navLabel ?? openLabel}
        className={joinClasses(
          "fixed inset-x-0 z-50 overflow-y-auto overscroll-contain transition-[height,visibility] motion-reduce:transition-none",
          open ? "visible duration-300 ease-out" : "invisible duration-[250ms] ease-in",
          panelClassName,
        )}
        id={panelId}
        inert={!open}
        onClick={handlePanelClick}
        ref={panelRef}
        style={{ height: open ? `calc(100dvh - ${barBottom}px)` : 0, top: barBottom }}
      >
        <div
          className="flex min-h-full flex-col pt-6"
          style={{ paddingBottom: "calc(1.5rem + env(safe-area-inset-bottom, 0px))" }}
        >
          <ul className={listClassName}>{renderLinks(links)}</ul>
          {bottom ? <div className="mt-auto pt-6">{bottom}</div> : null}
        </div>
      </nav>
    </>
  );
}
