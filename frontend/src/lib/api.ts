import type { HealthResponse, ShipmentsResponse, AssessmentResponse, AssessRequest, CreateShipmentRequest, CreateShipmentResponse } from "@/types/shipment";

const BASE_URL = (import.meta.env.VITE_API_BASE_URL as string | undefined) || "http://127.0.0.1:8000";

async function handleResponse<T>(res: Response): Promise<T> {
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    const detail = body?.detail;
    const message = typeof detail === "string" ? detail : detail?.detail || detail?.error || `Error ${res.status}`;
    throw { status: res.status, message, detail: body?.detail };
  }
  return res.json();
}

export async function fetchHealth(): Promise<HealthResponse> {
  const res = await fetch(`${BASE_URL}/health`);
  return handleResponse<HealthResponse>(res);
}

export async function fetchShipments(): Promise<ShipmentsResponse> {
  const res = await fetch(`${BASE_URL}/shipments`);
  return handleResponse<ShipmentsResponse>(res);
}

export async function assessShipment(req: AssessRequest): Promise<AssessmentResponse> {
  const res = await fetch(`${BASE_URL}/assess`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(req),
  });
  return handleResponse<AssessmentResponse>(res);
}


export async function createShipment(req: CreateShipmentRequest): Promise<CreateShipmentResponse> {
  const res = await fetch(`${BASE_URL}/shipments`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(req),
  });
  return handleResponse<CreateShipmentResponse>(res);
}
