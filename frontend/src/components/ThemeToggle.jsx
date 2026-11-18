"use client";

import { useEffect, useState } from "react";
import { Moon, Sun } from "lucide-react";

export default function ThemeToggle() {
  const [theme, setTheme] = useState("light");
  useEffect(() => { setTheme(document.documentElement.dataset.theme || "light"); }, []);
  const toggle = () => {
    const next = theme === "light" ? "dark" : "light";
    document.documentElement.dataset.theme = next;
    setTheme(next);
    try { localStorage.setItem("moodmentor_theme", next); } catch {}
  };
  return <button type="button" className="theme-toggle" onClick={toggle}
    aria-label={`Switch to ${theme === "light" ? "dark" : "light"} mode`}>
    {theme === "light" ? <Moon size={18}/> : <Sun size={18}/>}
    {theme === "light" ? "Dark mode" : "Light mode"}
  </button>;
}
