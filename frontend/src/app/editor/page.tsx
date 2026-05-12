"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";

import {
  Alert,
  Badge,
  Button,
  Card,
  Group,
  Loader,
  Paper,
  SegmentedControl,
  SimpleGrid,
  Stack,
  Text,
  Textarea,
  Title,
} from "@mantine/core";

import { useSession } from "@/components/session-provider";
import { WorkspaceShell } from "@/components/workspace-shell";
import {
  editPresentationWithAgent,
  exportPresentation,
  getOnlyOfficeConfig,
  getPresentation,
  type ExportFormat,
} from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { PresentationDocument } from "@/lib/types";

interface OnlyOfficeEditorInstance {
  destroyEditor: () => void;
}

interface OnlyOfficeErrorEvent {
  data?: {
    errorCode?: number;
    errorDescription?: string;
  };
}

interface OnlyOfficeWindow extends Window {
  DocsAPI?: {
    DocEditor: new (
      placeholderId: string,
      config: Record<string, unknown>,
    ) => OnlyOfficeEditorInstance;
  };
}

interface ChatMessage {
  id: string;
  role: "assistant" | "user";
  text: string;
  created_at: string;
}

const DEFAULT_AGENT_PROMPT =
  "Обнови слайды про KPI: сократи заголовки, добавь блок рисков и короткий план действий.";
const CHAT_STORAGE_PREFIX = "novapresentation:editor-chat";
const CHAT_INPUT_STORAGE_PREFIX = "novapresentation:editor-chat-input";
const scriptCache = new Map<string, Promise<void>>();

function getChatStorageKey(presentationId: string): string {
  return `${CHAT_STORAGE_PREFIX}:${presentationId}`;
}

function getChatInputStorageKey(presentationId: string): string {
  return `${CHAT_INPUT_STORAGE_PREFIX}:${presentationId}`;
}

function detectOnlyOfficeFrameState(): {
  hasFrame: boolean;
  diagnostics: string;
} {
  const root = document.getElementById("onlyoffice-editor");
  const frameInRoot = root?.querySelector("iframe");
  const allFrames = Array.from(document.querySelectorAll("iframe"));
  const docServerFrame = allFrames.find((frame) => {
    const src = frame.getAttribute("src") ?? "";
    return (
      src.includes("localhost:8082") ||
      src.includes("/web-apps/") ||
      src.includes("documenteditor")
    );
  });

  const hasFrame = Boolean(frameInRoot || docServerFrame);
  const diagnostics = [
    `root_exists=${Boolean(root)}`,
    `root_tag=${root?.tagName ?? "none"}`,
    `frame_in_root=${Boolean(frameInRoot)}`,
    `total_iframes=${allFrames.length}`,
    `docserver_frame=${Boolean(docServerFrame)}`,
  ].join(", ");

  return { hasFrame, diagnostics };
}

function loadOnlyOfficeScript(documentServerUrl: string): Promise<void> {
  const normalized = documentServerUrl.replace(/\/+$/, "");
  const src = `${normalized}/web-apps/apps/api/documents/api.js`;

  if (scriptCache.has(src)) {
    return scriptCache.get(src)!;
  }

  const promise = new Promise<void>((resolve, reject) => {
    const runtimeWindow = window as OnlyOfficeWindow;
    const existing = document.querySelector(
      `script[data-onlyoffice="${src}"]`,
    ) as HTMLScriptElement | null;

    if (existing) {
      if (runtimeWindow.DocsAPI?.DocEditor) {
        resolve();
        return;
      }

      const existingReadyState = (existing as unknown as { readyState?: string }).readyState;
      if (existing.dataset.loaded === "true" || existingReadyState === "complete") {
        reject(new Error("Скрипт ONLYOFFICE загружен, но DocsAPI не инициализирована"));
        return;
      }

      existing.addEventListener("load", () => resolve(), { once: true });
      existing.addEventListener(
        "error",
        () => reject(new Error("Не удалось загрузить скрипт ONLYOFFICE")),
        { once: true },
      );
      return;
    }

    const script = document.createElement("script");
    script.src = src;
    script.async = true;
    script.dataset.onlyoffice = src;
    script.onload = () => {
      script.dataset.loaded = "true";
      if (!runtimeWindow.DocsAPI?.DocEditor) {
        reject(new Error("ONLYOFFICE api.js загружен, но глобальный DocsAPI недоступен"));
        return;
      }
      resolve();
    };
    script.onerror = () => reject(new Error("Не удалось загрузить скрипт ONLYOFFICE"));
    document.body.appendChild(script);
  });

  scriptCache.set(src, promise);
  return promise;
}

