import type { ChaptersResponse, VerifyIntelResponse } from "../types/broker";

export interface TokenResponse {
  token: string;
  identity: string;
}

export async function fetchChapters(): Promise<ChaptersResponse> {
  const response = await fetch("/api/chapters", {
    headers: { Accept: "application/json" },
  });
  if (!response.ok) {
    throw new Error(`Failed to load chapters (${response.status})`);
  }
  return (await response.json()) as ChaptersResponse;
}

export async function fetchVoiceToken(callerId: string): Promise<string> {
  const response = await fetch(
    `/token?caller_id=${encodeURIComponent(callerId)}`,
    { headers: { Accept: "application/json" } },
  );
  if (!response.ok) {
    const detail = await response.json().catch(() => null);
    throw new Error(
      detail && typeof detail.detail === "string"
        ? detail.detail
        : `Token request failed (${response.status})`,
    );
  }
  const data = (await response.json()) as TokenResponse;
  if (!data.token) {
    throw new Error("Token response did not contain a token");
  }
  return data.token;
}

export async function verifyIntelArtifact(params: {
  callerId: string;
  submittedText: string;
  chapterId?: string;
}): Promise<VerifyIntelResponse> {
  const response = await fetch("/api/verify-intel", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      caller_id: params.callerId,
      submitted_text: params.submittedText,
      chapter_id: params.chapterId,
    }),
  });

  const payload = (await response.json().catch(() => null)) as
    | VerifyIntelResponse
    | { detail?: string }
    | null;

  if (!response.ok) {
    const detail =
      payload && typeof payload === "object" && "detail" in payload
        ? String(payload.detail)
        : `Verification failed (${response.status})`;
    throw new Error(detail);
  }

  return payload as VerifyIntelResponse;
}
