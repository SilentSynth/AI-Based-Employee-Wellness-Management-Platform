"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import Navbar from "../../components/Navbar";
import AuthShell from "../../components/AuthShell";
import { authApi, setAuthToken, setCurrentUser } from "../../lib/api";
import { Mail, Lock, UserRound, UsersRound, Building2, Check, AlertCircle, ArrowRight, Heart } from "lucide-react";

const WORKPLACE_ROLES = [
  { value: "employee", label: "Team member", description: "Individual contributors and team members", icon: UserRound },
  { value: "manager", label: "Team lead / Manager", description: "People who lead or manage a team", icon: UsersRound },
  { value: "hr_officer", label: "People operations / HR", description: "HR and people operations professionals", icon: Building2 },
];

export default function RegisterPage() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState("employee");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const router = useRouter();

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setLoading(true);

    try {
      const data = await authApi.register(email, password, role);
      setAuthToken(data.access_token);
      setCurrentUser(data.user);
      if (typeof window !== "undefined") {
        window.dispatchEvent(new Event("auth-changed"));
      }
      router.push("/dashboard");
    } catch (err) {
      setError(err.message || "Failed to register account.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <>
      <Navbar />
      <AuthShell register>
        <div className="glass-panel animate-fade-in" style={{
          width: "100%",
          maxWidth: "480px",
          padding: "2.8rem 2.2rem",
          background: "var(--bg-card)"
        }}>
          <div style={{ textAlign: "center", marginBottom: "2rem" }}>
            <div style={{
              width: "48px",
              height: "48px",
              borderRadius: "14px",
              background: "rgba(16, 185, 129, 0.15)",
              color: "var(--positive)",
              display: "inline-flex",
              alignItems: "center",
              justifyContent: "center",
              marginBottom: "1.2rem"
            }}>
              <Heart size={24} color="#34d399" />
            </div>
            <h1 style={{ fontSize: "1.85rem", fontWeight: 800, letterSpacing: "-0.02em", marginBottom: "0.4rem" }}>
              Join MoodMentor
            </h1>
            <p style={{ color: "var(--text-muted)", fontSize: "0.92rem" }}>
              A supportive, confidential space for your everyday well-being
            </p>
          </div>

          {error && (
            <div style={{
              display: "flex",
              alignItems: "center",
              gap: "10px",
              padding: "12px 14px",
              borderRadius: "var(--radius-md)",
              background: "rgba(244, 63, 94, 0.1)",
              border: "1px solid rgba(244, 63, 94, 0.3)",
              color: "var(--negative)",
              fontSize: "0.88rem",
              marginBottom: "1.5rem"
            }}>
              <AlertCircle size={18} style={{ flexShrink: 0 }} />
              <span>{error}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} style={{ display: "flex", flexDirection: "column", gap: "1.2rem" }}>
            <div>
              <label htmlFor="reg-email" style={{ display: "block", fontSize: "0.85rem", fontWeight: 600, color: "var(--text-muted)", marginBottom: "6px" }}>
                Work Email Address
              </label>
              <div style={{ position: "relative" }}>
                <input
                  id="reg-email"
                  type="email"
                  required
                  placeholder="name@company.com"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="form-input"
                  style={{ paddingLeft: "42px" }}
                />
                <Mail size={18} color="var(--text-subtle)" style={{ position: "absolute", left: "14px", top: "50%", transform: "translateY(-50%)" }} />
              </div>
            </div>

            <div>
              <label htmlFor="reg-password" style={{ display: "block", fontSize: "0.85rem", fontWeight: 600, color: "var(--text-muted)", marginBottom: "6px" }}>
                Password (8–72 characters)
              </label>
              <div style={{ position: "relative" }}>
                <input
                  id="reg-password"
                  type="password"
                  required
                  minLength={8}
                  maxLength={72}
                  placeholder="••••••••••••"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="form-input"
                  style={{ paddingLeft: "42px" }}
                />
                <Lock size={18} color="var(--text-subtle)" style={{ position: "absolute", left: "14px", top: "50%", transform: "translateY(-50%)" }} />
              </div>
            </div>

            <fieldset className="workplace-roles" disabled={loading}>
              <legend>Your workplace role</legend>
              <div className="workplace-role-options">
                {WORKPLACE_ROLES.map(({ value, label, description, icon: Icon }) => <label className="workplace-role-option" key={value}>
                  <input className="workplace-role-radio" type="radio" name="workplace-role" value={value} checked={role === value} onChange={event => setRole(event.target.value)}/>
                  <span className="workplace-role-card">
                    <span className="workplace-role-icon" aria-hidden="true"><Icon size={20}/></span>
                    <span className="workplace-role-copy"><strong>{label}</strong><span>{description}</span></span>
                    <span className="workplace-role-check" aria-hidden="true">{role === value && <Check size={13} strokeWidth={3}/>}</span>
                  </span>
                </label>)}
              </div>
            </fieldset>

            <button
              id="btn-submit-register"
              type="submit"
              disabled={loading}
              className="btn-primary"
              style={{ width: "100%", padding: "14px", marginTop: "0.6rem" }}
            >
              {loading ? "Creating your account..." : "Create Account & Get Started"}
              <ArrowRight size={16} />
            </button>
          </form>

          <div style={{ marginTop: "2rem", textAlign: "center", fontSize: "0.88rem", color: "var(--text-muted)" }}>
            Already have an account?{" "}
            <Link href="/login" id="link-to-login" style={{ color: "var(--positive)", fontWeight: 600 }}>
              Sign In
            </Link>
          </div>
        </div>
      </AuthShell>
    </>
  );
}