function triggerDownload(blob: Blob, filename: string): void {
  const objectUrl = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = objectUrl;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(objectUrl), 0);
}

function newChatMessage(role: "assistant" | "user", text: string): ChatMessage {
  const randomPart = Math.random().toString(16).slice(2, 9);
  return {
    id: `${role}-${Date.now()}-${randomPart}`,
    role,
    text,
    created_at: new Date().toISOString(),
  };
}

function getDefaultAssistantText(sourceFilename?: string | null): string {
  if (sourceFilename) {
    return `Открыта презентация «${sourceFilename}». Напишите, что изменить: backend сам определит целевые слайды, подмешает соседние и применит правки.`;
  }

  return "Чат готов. Опишите правку, а backend сам выберет нужные слайды и применит изменения.";
}

function getDefaultChatMessages(sourceFilename?: string | null): ChatMessage[] {
  return [newChatMessage("assistant", getDefaultAssistantText(sourceFilename))];
}

function isChatMessage(value: unknown): value is ChatMessage {
  if (typeof value !== "object" || value === null) {
    return false;
  }

  const candidate = value as Record<string, unknown>;
  return (
    typeof candidate.id === "string" &&
    (candidate.role === "assistant" || candidate.role === "user") &&
    typeof candidate.text === "string" &&
    typeof candidate.created_at === "string"
  );
}

function parseStoredChatMessages(rawValue: string | null): ChatMessage[] | null {
  if (!rawValue) {
    return null;
  }

  try {
    const parsed = JSON.parse(rawValue) as unknown;
    if (!Array.isArray(parsed)) {
      return null;
    }

    const items = parsed.filter(isChatMessage);
    return items.length > 0 ? items : null;
  } catch {
    return null;
  }
}

