"use client";

import { FormEvent, useEffect, useState } from "react";
import { apiGet, apiPost, clearToken, saveToken } from "@/lib/api";

const field = "rounded-lg border border-line bg-panel px-3 py-2";
const plain = "rounded-full border border-line px-4 py-2 text-sm";
const strong = "rounded-full bg-tide px-4 py-2 text-sm font-semibold text-on-accent";

const reason = (exc: unknown) => (exc instanceof Error ? exc.message : "The request failed.");

export function ManageAccount() {
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [message, setMessage] = useState("");

  async function run(action: () => Promise<string>) {
    setMessage("");
    try {
      setMessage(await action());
    } catch (exc) {
      setMessage(reason(exc));
    }
  }

  const changePassword = () => run(async () => {
    const result = await apiPost<{ token: string }>("/auth/password/change", { current_password: current, new_password: next });
    saveToken(result.token);
    setCurrent("");
    setNext("");
    return "Password changed. Other devices are signed out.";
  });
  const verify = () => run(async () => {
    await apiPost("/auth/verify/request", {});
    return "Confirmation email sent.";
  });
  const signOut = () => run(async () => {
    clearToken();
    return "Signed out of this browser.";
  });
  const signOutAll = () => run(async () => {
    await apiPost("/auth/logout-all", {});
    clearToken();
    return "Signed out everywhere.";
  });
  const exportData = () => run(async () => {
    const data = await apiGet<unknown>("/account/export");
    const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = "oncotarget-account.json";
    anchor.click();
    URL.revokeObjectURL(url);
    return "Account data downloaded.";
  });
  const remove = () => run(async () => {
    if (!window.confirm("Delete this account and its saved projects? A Stripe subscription is cancelled at once. This cannot be undone.")) return "";
    await apiPost("/account/delete", { password: current });
    clearToken();
    setCurrent("");
    return "Account deleted.";
  });

  return (
    <div className="mt-8 grid max-w-md gap-2 border-t border-line pt-6">
      <h2 className="font-display text-xl">Manage account</h2>
      <p className="text-xs text-slate-400">Sign in first.</p>
      <input type="password" value={current} onChange={(event) => setCurrent(event.target.value)} className={field} placeholder="Current password" />
      <input type="password" value={next} onChange={(event) => setNext(event.target.value)} className={field} placeholder="New password, 10+ characters" />
      <button className={plain} onClick={changePassword}>Change password</button>
      <button className={plain} onClick={verify}>Send email confirmation</button>
      <button className={plain} onClick={exportData}>Download my data</button>
      <button className={plain} onClick={signOut}>Sign out</button>
      <button className={plain} onClick={signOutAll}>Sign out everywhere</button>
      <button className="rounded-full border border-danger/60 px-4 py-2 text-sm text-danger" onClick={remove}>Delete account (needs current password)</button>
      {message && <p className="text-sm">{message}</p>}
    </div>
  );
}

export function ForgotPassword() {
  const [email, setEmail] = useState("");
  const [message, setMessage] = useState("");
  async function submit(event: FormEvent) {
    event.preventDefault();
    try {
      setMessage((await apiPost<{ message: string }>("/auth/password/forgot", { email })).message);
    } catch (exc) {
      setMessage(reason(exc));
    }
  }
  return (
    <form onSubmit={submit} className="grid max-w-md gap-2">
      <h1 className="font-display text-3xl">Reset password</h1>
      <input value={email} onChange={(event) => setEmail(event.target.value)} className={field} placeholder="Email" />
      <button className={strong}>Send reset link</button>
      {message && <p className="text-sm">{message}</p>}
    </form>
  );
}

// The link token is read once and then dropped from the address bar.
function useLinkToken(): string {
  const [token, setToken] = useState("");
  useEffect(() => {
    const found = new URLSearchParams(window.location.search).get("token");
    if (!found) return;
    setToken(found);
    window.history.replaceState(null, "", window.location.pathname);
  }, []);
  return token;
}

export function ResetPassword() {
  const token = useLinkToken();
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState("");
  async function submit(event: FormEvent) {
    event.preventDefault();
    try {
      await apiPost("/auth/password/reset", { token, password });
      clearToken();
      setMessage("Password set. Sign in on the account page.");
    } catch (exc) {
      setMessage(reason(exc));
    }
  }
  return (
    <form onSubmit={submit} className="grid max-w-md gap-2">
      <h1 className="font-display text-3xl">Choose a new password</h1>
      <input type="password" value={password} onChange={(event) => setPassword(event.target.value)} className={field} placeholder="New password, 10+ characters" />
      <button disabled={!token} className={`${strong} disabled:opacity-60`}>Set password</button>
      {!token && <p className="text-sm text-slate-400">Open this page from the link in the reset email.</p>}
      {message && <p className="text-sm">{message}</p>}
    </form>
  );
}

export function VerifyEmail() {
  const token = useLinkToken();
  const [message, setMessage] = useState("");
  // A button, so mail scanners that open links do not use them up.
  async function confirm() {
    try {
      await apiPost("/auth/verify/confirm", { token });
      setMessage("Email confirmed.");
    } catch (exc) {
      setMessage(reason(exc));
    }
  }
  return (
    <div className="grid max-w-md gap-2">
      <h1 className="font-display text-3xl">Confirm your email</h1>
      <button disabled={!token} className={`${strong} disabled:opacity-60`} onClick={confirm}>Confirm email</button>
      {!token && <p className="text-sm text-slate-400">Open this page from the link in the confirmation email.</p>}
      {message && <p className="text-sm">{message}</p>}
    </div>
  );
}
