import "./globals.css";
import "./visual-refresh.css";
import ThemeToggle from "../components/ThemeToggle";

export const metadata = {
  title: "MoodMentor — Understand Team Sentiment. Support Your People.",
  description: "A private, intelligent space for employees to share reflections, track emotional well-being, and build healthier workplace habits.",
};

export default function RootLayout({ children }) {
  return (
    <html lang="en" data-theme="light" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: `try { document.documentElement.dataset.theme = localStorage.getItem("moodmentor_theme") === "dark" ? "dark" : "light"; } catch { document.documentElement.dataset.theme = "light"; }` }} />
        <meta name="viewport" content="width=device-width, initial-scale=1" />
      </head>
      <body>
        <div style={{ minHeight: "100vh", display: "flex", flexDirection: "column" }}>
          {children}
          <ThemeToggle />
        </div>
      </body>
    </html>
  );
}
