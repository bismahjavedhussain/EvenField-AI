// The theme choice's storage key, and the script that applies it before the first paint. Kept apart from lib/theme.ts
// (which uses React hooks) so that the root layout, a server component, can import them.
export const THEME_KEY = "evenfield-theme";

/** Runs in <head>: a remembered choice becomes data-theme on <html> before anything is drawn, so the page never
 * flashes the other theme. With no choice, the CSS follows the system setting. */
export const THEME_BOOT = `try{var t=localStorage.getItem("${THEME_KEY}");if(t==="light"||t==="dark")document.documentElement.dataset.theme=t}catch(e){}`;
