"use client";

import { useEffect, useState } from "react";

type User = { name: string; role: string };

export default function LoginPage() {
  const [user, setUser] = useState<User | null>(null);
  const [apiKey, setApiKey] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [checked, setChecked] = useState(false);

  useEffect(() => {
    fetch("/api/session")
      .then((r) => r.json())
      .then((d) => setUser(d.user ?? null))
      .catch(() => {})
      .finally(() => setChecked(true));
  }, []);

  async function signIn(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const res = await fetch("/api/session", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ apiKey }),
      });
      const data = await res.json();
      if (!res.ok) {
        setError(data.error ?? "Sign-in failed. Try again.");
      } else {
        setUser(data.user);
        setApiKey("");
      }
    } catch {
      setError("Could not reach the website's server. Check that it is running.");
    } finally {
      setBusy(false);
    }
  }

  async function signOut() {
    await fetch("/api/session", { method: "DELETE" });
    setUser(null);
  }

  return (
    <main className="login">
      <section className="login-stage" aria-label="About OpsPilot">
        <p className="brand display">OpsPilot AI</p>

        <div>
          <h1 className="headline display">Nothing changes until an engineer approves it.</h1>
          <p className="lede">
            OpsPilot reads the logs and runbooks, proposes a single fix, and waits for your decision.
          </p>
        </div>

        <div className="tag-block">
          <div className="tag-wrap">
            <div className="tag">
              <span className="tag-hole" aria-hidden="true" />
              <h2 className="tag-title display">Awaiting approval</h2>
              <dl className="tag-rows">
                <div>
                  <dt>Action</dt>
                  <dd>Increase pool size</dd>
                </div>
                <div>
                  <dt>New size</dt>
                  <dd>20 to 40</dd>
                </div>
                <div>
                  <dt>Fingerprint</dt>
                  <dd className="mono">2bf700771674</dd>
                </div>
              </dl>
            </div>
          </div>
          <p className="tag-caption">Example from the demo data. Approving needs an engineer account.</p>
        </div>
      </section>

      <section className="login-entry">
        <div className="entry-inner">
          {!checked ? (
            <p className="entry-note">Checking your session</p>
          ) : user ? (
            <>
              <h2 className="entry-title display">You are signed in</h2>
              <p className="who">
                {user.name}
                <span className={`role role-${user.role}`}>{user.role}</span>
              </p>
              <div className="entry-actions">
                <a className="btn" href="/">
                  Open the incident board
                </a>
                <button type="button" className="btn btn-ghost" onClick={signOut}>
                  Sign out
                </button>
              </div>
            </>
          ) : (
            <form onSubmit={signIn} noValidate>
              <h2 className="entry-title display">Sign in</h2>
              <p className="entry-note">Use the API key your administrator gave you.</p>
              <div className="field">
                <label htmlFor="api-key">API key</label>
                <input
                  id="api-key"
                  className="input"
                  type="password"
                  autoComplete="off"
                  value={apiKey}
                  onChange={(e) => setApiKey(e.target.value)}
                />
              </div>
              {error && (
                <p className="form-error" role="alert">
                  {error}
                </p>
              )}
              <button type="submit" className="btn btn-block" disabled={busy || !apiKey}>
                {busy ? "Checking key" : "Sign in"}
              </button>
            </form>
          )}
        </div>
      </section>
    </main>
  );
}