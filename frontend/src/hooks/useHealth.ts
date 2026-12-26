import { useCallback, useEffect, useRef, useState } from "react";

import { fetchHealth } from "../services/api";
import type { HealthResponse } from "../types/broker";

const HEALTH_POLL_INTERVAL_MS = 30_000;

export function useHealth() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  const refresh = useCallback(async () => {
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    try {
      const data = await fetchHealth(controller.signal);
      if (abortRef.current !== controller) return;
      setHealth(data);
      setError(null);
    } catch (caught) {
      if (controller.signal.aborted || abortRef.current !== controller) return;
      setHealth(null);
      setError(caught instanceof Error ? caught.message : String(caught));
    }
  }, []);

  useEffect(() => {
    void refresh();
    const id = window.setInterval(() => {
      void refresh();
    }, HEALTH_POLL_INTERVAL_MS);
    return () => {
      window.clearInterval(id);
      abortRef.current?.abort();
    };
  }, [refresh]);

  return { health, error };
}
