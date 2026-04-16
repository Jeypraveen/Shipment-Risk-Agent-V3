import { supabase } from "@/lib/supabase";
import type {
  HealthResponse,
  ShipmentsResponse,
  AssessmentResponse,
  AssessRequest,
  CreateShipmentRequest,
  ShipmentSensitiveInfo,
  ShipmentSensitiveUpsertRequest,
  AsyncAssessRequest,
  AssessJobResponse,
  AsyncAssessAcceptedResponse,
} from "@/types/shipment";
import type { AuthMeResponse } from "@/types/auth";

export interface CreateShipmentResponse {
  shipment: unknown;
  message: string;
}

const BASE_URL =
  (import.meta.env.VITE_API_BASE_URL as string | undefined) || "http://127.0.0.1:8000";

async function authHeaders(includeJson = true): Promise<Record<string, string>> {
  const headers: Record<string, string> = {};

  if (includeJson) {
    headers["Content-Type"] = "application/json";
  }

  const {
    data: { session },
  } = await supabase.auth.getSession();

  if (session?.access_token) {
    headers["Authorization"] = `Bearer ${session.access_token}`;
  }

  return headers;
}

async function handleResponse<T>(res: Response): Promise<T> {
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    const detail = body?.detail;
    const message =
      typeof detail === "string"
        ? detail
        : detail?.detail || detail?.error || `Error ${res.status}`;

    throw {
      status: res.status,
      message,
      detail: body?.detail,
    };
  }

  return res.json() as Promise<T>;
}

export async function fetchHealth(): Promise<HealthResponse> {
  const res = await fetch(`${BASE_URL}/health`, {
    headers: await authHeaders(false),
  });

  return handleResponse<HealthResponse>(res);
}

export async function fetchShipments(): Promise<ShipmentsResponse> {
  const res = await fetch(`${BASE_URL}/shipments`, {
    headers: await authHeaders(false),
  });

  return handleResponse<ShipmentsResponse>(res);
}

export async function assessShipment(req: AssessRequest): Promise<AssessmentResponse> {
  const res = await fetch(`${BASE_URL}/assess`, {
    method: "POST",
    headers: await authHeaders(true),
    body: JSON.stringify(req),
  });

  return handleResponse<AssessmentResponse>(res);
}

export async function createShipment(
  req: CreateShipmentRequest
): Promise<CreateShipmentResponse> {
  const res = await fetch(`${BASE_URL}/shipments`, {
    method: "POST",
    headers: await authHeaders(true),
    body: JSON.stringify(req),
  });

  return handleResponse<CreateShipmentResponse>(res);
}

export async function fetchMe(): Promise<AuthMeResponse> {
  const res = await fetch(`${BASE_URL}/auth/me`, {
    headers: await authHeaders(false),
  });

  return handleResponse<AuthMeResponse>(res);
}

export async function fetchShipmentSensitiveInfo(
  shipmentId: string
): Promise<ShipmentSensitiveInfo> {
  const res = await fetch(`${BASE_URL}/shipments/${shipmentId}/sensitive`, {
    headers: await authHeaders(false),
  });

  return handleResponse<ShipmentSensitiveInfo>(res);
}

export async function updateShipmentSensitiveInfo(
  shipmentId: string,
  req: ShipmentSensitiveUpsertRequest
): Promise<ShipmentSensitiveInfo> {
  const res = await fetch(`${BASE_URL}/shipments/${shipmentId}/sensitive`, {
    method: "PUT",
    headers: await authHeaders(true),
    body: JSON.stringify(req),
  });

  return handleResponse<ShipmentSensitiveInfo>(res);
}

export async function assessShipmentAsync(
  req: AsyncAssessRequest,
  idempotencyKey?: string
): Promise<AsyncAssessAcceptedResponse> {
  const headers = await authHeaders(true);

  if (idempotencyKey) {
    headers["Idempotency-Key"] = idempotencyKey;
  }

  const res = await fetch(`${BASE_URL}/assess/async`, {
    method: "POST",
    headers,
    body: JSON.stringify(req),
  });

  return handleResponse<AsyncAssessAcceptedResponse>(res);
}

export async function fetchAssessJob(jobId: string): Promise<AssessJobResponse> {
  const res = await fetch(`${BASE_URL}/jobs/${jobId}`, {
    headers: await authHeaders(false),
  });

  return handleResponse<AssessJobResponse>(res);
}
