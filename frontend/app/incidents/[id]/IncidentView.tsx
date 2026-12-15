"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import TopBar from "../../components/TopBar";
import { useSession } from "../../lib/session";
import { statusInfo } from "../../lib/status";

type Diagnosis = {
  root_cause: string;
  evidence: string[];
  citations: string[];
  proposed_action: string;
  new_pool_size: number | null;
  risks: string;
  confidence: string;
};
type Proposal = {
  action: string;
  new_pool_size: number;
  fingerprint: string;
  idempotency_key: string;
  risks: string;
};
type Decision = { decision: string; approver: string | null; reason: string | null };
type Execution = { ok: boolean; detail: unknown };
type Incident = {
  incident_id: string;
  status: string;
  waiting_at: string[];
  incident: string | null;
  diagnosis: Diagnosis | null;
  proposal: Proposal | null;
  decision: Decision | null;
  execution: Execution | null;
};
type EventRow = { time: string; event: string; [key: string]: unknown };

const POLL_MS = 5000;

const HEADLINES: Record<string, string> = {
  queued: "OpsPilot is starting",
  investigating: "Investigating",
  executed: "The fix was applied",
  rejected: "Rejected. Nothing changed.",
  escalated: "This one needs a person",
  investigation_failed: "The investigation failed",
  execution_failed: "The fix did not run",
};

function formatTime(iso: string) {
  const d = new Date(iso);
  return Number.isNaN(d.getTime())
    ? iso
    : d.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "medium" });
}

function lineLevel(line: string): "error" | "warning" | "info" {
  if (line.includes(" ERROR ")) return "error";
  if (line.includes(" WARNING ")) return "warning";
  return "info";
}

function executionText(x: Execution): string {
  const d = x.detail;
  if (x.ok && d && typeof d === "object") {
    const r = d as Record<string, unknown>;
    return `Pool size changed from ${String(r.old_pool_size)} to ${String(r.new_pool_size)}`;
  }
  if (typeof d === "string") {
    const larger = d.match(/larger than the current size \((\d+)\)/);
    if (larger) {
      return `Refused: the pool is already ${larger[1]}, and the new size must be larger. Nothing changed.`;
    }
    if (d.includes("must not exceed")) {
      return "Refused: the new size is above the allowed maximum. Nothing changed.";
    }
    if (/Connect|Timeout|reach/i.test(d)) {
      return "The fix service could not be reached. Check the pool before trying again.";
    }
    return `The fix did not run as expected. Check the pool before trying again. (${d})`;
  }
  return "No details were returned.";
}

function describeEvent(e: EventRow): string {
  switch (e.event) {
    case "incident_reported":
      return `Reported by ${String(e.reporter ?? "someone")}`;
    case "incident_started":
      return "Investigation started";
    case "investigation_finished":
      if (e.replay === true) return "Diagnosis ready (recorded run, no live AI call)";
      return e.accepted ? "Diagnosis ready" : "Investigation ended without an accepted diagnosis";
    case "proposal_ready":
      return `Proposal ready: increase pool size to ${String(e.new_pool_size)}`;
    case "approval_refused":
      return `Approval refused: ${String(e.reason)}`;
    case "decision_received":
      return `${String(e.approver)} chose to ${String(e.decision)}`;
    case "execution_started":
      return "Fix started";
    case "execution_finished":
      return e.status === "executed" ? "Fix applied" : "Fix failed";
    case "finished":
      return `Finished: ${String(e.status).replace(/_/g, " ")}`;
    case "investigation_crashed":
      return `Investigation failed: ${String(e.error)}`;
    default:
      return e.event.replace(/_/g, " ");
  }
}