export default function EditorPage() {
  const router = useRouter();
  const { user } = useSession();

  const editorRef = useRef<OnlyOfficeEditorInstance | null>(null);

  const [presentationId, setPresentationId] = useState<string | null>(null);
  const [presentation, setPresentation] = useState<PresentationDocument | null>(null);

  const [agentApplyMode, setAgentApplyMode] = useState<"apply" | "plan">("apply");
  const [chatInput, setChatInput] = useState(DEFAULT_AGENT_PROMPT);
  const [chatMessages, setChatMessages] = useState<ChatMessage[]>(getDefaultChatMessages());
  const [isChatHydrated, setIsChatHydrated] = useState(false);

  const [status, setStatus] = useState("Открываем презентацию...");
  const [error, setError] = useState<string | null>(null);

  const [isRefreshing, setIsRefreshing] = useState(false);
  const [isLoadingPresentation, setIsLoadingPresentation] = useState(false);
  const [isEditorLoading, setIsEditorLoading] = useState(false);
  const [isEditorReady, setIsEditorReady] = useState(false);
  const [isAgentEditing, setIsAgentEditing] = useState(false);
  const [isExporting, setIsExporting] = useState<ExportFormat | null>(null);

  const canSendChat = Boolean(user && presentation && chatInput.trim()) && !isAgentEditing;

  useEffect(() => {
    if (typeof window === "undefined") {
      return;
    }

    const fromUrl = new URLSearchParams(window.location.search).get("presentationId");
    if (!fromUrl) {
      router.replace("/");
      return;
    }

    setPresentationId(fromUrl);
  }, [router]);

  useEffect(() => {
    setIsChatHydrated(false);
  }, [presentationId]);

  useEffect(() => {
    if (!presentationId) {
      return;
    }

    let cancelled = false;

    const loadPresentationData = async () => {
      setIsLoadingPresentation(true);
      setError(null);
      try {
        const doc = await getPresentation(presentationId);

        if (cancelled) {
          return;
        }

        setPresentation(doc);
        setStatus(`Открыта презентация: ${doc.source_filename}`);
      } catch (loadError) {
        if (!cancelled) {
          setError(loadError instanceof Error ? loadError.message : "Ошибка загрузки презентации");
          setPresentation(null);
        }
      } finally {
        if (!cancelled) {
          setIsLoadingPresentation(false);
        }
      }
    };

    void loadPresentationData();

    return () => {
      cancelled = true;
    };
  }, [presentationId]);

  useEffect(() => {
    if (!presentationId || !presentation || presentation.id !== presentationId) {
      return;
    }

    if (typeof window === "undefined") {
      return;
    }

    const storedMessages = parseStoredChatMessages(
      window.localStorage.getItem(getChatStorageKey(presentationId)),
    );
    const storedInput = window.localStorage.getItem(getChatInputStorageKey(presentationId));

    setChatMessages(storedMessages ?? getDefaultChatMessages(presentation.source_filename));
    setChatInput(storedInput ?? DEFAULT_AGENT_PROMPT);
    setIsChatHydrated(true);
  }, [presentationId, presentation?.id]);

  useEffect(() => {
    if (!presentationId || !isChatHydrated) {
      return;
    }

    if (typeof window === "undefined") {
      return;
    }

    window.localStorage.setItem(getChatStorageKey(presentationId), JSON.stringify(chatMessages));
  }, [presentationId, isChatHydrated, chatMessages]);

  useEffect(() => {
    if (!presentationId || !isChatHydrated) {
      return;
    }

    if (typeof window === "undefined") {
      return;
    }

    window.localStorage.setItem(getChatInputStorageKey(presentationId), chatInput);
  }, [presentationId, isChatHydrated, chatInput]);

  useEffect(() => {
    if (!presentation) {
      if (editorRef.current) {
        editorRef.current.destroyEditor();
        editorRef.current = null;
      }
      setIsEditorReady(false);
      return;
    }

    let cancelled = false;
    let bootstrapTimer: number | null = null;

    const clearBootstrapTimer = () => {
      if (bootstrapTimer !== null) {
        window.clearTimeout(bootstrapTimer);
        bootstrapTimer = null;
      }
    };

    const initEditor = async () => {
      setIsEditorLoading(true);
      setIsEditorReady(false);
      try {
        const onlyOffice = await getOnlyOfficeConfig(presentation.id);
        await loadOnlyOfficeScript(onlyOffice.document_server_url);
        if (cancelled) {
          return;
        }

        if (editorRef.current) {
          editorRef.current.destroyEditor();
          editorRef.current = null;
        }

        const runtimeWindow = window as OnlyOfficeWindow;
        if (!runtimeWindow.DocsAPI?.DocEditor) {
          throw new Error("ONLYOFFICE API не инициализирована");
        }

        editorRef.current = new runtimeWindow.DocsAPI.DocEditor("onlyoffice-editor", {
          ...onlyOffice.config,
          events: {
            onAppReady: () => {
              clearBootstrapTimer();
              setIsEditorReady(true);
            },
            onDocumentReady: () => {
              clearBootstrapTimer();
              setIsEditorReady(true);
            },
            onError: (event: OnlyOfficeErrorEvent) => {
              clearBootstrapTimer();
              const description = event.data?.errorDescription ?? "Неизвестная ошибка ONLYOFFICE";
              setError(description);
              setIsEditorReady(false);
            },
          },
        });
        bootstrapTimer = window.setTimeout(() => {
          if (cancelled) {
            return;
          }
          const frameState = detectOnlyOfficeFrameState();
          if (!frameState.hasFrame) {
            const documentConfig = (onlyOffice.config?.document ?? {}) as {
              url?: string;
              key?: string;
            };
            const editorConfig = (onlyOffice.config?.editorConfig ?? {}) as {
              callbackUrl?: string;
            };
            setIsEditorReady(false);
            setError(
              [
                "ONLYOFFICE не загрузил документ.",
                "Проверьте ONLYOFFICE_BACKEND_URL: для backend на хосте используйте http://host.docker.internal:8000.",
                `document.url=${documentConfig.url ?? "-"}`,
                `editorConfig.callbackUrl=${editorConfig.callbackUrl ?? "-"}`,
                `diag: ${frameState.diagnostics}`,
              ].join(" "),
            );
          }
        }, 10000);
        setIsEditorReady(true);
      } catch (editorError) {
        clearBootstrapTimer();
        if (!cancelled) {
          setError(editorError instanceof Error ? editorError.message : "Ошибка запуска редактора");
          setIsEditorReady(false);
        }
      } finally {
        if (!cancelled) {
          setIsEditorLoading(false);
        }
      }
    };

    void initEditor();

    return () => {
      cancelled = true;
      clearBootstrapTimer();
      if (editorRef.current) {
        editorRef.current.destroyEditor();
        editorRef.current = null;
      }
      setIsEditorReady(false);
    };
  }, [presentation?.id, presentation?.version]);

  const refreshCollections = async () => {
    if (!user || !presentationId) {
      return;
    }

    setIsRefreshing(true);
    setError(null);
    try {
      const doc = await getPresentation(presentationId);
      setPresentation(doc);
      setStatus(`Открыта презентация: ${doc.source_filename}`);
    } catch (refreshError) {
      setError(refreshError instanceof Error ? refreshError.message : "Ошибка обновления данных");
    } finally {
      setIsRefreshing(false);
    }
  };

  const handleExport = async (format: ExportFormat) => {
    if (!presentation) {
      return;
    }

    setIsExporting(format);
    setError(null);
    setStatus(`Готовим экспорт в ${format.toUpperCase()}...`);

    try {
      const exported = await exportPresentation(presentation.id, format);
      triggerDownload(exported.blob, exported.filename);
      setStatus(`Экспорт ${format.toUpperCase()} завершен`);
    } catch (exportError) {
      setError(exportError instanceof Error ? exportError.message : "Ошибка экспорта");
      setStatus("Не удалось экспортировать файл");
    } finally {
      setIsExporting(null);
    }
  };

  const handleSendChat = async () => {
    if (!presentation || !canSendChat) {
      return;
    }

    const prompt = chatInput.trim();
    setChatInput("");
    setChatMessages((current) => [...current, newChatMessage("user", prompt)]);

    setIsAgentEditing(true);
    setError(null);
    setStatus("Определяем целевые слайды и запускаем агентный пайплайн...");

    try {
      const response = await editPresentationWithAgent(presentation.id, {
        prompt,
        apply_commands: agentApplyMode === "apply",
      });

      if (response.presentation) {
        setPresentation(response.presentation);
      }

      const details: string[] = [];
      if (response.resolved_target_slide_ids.length > 0) {
        details.push(`Выбраны слайды: ${response.resolved_target_slide_ids.join(", ")}.`);
      }
      if (agentApplyMode === "apply") {
        details.push(`Изменения применены. Команд: ${response.commands.length}.`);
      } else {
        details.push(`Сформирован план без применения. Команд в плане: ${response.commands.length}.`);
      }

      const contextLines = Object.entries(response.context_by_target_slide)
        .slice(0, 6)
        .map(([slideId, contextIds]) => `${slideId} -> [${contextIds.join(", ")}]`);
      if (contextLines.length > 0) {
        details.push(`Контекст:\n${contextLines.join("\n")}`);
      }

      if (response.resolution_trace.length > 0) {
        details.push(`Resolve: ${response.resolution_trace.slice(0, 6).join(" -> ")}.`);
      }
      if (response.agent_trace.length > 0) {
        details.push(`Трассировка: ${response.agent_trace.slice(0, 6).join(" -> ")}.`);
      }

      setChatMessages((current) => [...current, newChatMessage("assistant", details.join("\n"))]);

      if (agentApplyMode === "apply") {
        setStatus("ИИ-правка применена и редактор синхронизируется с новой версией");
      } else {
        setStatus("План правок готов");
      }
    } catch (agentError) {
      const message =
        agentError instanceof Error ? agentError.message : "Ошибка агентного редактирования";
      setError(message);
      setStatus("Не удалось применить агентную правку");
      setChatMessages((current) => [
        ...current,
        newChatMessage("assistant", `Не удалось выполнить запрос: ${message}`),
      ]);
    } finally {
      setIsAgentEditing(false);
    }
  };

  return (
    <WorkspaceShell
      title="Редактор презентации"
      subtitle="Рабочая сессия: ONLYOFFICE, AI-чат и автоматический выбор целевых слайдов по запросу."
      onRefresh={refreshCollections}
      isRefreshing={isRefreshing}
    >
      <Stack gap="md">
        {error && (
          <Alert color="red" title="Ошибка">
            {error}
          </Alert>
        )}

        <SimpleGrid cols={{ base: 1, lg: 5 }} spacing="md">
          <Card withBorder radius="lg" p="md" style={{ gridColumn: "span 3" }}>
            <Stack gap="sm">
              <Group justify="space-between" align="flex-start" wrap="wrap">
                <div>
                  <Title order={4}>Полотно редактирования</Title>
                  <Text size="sm" c="dimmed">
                    {presentation?.source_filename ?? "Открываем презентацию..."}
                  </Text>
                </div>
                <Group gap="xs" wrap="wrap">
                  <Button size="xs" variant="subtle" onClick={() => router.push("/")}>
                    К списку презентаций
                  </Button>
                  {presentation && (
                    <>
                      <Button
                        size="xs"
                        variant="light"
                        disabled={!presentation}
                        loading={isExporting === "pptx"}
                        onClick={() => void handleExport("pptx")}
                      >
                        Экспорт PPTX
                      </Button>
                      <Button
                        size="xs"
                        variant="light"
                        color="indigo"
                        disabled={!presentation}
                        loading={isExporting === "pdf"}
                        onClick={() => void handleExport("pdf")}
                      >
                        Экспорт PDF
                      </Button>
                    </>
                  )}
                </Group>
              </Group>

              <Group gap="xs" wrap="wrap">
                <Badge variant="light" color="gray">
                  {status}
                </Badge>
                <Badge variant="light" color={isEditorReady ? "teal" : "gray"}>
                  Editor: {isEditorReady ? "ready" : "initializing"}
                </Badge>
                {presentation && (
                  <>
                    <Badge variant="light">Версия: {presentation.version}</Badge>
                    <Badge variant="light">Слайды: {presentation.slides.length}</Badge>
                  </>
                )}
              </Group>

              {isLoadingPresentation ? (
                <Group gap="xs" align="center">
                  <Loader size="sm" />
                  <Text size="sm" c="dimmed">
                    Загружаем презентацию...
                  </Text>
                </Group>
              ) : presentation ? (
                <Stack gap="xs">
                  {isEditorLoading && (
                    <Group gap="xs" align="center">
                      <Loader size="sm" />
                      <Text size="sm" c="dimmed">
                        Инициализируем ONLYOFFICE...
                      </Text>
                    </Group>
                  )}
                  <div className="onlyoffice-editor-shell">
                    <div id="onlyoffice-editor" className="onlyoffice-editor" />
                  </div>
                </Stack>
              ) : (
                <Text c="dimmed" size="sm">
                  Не удалось открыть презентацию. Вернитесь на панель и выберите запись из списка.
                </Text>
              )}
            </Stack>
          </Card>

          <Card
            withBorder
            radius="lg"
            p="md"
            style={{
              gridColumn: "span 2",
              display: "flex",
              flexDirection: "column",
              minHeight: 640,
            }}
          >
            <Stack gap="sm" style={{ height: "100%" }}>
              <Title order={4}>AI-чат редактирования</Title>
              <Text size="sm" c="dimmed">
                Укажите, что нужно изменить. Backend сам выберет целевые слайды по индексам, заголовкам и смыслу запроса.
              </Text>

              <SegmentedControl
                value={agentApplyMode}
                onChange={(value) => setAgentApplyMode(value as "apply" | "plan")}
                data={[
                  { value: "apply", label: "Применить сразу" },
                  { value: "plan", label: "Только план (без изменений)" },
                ]}
              />
              <Text size="xs" c="dimmed">
                Для каждого выбранного слайда агент получает локальный контекст: предыдущий, текущий, следующий и brandbook презентации.
              </Text>

              <div
                style={{
                  flex: 1,
                  minHeight: 180,
                  maxHeight: "calc(100vh - 520px)",
                  overflowY: "auto",
                  paddingRight: 4,
                }}
              >
                <Stack gap="xs">
                  {chatMessages.map((message) => (
                    <Paper
                      key={message.id}
                      withBorder
                      radius="md"
                      p="xs"
                      style={{
                        alignSelf: message.role === "user" ? "flex-end" : "flex-start",
                        maxWidth: "94%",
                        background: message.role === "user" ? "#eaf4ff" : "#f7fafc",
                      }}
                    >
                      <Text size="xs" c="dimmed">
                        {message.role === "user" ? "Вы" : "NovaBanner AI"} · {formatDateTime(message.created_at)}
                      </Text>
                      <Text size="sm" style={{ whiteSpace: "pre-wrap" }}>
                        {message.text}
                      </Text>
                    </Paper>
                  ))}
                </Stack>
              </div>

              <Textarea
                label="Сообщение"
                minRows={3}
                value={chatInput}
                onChange={(event) => setChatInput(event.currentTarget.value)}
                placeholder="Например: обнови 12-й и 14-й слайды, сократи заголовки и сделай акцент на рисках"
              />
              <Button onClick={() => void handleSendChat()} disabled={!canSendChat} loading={isAgentEditing}>
                Отправить в чат
              </Button>
            </Stack>
          </Card>
        </SimpleGrid>
      </Stack>
    </WorkspaceShell>
  );
}
