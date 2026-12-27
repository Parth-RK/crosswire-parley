import { useCallback, useState } from "react";

const STORAGE_KEY = "the-broker.caller-id";

function generateCallerId(): string {
  return typeof crypto.randomUUID === "function"
    ? `browser-${crypto.randomUUID()}`
    : `browser-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

function readOrCreateCallerId(): string {
  try {
    const existing = window.localStorage.getItem(STORAGE_KEY);
    if (existing) return existing;
    const created = generateCallerId();
    window.localStorage.setItem(STORAGE_KEY, created);
    return created;
  } catch {
    return generateCallerId();
  }
}

export function useCallerId() {
  const [callerId, setCallerId] = useState<string>(readOrCreateCallerId);

  const applyCallerId = useCallback((nextId: string) => {
    const cleaned = nextId.trim();
    if (!cleaned) return "";
    try {
      window.localStorage.setItem(STORAGE_KEY, cleaned);
    } catch {
      // Ignore storage errors in private browsing modes.
    }
    setCallerId(cleaned);
    return cleaned;
  }, []);

  const rotateCallerId = useCallback(() => {
    try {
      window.localStorage.removeItem(STORAGE_KEY);
    } catch {
      // Ignore storage errors in private browsing modes.
    }
    const next = readOrCreateCallerId();
    setCallerId(next);
    return next;
  }, []);

  return { callerId, applyCallerId, rotateCallerId };
}
