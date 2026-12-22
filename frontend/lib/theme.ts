"use client";

// The page's theme: light by default, dark when the system is dark, unless the viewer picks one with the switch in the
// top bar. The choice is the data-theme attribute on <html>, set before the first paint by THEME_BOOT (lib/theme-key.ts)
// and remembered in this browser. The CSS tokens follow the attribute; code that needs literal colours (the 3D farm)
// follows useTheme().
import { useSyncExternalStore } from "react";
import { THEME_KEY } from "./theme-key";

export type Theme = "light" | "dark";

/** The theme in effect: the viewer's choice, else the system setting. */
export function currentTheme(): Theme {
  const t = document.documentElement.dataset.theme;
  if (t === "light" || t === "dark") return t;
  return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

/** Picks a theme for this browser: the page switches at once and keeps it on the next visit. */
export function chooseTheme(t: Theme): void {
  document.documentElement.dataset.theme = t;
  try {
    localStorage.setItem(THEME_KEY, t);
  } catch {
    /* storage blocked (a private window): the choice lasts for this page */
  }
}

function subscribe(on: () => void): () => void {
  const q = window.matchMedia("(prefers-color-scheme: dark)");
  const mo = new MutationObserver(on);
  q.addEventListener("change", on);
  mo.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
  return () => {
    q.removeEventListener("change", on);
    mo.disconnect();
  };
}

/** The theme in effect, following the switch and the system setting as they change. While hydrating the prerendered
 * page it reads light (as the page was rendered), then the real value at once; anything mounted later reads the real
 * value from its first render, so the 3D farm never draws a frame in the other theme. */
export function useTheme(): Theme {
  return useSyncExternalStore(subscribe, currentTheme, () => "light");
}
