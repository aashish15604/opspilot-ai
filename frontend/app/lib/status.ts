export type Tone = "waiting" | "done" | "stopped" | "working" | "failed";

const STATUS: Record<string, { label: string; tone: Tone }> = {
  queued: { label: "Queued", tone: "working" },
  investigating: { label: "Investigating", tone: "working" },
  awaiting_approval: { label: "Awaiting approval", tone: "waiting" },
  executed: { label: "Fix applied", tone: "done" },
  rejected: { label: "Rejected", tone: "stopped" },
  escalated: { label: "Needs a person", tone: "stopped" },
  investigation_failed: { label: "Investigation failed", tone: "failed" },
  execution_failed: { label: "Fix failed", tone: "failed" },
};

export function statusInfo(status: string | null | undefined): { label: string; tone: Tone } {
  return STATUS[status ?? ""] ?? { label: status ?? "Unknown", tone: "working" };
}