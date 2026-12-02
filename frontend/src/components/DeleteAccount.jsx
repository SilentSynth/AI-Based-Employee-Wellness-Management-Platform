"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { Trash2 } from "lucide-react";
import { authApi, removeAuthToken } from "../lib/api";

export default function DeleteAccount() {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const cancel = () => { setOpen(false); setPassword(""); setError(""); };
  const remove = async event => {
    event.preventDefault();
    setBusy(true); setError("");
    try {
      await authApi.deleteAccount(password);
      setPassword("");
      removeAuthToken();
      router.replace("/login");
    } catch (err) { setError(err.message); setBusy(false); }
  };
  return <div className="delete-account">
    {!open ? <button type="button" className="delete-account-trigger" aria-expanded={false} onClick={() => setOpen(true)}><Trash2 size={16} aria-hidden="true"/>Delete account</button> : <form onSubmit={remove} aria-labelledby="delete-account-title" aria-busy={busy}>
      <h3 id="delete-account-title">Permanently delete your account?</h3>
      <p>This deletes your account, journal entries, saved analyses, recommendations and feedback. This cannot be undone.</p>
      <label htmlFor="delete-account-password">Confirm with your current password</label>
      <input id="delete-account-password" type="password" autoComplete="current-password" value={password} onChange={event => setPassword(event.target.value)} required maxLength={72} disabled={busy} autoFocus/>
      {error && <p className="dashboard-alert error" role="alert">{error}</p>}
      <div className="delete-account-actions"><button type="button" disabled={busy} onClick={cancel}>Cancel</button><button className="delete-account-confirm" disabled={busy || !password}>{busy ? "Deleting…" : "Delete my account permanently"}</button></div>
    </form>}
  </div>;
}
