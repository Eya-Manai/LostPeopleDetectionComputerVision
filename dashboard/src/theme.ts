import { useEffect, useState } from "react";

export type Theme = "light" | "dark";
const KEY = "theme";

export const getTheme = (): Theme => (localStorage.getItem(KEY) === "dark" ? "dark" : "light");

function apply(t: Theme) {
  document.documentElement.dataset.theme = t;
}
apply(getTheme());      // runs once at start-up (imported by main.tsx), before the first paint

/** Current theme + setter; every component using it re-renders when it changes (map tiles...). */
export function useTheme(): [Theme, (t: Theme) => void] {
  const [theme, setState] = useState<Theme>(getTheme());
  useEffect(() => {
    const on = () => setState(getTheme());
    window.addEventListener("findback:theme", on);
    return () => window.removeEventListener("findback:theme", on);
  }, []);
  const set = (t: Theme) => {
    localStorage.setItem(KEY, t);
    apply(t);
    window.dispatchEvent(new Event("findback:theme"));
  };
  return [theme, set];
}
