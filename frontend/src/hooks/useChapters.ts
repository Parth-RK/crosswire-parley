import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { fetchChapters } from "../services/api";
import type { ChapterSummary, Difficulty } from "../types/broker";

export const DIFFICULTY_ORDER: Difficulty[] = ["EASY", "MEDIUM", "HARD", "HELL"];

export function useChapters() {
  const [chapters, setChapters] = useState<ChapterSummary[]>([]);
  const [activeChapterId, setActiveChapterId] = useState<string>("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  const load = useCallback(async () => {
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    setLoading(true);
    setError(null);

    try {
      const res = await fetchChapters(controller.signal);
      if (abortRef.current !== controller) return;
      if (!res.chapters.length) {
        setChapters([]);
        setActiveChapterId("");
        setError("Server returned no chapters.");
        return;
      }
      setChapters(res.chapters);
      setActiveChapterId((current) => {
        if (current && res.chapters.some((item) => item.chapter_id === current)) {
          return current;
        }
        return res.default_chapter_id || res.chapters[0].chapter_id;
      });
    } catch (caught) {
      if (controller.signal.aborted || abortRef.current !== controller) return;
      setError(
        caught instanceof Error ? caught.message : "Failed to load chapters.",
      );
    } finally {
      if (abortRef.current === controller) {
        setLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    void load();
    return () => {
      abortRef.current?.abort();
    };
  }, [load]);

  const activeChapter = useMemo(
    () =>
      chapters.find((item) => item.chapter_id === activeChapterId) ??
      chapters[0] ??
      null,
    [chapters, activeChapterId],
  );

  return {
    chapters,
    activeChapter,
    activeChapterId: activeChapter?.chapter_id ?? "",
    setActiveChapterId,
    loading,
    error,
    retry: load,
  };
}
