"use client";

import Link from "next/link";
import type { User } from "../lib/session";

export default function TopBar({ user }: { user: User | null }) {
  async function signOut() {
    await fetch("/api/session", { method: "DELETE" });
    window.location.href = "/login";
  }

  return (
    <header className="topbar">
      <Link href="/" className="topbar-brand display">
        OpsPilot AI
      </Link>
      {user && (
        <div className="topbar-user">
          <span>{user.name}</span>
          <span className={`role role-${user.role}`}>{user.role}</span>
          <button type="button" className="btn btn-ghost btn-small" onClick={signOut}>
            Sign out
          </button>
        </div>
      )}
    </header>
  );
}