"use client";

import { FormEvent, useEffect, useState } from "react";
import { apiGet, apiPost, apiPut, AUTH_EVENT, clearToken, saveToken } from "@/lib/api";

import { Card, Group, Notice, PasswordField, Spinner, field, plain, strong } from "@/components/ui";

const reason = (exc: unknown) => (exc instanceof Error ? exc.message : "The request failed.");

export function ManageAccount() {
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [name, setName] = useState("");
  const [message, setMessage] = useState("");
  const [ok, setOk] = useState(true);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    apiGet<{ name?: string | null }>("/auth/me").then((me) => setName(me.name || "")).catch(() => undefined);
  }, []);

  async function run(action: () => Promise<string>) {
    setMessage("");
    setBusy(true);
    try {
      setOk(true);
      setMessage(await action());
    } catch (exc) {
      setOk(false);
      setMessage(reason(exc));
    } finally {
      setBusy(false);
    }
  }

  const changePassword = () => run(async () => {
    const result = await apiPost<{ token: string }>("/auth/password/change", { current_password: current, new_password: next });
    saveToken(result.token);
    setCurrent("");
    setNext("");
    return "Password changed. Other devices are signed out.";
  });
  const saveName = () => run(async () => {
    const result = await apiPut<{ name: string | null }>("/auth/profile", { name: name.trim() || null });
    setName(result.name || "");
    window.dispatchEvent(new Event(AUTH_EVENT)); // the top bar and account card reload the name
    return result.name ? "Name saved." : "Name removed. Your email is shown instead.";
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
    <Card title="Manage account" hint="These actions apply to the account you are signed in to.">
      <Group label="Your name">
        <input type="text" autoComplete="name" maxLength={60} aria-label="Your name" value={name} onChange={(event) => setName(event.target.value)} className={field} placeholder="Name shown at the top of every page" />
        <button className={plain} disabled={busy} onClick={saveName}>{busy ? <Spinner /> : "Save name"}</button>
      </Group>
      <Group label="Password">
        <PasswordField value={current} onChange={setCurrent} placeholder="Current password" autoComplete="current-password" />
        <PasswordField value={next} onChange={setNext} placeholder="New password, 10+ characters" autoComplete="new-password" />
        <button className={plain} disabled={busy} onClick={changePassword}>{busy ? <Spinner /> : "Change password"}</button>
      </Group>
      <Group label="Your data and email">
        <div className="grid gap-2 sm:grid-cols-2">
          <button className={plain} disabled={busy} onClick={exportData}>Download my data</button>
          <button className={plain} disabled={busy} onClick={verify}>Send email confirmation</button>
        </div>
      </Group>
      <Group label="Sessions">
        <div className="grid gap-2 sm:grid-cols-2">
          <button className={plain} disabled={busy} onClick={signOut}>Sign out</button>
          <button className={plain} disabled={busy} onClick={signOutAll}>Sign out everywhere</button>
        </div>
      </Group>
      <div className="grid gap-2 rounded-xl border border-danger/40 bg-danger/5 p-4">
        <p className="text-sm font-medium text-danger">Delete account</p>
        <p className="text-xs text-slate-400">Removes the account and its saved projects. Enter your current password above first. This cannot be undone.</p>
        <button className="rounded-full border border-danger/60 px-4 py-2 text-sm text-danger hover:bg-danger/10 disabled:opacity-60" disabled={busy} onClick={remove}>
          Delete account
        </button>
      </div>
      <Notice text={message} ok={ok} />
    </Card>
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
  const [again, setAgain] = useState("");
  const [message, setMessage] = useState("");
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (password !== again) {
      setMessage("The two passwords do not match.");
      return;
    }
    try {
      await apiPost("/auth/password/reset", { token, password });
      setPassword("");
      setAgain("");
      clearToken();
      setMessage("Password set. Sign in on the account page.");
    } catch (exc) {
      setMessage(reason(exc));
    }
  }
  return (
    <form onSubmit={submit} method="post" className="grid max-w-md gap-2">
      <h1 className="font-display text-3xl">Choose a new password</h1>
      <PasswordField value={password} onChange={setPassword} placeholder="New password, 10+ characters" autoComplete="new-password" />
      <PasswordField value={again} onChange={setAgain} placeholder="Type the new password again" autoComplete="new-password" />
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
