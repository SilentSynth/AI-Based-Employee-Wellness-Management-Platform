import { Heart, ArrowUpRight } from "lucide-react";
import CalmArtwork from "./CalmArtwork";

export default function AuthShell({ children, register = false }) {
  return <main className="auth-shell">
    <aside className="auth-story">
      <span className="auth-story-eyebrow"><Heart size={15} aria-hidden="true"/> A moment for yourself</span>
      <CalmArtwork/>
      <h2>{register ? "Make room for your perspective." : "A clearer view of your day."}</h2>
      <p>Reflect in your own words. Explore emotion patterns and keep the suggestions that feel useful to you.</p>
      <div className="auth-story-steps"><span><b>01</b>Write</span><ArrowUpRight size={14} aria-hidden="true"/><span><b>02</b>Understand</span><ArrowUpRight size={14} aria-hidden="true"/><span><b>03</b>Reflect</span></div>
    </aside>
    <div className="auth-form-area">{children}</div>
  </main>;
}
