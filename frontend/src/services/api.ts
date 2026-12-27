import type {
  CallerMemoryResponse,
  ChaptersResponse,
  HealthResponse,
  RotateIdentityResponse,
  SessionStatusResponse,
  StageEscrowResponse,
  StoryPackSummary,
  VerifyIntelResponse,
} from "../types/broker";

export interface TokenResponse {
  token: string;
  identity: string;
  ui_token: string;
  ui_token_expires_at: number;
}

export async function fetchChapters(
  signal?: AbortSignal,
): Promise<ChaptersResponse> {
  const response = await fetch("/api/chapters", {
    headers: { Accept: "application/json" },
    signal,
  });
  if (!response.ok) {
    throw new Error(`Failed to load chapters (${response.status})`);
  }
  return (await response.json()) as ChaptersResponse;
}

export async function fetchHealth(
  signal?: AbortSignal,
): Promise<HealthResponse> {
  const response = await fetch("/health", {
    headers: { Accept: "application/json" },
    signal,
  });
  if (!response.ok) {
    throw new Error(`Health check failed (${response.status})`);
  }
  return (await response.json()) as HealthResponse;
}

export async function fetchSessionStatus(
  callerId: string,
  chapterId?: string,
  signal?: AbortSignal,
): Promise<SessionStatusResponse> {
  const params = new URLSearchParams({ caller_id: callerId });
  if (chapterId) params.set("chapter_id", chapterId);
  const response = await fetch(`/api/session-status?${params.toString()}`, {
    headers: { Accept: "application/json" },
    signal,
  });
  if (!response.ok) {
    throw new Error(`Session status failed (${response.status})`);
  }
  return (await response.json()) as SessionStatusResponse;
}

export async function fetchVoiceToken(callerId: string): Promise<TokenResponse> {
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
  const data = (await response.json()) as Partial<TokenResponse>;
  if (!data.token) {
    throw new Error("Token response did not contain a token");
  }
  if (!data.ui_token) {
    throw new Error("Token response did not contain a ui_token");
  }
  return {
    token: data.token,
    identity: data.identity ?? callerId,
    ui_token: data.ui_token,
    ui_token_expires_at:
      typeof data.ui_token_expires_at === "number"
        ? data.ui_token_expires_at
        : 0,
  };
}

export async function verifyIntelArtifact(params: {
  callerId: string;
  submittedText: string;
  chapterId?: string;
  signal?: AbortSignal;
}): Promise<VerifyIntelResponse> {
  const response = await fetch("/api/verify-intel", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      caller_id: params.callerId,
      submitted_text: params.submittedText,
      chapter_id: params.chapterId,
    }),
    signal: params.signal,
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

export async function fetchCallerMemory(
  callerId: string,
  chapterId: string,
  storyId?: string | null,
  signal?: AbortSignal,
): Promise<CallerMemoryResponse> {
  const params = new URLSearchParams({
    caller_id: callerId,
    chapter_id: chapterId,
  });
  if (storyId) params.set("story_id", storyId);
  const response = await fetch(`/api/caller-memory?${params.toString()}`, {
    headers: { Accept: "application/json" },
    signal,
  });
  if (!response.ok) {
    throw new Error(`Caller memory failed (${response.status})`);
  }
  return (await response.json()) as CallerMemoryResponse;
}

export async function rotateCallerIdentity(params: {
  previousCallerId: string;
  chapterId: string;
  signal?: AbortSignal;
}): Promise<RotateIdentityResponse> {
  const response = await fetch("/api/caller-identity/rotate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      previous_caller_id: params.previousCallerId,
      chapter_id: params.chapterId,
    }),
    signal: params.signal,
  });
  const payload = (await response.json().catch(() => null)) as
    | RotateIdentityResponse
    | { detail?: string }
    | null;
  if (!response.ok) {
    const detail =
      payload && typeof payload === "object" && "detail" in payload
        ? String(payload.detail)
        : `Identity rotation failed (${response.status})`;
    throw new Error(detail);
  }
  return payload as RotateIdentityResponse;
}

export async function generateCustomStory(params: {
  chapterId: string;
  callerId: string;
  promptSeed: string;
  signal?: AbortSignal;
}): Promise<StoryPackSummary> {
  const response = await fetch("/api/custom-story", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      chapter_id: params.chapterId,
      caller_id: params.callerId,
      prompt_seed: params.promptSeed,
    }),
    signal: params.signal,
  });

  const payload = (await response.json().catch(() => null)) as
    | StoryPackSummary
    | { detail?: string }
    | null;

  if (!response.ok) {
    const detail =
      payload && typeof payload === "object" && "detail" in payload
        ? String(payload.detail)
        : `Story generation failed (${response.status})`;
    throw new Error(detail);
  }

  return payload as StoryPackSummary;
}

export async function stageEscrow(params: {
  callSid: string;
  callerId: string;
  uiToken: string;
  amountUsd: number;
  rail?: "escrow" | "wire" | "crypto" | "cash";
  idempotencyKey: string;
  signal?: AbortSignal;
}): Promise<StageEscrowResponse> {
  const response = await fetch("/api/deal/stage-escrow", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "Idempotency-Key": params.idempotencyKey,
    },
    body: JSON.stringify({
      call_sid: params.callSid,
      caller_id: params.callerId,
      ui_token: params.uiToken,
      amount_usd: params.amountUsd,
      rail: params.rail ?? "escrow",
    }),
    signal: params.signal,
  });

  const payload = (await response.json().catch(() => null)) as
    | StageEscrowResponse
    | { detail?: string }
    | null;

  if (!response.ok) {
    const detail =
      payload && typeof payload === "object" && "detail" in payload
        ? String(payload.detail)
        : `Escrow staging failed (${response.status})`;
    throw new Error(detail);
  }

  return payload as StageEscrowResponse;
}
