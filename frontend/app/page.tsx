"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import TopBar from "./components/TopBar";
import { useSession } from "./lib/session";
import { statusInfo } from "./lib/status";

type Incident = {
  incident_id: string;
  status: string;
  reported_at: string;
  description: string | null;
};

type Simulation = {
  pool_size: number;
  active_connections: number;
  pool_at_maximum: boolean;
  db_cpu_percent: number;
  demo_mode: boolean;
};

const POLL_MS = 5000;

function formatTime(iso: string) {
  const d = new Date(iso);
  return Number.isNaN(d.getTime())
    ? iso
    : d.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}

export default function Board() {
  const { user, error: sessionError } = useSession();
  const [incidents, setIncidents] = useState<Incident[] | null>(null);
  const [sim, setSim] = useState<Simulation | null>(null);
  const [problem, setProblem] = useState("");
  const [text, setText] = useState("");
  const [formError, setFormError] = useState("");
  const [busy, setBusy] = useState(false);
  const [resetting, setResetting] = useState(false);

  const load = useCallback(async () => {
    try {
      const res = await fetch("/api/backend/incidents", { cache: "no-store" });
      if (res.status === 401) {
        window.location.href = "/login";
        return;
      }
      if (!res.ok) {
        const d = await res.json().catch(() => ({}));
        setProblem(typeof d.detail === "string" ? d.detail : "The incident list could not be loaded.");
        return;
      }
      setIncidents(await res.json());
      setProblem("");
      const simRes = await fetch("/api/backend/simulation", { cache: "no-store" });
      if (simRes.ok) setSim(await simRes.json());
    } catch {
      setProblem("Cannot reach the website's server.");
    }
  }, []);

  useEffect(() => {
    load();
    const timer = setInterval(load, POLL_MS);
    return () => clearInterval(timer);
  }, [load]);

  async function report(e: React.FormEvent) {
    e.preventDefault();
    const description = text.trim();
    if (description.length < 10) {
      setFormError("Add a little more detail: at least 10 characters.");
      return;
    }
    setBusy(true);
    setFormError("");
    try {
      const res = await fetch("/api/backend/incidents", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ description }),
      });
      if (!res.ok) {
        const d = await res.json().catch(() => ({}));
        setFormError(typeof d.detail === "string" ? d.detail : "The incident could not be reported.");
      } else {
        setText("");
        await load();
      }
    } catch {
      setFormError("Cannot reach the website's server.");
    } finally {
      setBusy(false);
    }
  }

  async function resetSimulation() {
    setResetting(true);
    try {
      const res = await fetch("/api/backend/simulation/reset", { method: "POST" });
      if (res.ok) setSim(await res.json());
    } finally {
      setResetting(false);
    }
  }

  const canReport = user?.role === "engineer";
  const waiting = incidents?.filter((i) => i.status === "awaiting_approval").length ?? 0;
  const shownProblem =
    problem ||
    (sessionError ? "The OpsPilot API is not reachable. Start it on port 8000, then reload." : "");

  let headline = "Incident board";
  if (incidents !== null) {
    headline = waiting > 0 ? `${waiting} waiting for approval` : "Nothing waiting for approval";
  }

  return (
    <>
      <TopBar user={user} />
      <main className="board">
        <h1 className="board-title display">{headline}</h1>
        <p className="board-sub">Every fix needs an engineer&apos;s decision before anything changes.</p>

        {sim && (
          <section className="plant" aria-label="Simulated payment service">
            <div className="plant-head">
              <h2 className="display">Payment service (simulated)</h2>
              {canReport && sim.demo_mode && (
                <button
                  type="button"
                  className="btn btn-ghost btn-small"
                  onClick={resetSimulation}
                  disabled={resetting}
                >
                  {resetting ? "Resetting" : "Reset simulation"}
                </button>
              )}
            </div>
            <div
              className="pool"
              role="img"
              aria-label={`${sim.active_connections} of ${sim.pool_size} connections in use`}
            >
              {Array.from({ length: sim.pool_size }, (_, n) => (
                <span
                  key={n}
                  className={
                    n < sim.active_connections ? (sim.pool_at_maximum ? "slot full" : "slot used") : "slot"
                  }
                />
              ))}
            </div>
            <p className="plant-text">
              Connection pool: {sim.active_connections} of {sim.pool_size} in use.{" "}
              {sim.pool_at_maximum
                ? "The pool is at its maximum, so new requests wait and fail."
                : "There is room for new requests."}{" "}
              Database CPU is {sim.db_cpu_percent}%.
            </p>
          </section>
        )}

        {canReport ? (
          <form className="report" onSubmit={report} noValidate>
            <label htmlFor="what">What is failing?</label>
            <div className="report-row">
              <input
                id="what"
                className="input"
                value={text}
                maxLength={2000}
                onChange={(e) => setText(e.target.value)}
                placeholder="For example: the payment service returns HTTP 500 errors"
              />
              <button className="btn" type="submit" disabled={busy}>
                {busy ? "Reporting" : "Report incident"}
              </button>
            </div>
            {formError && (
              <p className="form-error" role="alert">
                {formError}
              </p>
            )}
          </form>
        ) : user ? (
          <p className="board-note">
            This is a viewer account. You can read incidents, but only engineers can report them or decide on fixes.
          </p>
        ) : null}

        <section aria-labelledby="ledger-title">
          <h2 id="ledger-title" className="ledger-title display">
            Incidents
          </h2>

          {shownProblem && (
            <p className="form-error" role="alert">
              {shownProblem}
            </p>
          )}

          {incidents && incidents.length === 0 && (
            <p className="empty">
              {canReport
                ? "No incidents yet. Describe a failure above and OpsPilot starts investigating."
                : "No incidents have been reported yet."}
            </p>
          )}

          {incidents && incidents.length > 0 && (
            <ul className="ledger">
              {incidents.map((i) => {
                const s = statusInfo(i.status);
                return (
                  <li key={i.incident_id}>
                    <Link href={`/incidents/${i.incident_id}`} className={`ledger-row tone-${s.tone}`}>
                      <span className="lamp" aria-hidden="true" />
                      <span className="ledger-status display">{s.label}</span>
                      <span className="ledger-desc">{i.description ?? "No description"}</span>
                      <span className="ledger-id mono">{i.incident_id}</span>
                      <time className="ledger-time" dateTime={i.reported_at}>
                        {formatTime(i.reported_at)}
                      </time>
                    </Link>
                  </li>
                );
              })}
            </ul>
          )}
        </section>
      </main>
    </>
  );
}