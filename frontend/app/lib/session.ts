"use client";

import { useEffect, useState } from "react";

export type User = { name: string; role: string };

export function useSession() {
  const [user, setUser] = useState<User | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    fetch("/api/session")
      .then((r) => r.json())
      .then((d) => {
        if (d.user) setUser(d.user);
        else if (d.error) setError(d.error);
        else window.location.href = "/login";
      })
      .catch(() => setError("website_unreachable"));
  }, []);

  return { user, error };
}