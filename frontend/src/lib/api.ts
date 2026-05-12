import {
  AuthUser,
  ExtractTemplateBrandbookResponse,
  ListPresentationsResponse,
  ListTemplatesResponse,
  LoginResponse,
  MatchSlidesRequest,
  MatchSlidesResponse,
  PresentationDocument,
  PresentationPromptEditRequest,
  PresentationPromptEditResponse,
  PresentationSummary,
  TemplateDocument,
  TemplateSummary,
  UploadPresentationResponse,
  UploadTemplateResponse,
} from "@/lib/types";
import { getAuthToken } from "@/lib/auth";

export type ExportFormat = "pptx" | "pdf";

export interface ExportDownload {
  blob: Blob;
  filename: string;
}

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/+$/, "") || "http://localhost:8000";
const API_PREFIX = `${API_BASE_URL}/api/v1`;

interface ApiRequestOptions extends RequestInit {
  withAuth?: boolean;
}

async function parseJson<T>(response: Response): Promise<T> {
  if (!response.ok) {
    let message = `Ошибка запроса: ${response.status}`;
    try {
      const body = (await response.json()) as { detail?: string };
      if (body.detail) {
        message = body.detail;
      }
    } catch {
      // keep default
    }
    throw new Error(message);
  }

  return (await response.json()) as T;
}

async function apiFetch(path: string, options: ApiRequestOptions = {}): Promise<Response> {
  const { withAuth = true, headers, ...rest } = options;
  const finalHeaders = new Headers(headers ?? {});

  if (withAuth) {
    const token = getAuthToken();
    if (!token) {
      throw new Error("Требуется авторизация");
    }
    finalHeaders.set("Authorization", `Bearer ${token}`);
  }

  return fetch(`${API_PREFIX}${path}`, {
    ...rest,
    headers: finalHeaders,
  });
}

export async function login(username: string, password: string): Promise<LoginResponse> {
  const response = await apiFetch("/auth/login", {
    method: "POST",
    withAuth: false,
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ username, password }),
  });
  return parseJson<LoginResponse>(response);
}

export async function getCurrentUser(): Promise<AuthUser> {
  const response = await apiFetch("/auth/me", {
    method: "GET",
    cache: "no-store",
  });
  return parseJson<AuthUser>(response);
}

export async function listPresentations(): Promise<PresentationSummary[]> {
  const response = await apiFetch("/presentations", {
    method: "GET",
    cache: "no-store",
  });

  const payload = await parseJson<ListPresentationsResponse>(response);
  return payload.presentations;
}

export async function getPresentation(presentationId: string): Promise<PresentationDocument> {
  const response = await apiFetch(`/presentations/${presentationId}`, {
    method: "GET",
    cache: "no-store",
  });

  const payload = await parseJson<UploadPresentationResponse>(response);
  return payload.presentation;
}

export async function uploadPresentation(file: File): Promise<PresentationDocument> {
  const formData = new FormData();
  formData.append("file", file);

  const response = await apiFetch("/presentations/upload", {
    method: "POST",
    body: formData,
  });

  const payload = await parseJson<UploadPresentationResponse>(response);
  return payload.presentation;
}

export async function createEmptyPresentation(payload: {
  title?: string;
  filename?: string;
}): Promise<PresentationDocument> {
  const response = await apiFetch("/presentations/create-empty", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });

  const result = await parseJson<UploadPresentationResponse>(response);
  return result.presentation;
}

export async function createPresentationFromTemplate(payload: {
  template_id: string;
  filename?: string;
}): Promise<PresentationDocument> {
  const response = await apiFetch("/presentations/create-from-template", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });

  const result = await parseJson<UploadPresentationResponse>(response);
  return result.presentation;
}

export async function uploadTemplate(file: File, name?: string): Promise<TemplateSummary> {
  const formData = new FormData();
  formData.append("file", file);
  if (name?.trim()) {
    formData.append("name", name.trim());
  }

  const response = await apiFetch("/templates/upload", {
    method: "POST",
    body: formData,
  });

  const payload = await parseJson<UploadTemplateResponse>(response);
  return {
    id: payload.template.id,
    name: payload.template.name,
    source_filename: payload.template.source_filename,
    updated_at: payload.template.updated_at,
    slides_count: payload.template.slides.length,
    has_brandbook: Boolean(payload.template.brandbook),
  };
}

export async function listTemplates(): Promise<TemplateSummary[]> {
  const response = await apiFetch("/templates", {
    method: "GET",
    cache: "no-store",
  });

  const payload = await parseJson<ListTemplatesResponse>(response);
  return payload.templates;
}

export async function getTemplate(templateId: string): Promise<TemplateDocument> {
  const response = await apiFetch(`/templates/${templateId}`, {
    method: "GET",
    cache: "no-store",
  });

  const payload = await parseJson<UploadTemplateResponse>(response);
  return payload.template;
}

export async function matchTemplateSlides(
  templateId: string,
  payload: MatchSlidesRequest,
): Promise<MatchSlidesResponse> {
  const response = await apiFetch(`/templates/${templateId}/match-slides`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });

  return parseJson<MatchSlidesResponse>(response);
}

export async function matchPresentationSlides(
  presentationId: string,
  payload: MatchSlidesRequest,
): Promise<MatchSlidesResponse> {
  const response = await apiFetch(`/presentations/${presentationId}/match-slides`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });

  return parseJson<MatchSlidesResponse>(response);
}

export async function getTemplateBrandbook(
  templateId: string,
): Promise<ExtractTemplateBrandbookResponse> {
  const response = await apiFetch(`/templates/${templateId}/brandbook`, {
    method: "GET",
    cache: "no-store",
  });

  return parseJson<ExtractTemplateBrandbookResponse>(response);
}

export async function extractTemplateBrandbook(
  templateId: string,
  forceRefresh = false,
): Promise<ExtractTemplateBrandbookResponse> {
  const response = await apiFetch(`/templates/${templateId}/brandbook/extract`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ force_refresh: forceRefresh }),
  });

  return parseJson<ExtractTemplateBrandbookResponse>(response);
}

export async function editPresentationWithAgent(
  presentationId: string,
  payload: PresentationPromptEditRequest,
): Promise<PresentationPromptEditResponse> {
  const response = await apiFetch(`/presentations/${presentationId}/agent/edit`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });

  return parseJson<PresentationPromptEditResponse>(response);
}

export interface OnlyOfficeConfigResponse {
  document_server_url: string;
  config: Record<string, unknown>;
}

export async function getOnlyOfficeConfig(
  presentationId: string,
): Promise<OnlyOfficeConfigResponse> {
  const response = await apiFetch(`/presentations/${presentationId}/onlyoffice/config`, {
    method: "GET",
    cache: "no-store",
  });

  return parseJson<OnlyOfficeConfigResponse>(response);
}

export async function exportPresentation(
  presentationId: string,
  format: ExportFormat,
): Promise<ExportDownload> {
  const response = await apiFetch(`/presentations/${presentationId}/export/${format}`, {
    method: "GET",
    cache: "no-store",
  });

  if (!response.ok) {
    let message = `Ошибка экспорта: ${response.status}`;
    try {
      const body = (await response.json()) as { detail?: string };
      if (body.detail) {
        message = body.detail;
      }
    } catch {
      // keep default
    }
    throw new Error(message);
  }

  const blob = await response.blob();
  const disposition = response.headers.get("Content-Disposition") ?? "";
  const match = disposition.match(/filename="([^"]+)"/i);
  const extension = format === "pdf" ? "pdf" : "pptx";

  return {
    blob,
    filename: match?.[1] ?? `presentation.${extension}`,
  };
}