export default function IncidentPage() {
  const { id } = useParams<{ id: string }>();
  const { user } = useSession();
  const [incident, setIncident] = useState<Incident | null>(null);
  const [events, setEvents] = useState<EventRow[]>([]);
  const [missing, setMissing] = useState(false);
  const [problem, setProblem] = useState("");
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [decisionError, setDecisionError] = useState("");
  const [stamped, setStamped] = useState(false);
  const [pool, setPool] = useState<number | null>(null);

  const load = useCallback(async () => {
    try {
      const res = await fetch(`/api/backend/incidents/${id}`, { cache: "no-store" });
      if (res.status === 401) {
        window.location.href = "/login";
        return;
      }
      if (res.status === 404) {
        setMissing(true);
        return;
      }
      if (!res.ok) {
        setProblem("The incident could not be loaded.");
        return;
      }
      setIncident(await res.json());
      setProblem("");
      const ev = await fetch(`/api/backend/incidents/${id}/events`, { cache: "no-store" });
      if (ev.ok) setEvents(await ev.json());
      const sim = await fetch("/api/backend/simulation", { cache: "no-store" });
      if (sim.ok) setPool((await sim.json()).pool_size);
    } catch {
      setProblem("Cannot reach the website's server.");
    }
  }, [id]);

  useEffect(() => {
    load();
    const timer = setInterval(load, POLL_MS);
    return () => clearInterval(timer);
  }, [load]);

  async function decide(decision: "approve" | "reject") {
    if (!incident?.proposal) return;
    setBusy(true);
    setDecisionError("");
    try {
      const res = await fetch(`/api/backend/incidents/${id}/decision`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ fingerprint: incident.proposal.fingerprint, decision }),
      });
      const data = await res.json().catch(() => ({}));
      if (res.ok) {
        setIncident(data);
        setStamped(true);
        setConfirming(false);
        await load();
      } else if (res.status === 409) {
        setDecisionError("This proposal was already decided or has changed. Showing the latest.");
        setConfirming(false);
        await load();
      } else if (res.status === 403) {
        setDecisionError("Only engineers can decide on a fix.");
      } else {
        setDecisionError(typeof data.detail === "string" ? data.detail : "The decision could not be sent.");
      }
    } catch {
      setDecisionError("Cannot reach the website's server.");
    } finally {
      setBusy(false);
    }
  }

  const s = incident ? statusInfo(incident.status) : null;
  const working = s?.tone === "working";
  const p = incident?.proposal ?? null;
  const canDecide = user?.role === "engineer" && incident?.status === "awaiting_approval" && p !== null;
  const poolTooBig = canDecide && p !== null && pool !== null && pool >= p.new_pool_size;
  const replayed = events.some((e) => e.event === "investigation_finished" && e.replay === true);
  const crash = events.find((e) => e.event === "investigation_crashed");

  let headline = "";
  if (incident) {
    headline =
      incident.status === "awaiting_approval"
        ? canDecide
          ? "Waiting for your decision"
          : "Waiting for an engineer"
        : HEADLINES[incident.status] ?? s?.label ?? "Incident";
  }

  return (
    <>
      <TopBar user={user} />
      <main className="incident">
        <Link href="/" className="crumbs">
          Back to the incident board
        </Link>

        {missing ? (
          <>
            <h1 className="incident-title display">Incident not found</h1>
            <p className="incident-reported">No incident has the ID {id}. Check the address, or go back to the board.</p>
          </>
        ) : !incident || !s ? (
          <p className="entry-note">{problem || "Loading the incident"}</p>
        ) : (
          <>
            <p className="incident-id mono">{incident.incident_id}</p>
            <h1 className="incident-title display">{headline}</h1>
            <p className="incident-reported">{incident.incident}</p>

            {replayed && (
              <p className="note-replay">
                This diagnosis was replayed from a recorded run. No live AI call was made for this incident.
              </p>
            )}
            {problem && (
              <p className="form-error" role="alert">
                {problem}
              </p>
            )}

            <div className="incident-grid">
              <div className="case">
                {incident.diagnosis && (
                  <>
                    <section>
                      <h2 className="display">What went wrong</h2>
                      <p className="root-cause">{incident.diagnosis.root_cause}</p>
                      <p className="confidence">
                        The AI rates its own confidence as {incident.diagnosis.confidence}. That is its opinion, not a
                        measured accuracy.
                      </p>
                    </section>

                    <section>
                      <h2 className="display">Evidence</h2>
                      <ul className="evidence">
                        {incident.diagnosis.evidence.map((line, i) => (
                          <li key={i} className={`ev-line mono ${lineLevel(line)}`}>
                            {line}
                          </li>
                        ))}
                      </ul>
                    </section>

                    <section>
                      <h2 className="display">Runbook sources</h2>
                      <ul className="sources">
                        {incident.diagnosis.citations.map((c) => {
                          const [doc, ...rest] = c.split(" > ");
                          return (
                            <li key={c}>
                              <span className="source-doc">{doc}</span>
                              {rest.length > 0 && <span>, section {rest.join(" > ")}</span>}
                            </li>
                          );
                        })}
                      </ul>
                    </section>
                  </>
                )}

                <section>
                  <h2 className="display">History</h2>
                  <ul className="history">
                    {events.map((e, i) => (
                      <li key={i}>
                        <time dateTime={e.time}>{formatTime(e.time)}</time>
                        <span>{describeEvent(e)}</span>
                      </li>
                    ))}
                  </ul>
                </section>
              </div>

              <aside className="aside">
                {working ? (
                  <div className="progress">
                    <p>
                      OpsPilot is reading the logs and runbooks. This page updates by itself, so you can leave it open.
                    </p>
                  </div>
                ) : (
                  <div className={`tag-wrap${stamped ? " stamp" : ""}`}>
                    <div className={`tag tag-${s.tone}`}>
                      <span className="tag-hole" aria-hidden="true" />
                      <h2 className="tag-title display">{s.label}</h2>

                      {p ? (
                        <dl className="tag-rows">
                          <div>
                            <dt>Action</dt>
                            <dd>{p.action === "increase_pool_size" ? "Increase pool size" : p.action}</dd>
                          </div>
                          <div>
                            <dt>New size</dt>
                            <dd>{p.new_pool_size}</dd>
                          </div>
                          <div>
                            <dt>Fingerprint</dt>
                            <dd className="mono">{p.fingerprint}</dd>
                          </div>
                          {incident.decision && (
                            <div>
                              <dt>Decision</dt>
                              <dd>
                                {incident.decision.decision === "approve" ? "Approved" : "Rejected"} by{" "}
                                {incident.decision.approver ?? "unknown"}
                              </dd>
                            </div>
                          )}
                          {incident.execution && (
                            <div>
                              <dt>Result</dt>
                              <dd>{executionText(incident.execution)}</dd>
                            </div>
                          )}
                        </dl>
                      ) : (
                        <p className="tag-text">
                          {incident.status === "investigation_failed" && crash
                            ? String(crash.error)
                            : "No change was proposed."}
                        </p>
                      )}

                      {p && <p className="tag-risk">Risks: {p.risks}</p>}
                      {poolTooBig && (
                        <p className="tag-warn">
                          The pool is already {pool}, so this fix would be refused. You can still reject it.
                        </p>
                      )}

                      {canDecide &&
                        (confirming ? (
                          <div className="tag-confirm">
                            <p>Approve raising the pool to {p!.new_pool_size}? This runs the fix.</p>
                            <button type="button" className="btn" disabled={busy} onClick={() => decide("approve")}>
                              {busy ? "Sending" : "Yes, approve"}
                            </button>
                            <button
                              type="button"
                              className="btn btn-ghost"
                              disabled={busy}
                              onClick={() => setConfirming(false)}
                            >
                              Cancel
                            </button>
                          </div>
                        ) : (
                          <div className="tag-actions">
                            <button type="button" className="btn" disabled={busy || poolTooBig} onClick={() => setConfirming(true)}>
                              Approve
                            </button>
                            <button type="button" className="btn btn-ghost" disabled={busy} onClick={() => decide("reject")}>
                              Reject
                            </button>
                          </div>
                        ))}

                      {!canDecide && incident.status === "awaiting_approval" && (
                        <p className="tag-risk">Only engineers can decide on this fix.</p>
                      )}
                      {decisionError && (
                        <p className="tag-error" role="alert">
                          {decisionError}
                        </p>
                      )}
                    </div>
                  </div>
                )}
              </aside>
            </div>
          </>
        )}
      </main>
    </>
  );
}