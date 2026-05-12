"use client";

import { useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";

import {
  Alert,
  Badge,
  Button,
  Card,
  FileInput,
  Group,
  Modal,
  ScrollArea,
  SegmentedControl,
  Stack,
  Text,
  TextInput,
  Textarea,
  Title,
} from "@mantine/core";

import { useSession } from "@/components/session-provider";
import { WorkspaceShell } from "@/components/workspace-shell";
import {
  createEmptyPresentation,
  editPresentationWithAgent,
  listPresentations,
  listTemplates,
  uploadPresentation,
} from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { PresentationSummary, TemplateSummary } from "@/lib/types";

type ScenarioMode = "generate" | "improve";

function makeTitleFromPrompt(prompt: string): string {
  const firstLine = prompt
    .split("\n")
    .map((line) => line.trim())
    .find((line) => line.length > 0);

  return firstLine?.slice(0, 70) || "Новая AI-презентация";
}

function buildSourceBrief(params: {
  prompt: string;
  audience: string;
  tone: string;
  docxFile: File | null;
}): string {
  const parts = [
    `Целевая аудитория: ${params.audience || "Не указана"}`,
    `Тон: ${params.tone || "Не указан"}`,
    "",
    "Промпт:",
    params.prompt.trim(),
  ];

  if (params.docxFile) {
    parts.push("", `Источник Word: ${params.docxFile.name}`);
  }

  return parts.join("\n");
}

export default function DashboardPage() {
  const router = useRouter();
  const { user } = useSession();

  const [presentations, setPresentations] = useState<PresentationSummary[]>([]);
  const [templates, setTemplates] = useState<TemplateSummary[]>([]);
  const [isRefreshing, setIsRefreshing] = useState(false);

  const [scenarioOpen, setScenarioOpen] = useState(false);
  const [scenarioMode, setScenarioMode] = useState<ScenarioMode>("generate");

  const [generationPrompt, setGenerationPrompt] = useState(
    "Сформируй корпоративную презентацию по итогам квартала: ключевые KPI, риски и план действий.",
  );
  const [generationAudience, setGenerationAudience] = useState("Топ-менеджмент");
  const [generationTone, setGenerationTone] = useState("Деловой, уверенный");
  const [sourceDocxFile, setSourceDocxFile] = useState<File | null>(null);
  const [isGenerating, setIsGenerating] = useState(false);

  const [existingPptxFile, setExistingPptxFile] = useState<File | null>(null);
  const [improvePrompt, setImprovePrompt] = useState(
    "Сделай формулировки короче, добавь акцент на результат и риски.",
  );
  const [isImproving, setIsImproving] = useState(false);

  const [search, setSearch] = useState("");

  const [status, setStatus] = useState("Выберите презентацию из списка или запустите новый сценарий.");
  const [error, setError] = useState<string | null>(null);

  const filteredPresentations = useMemo(() => {
    const query = search.trim().toLowerCase();
    if (!query) {
      return presentations;
    }
    return presentations.filter((item) => {
      const haystack = `${item.source_filename} ${item.id}`.toLowerCase();
      return haystack.includes(query);
    });
  }, [presentations, search]);

  const canGenerateFromScratch = Boolean(user && generationPrompt.trim()) && !isGenerating;
  const canImproveExisting = Boolean(user && existingPptxFile) && !isImproving;

  const refreshCollections = async () => {
    if (!user) {
      setPresentations([]);
      setTemplates([]);
      return;
    }

    setIsRefreshing(true);
    try {
      const [presentationItems, templateItems] = await Promise.all([
        listPresentations(),
        listTemplates(),
      ]);
      setPresentations(presentationItems);
      setTemplates(templateItems);
    } catch (refreshError) {
      setError(refreshError instanceof Error ? refreshError.message : "Ошибка загрузки данных");
    } finally {
      setIsRefreshing(false);
    }
  };

  useEffect(() => {
    void refreshCollections();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user]);

  const openScenarioModal = (mode: ScenarioMode) => {
    setScenarioMode(mode);
    setScenarioOpen(true);
  };

  const handleGenerateFromScratch = async () => {
    if (!canGenerateFromScratch) {
      return;
    }

    setIsGenerating(true);
    setError(null);
    setStatus("Создаем черновик и запускаем мультиагентную генерацию...");

    try {
      const created = await createEmptyPresentation({
        title: makeTitleFromPrompt(generationPrompt),
        filename: `nova_generated_${Date.now()}.pptx`,
      });

      const targetSlideId = created.slides[0]?.id;
      if (!targetSlideId) {
        throw new Error("Не удалось создать стартовый слайд");
      }

      const instruction = [
        "Собери первый слайд корпоративной презентации.",
        "Нужны: заголовок, ключевые KPI, риски, next steps.",
        buildSourceBrief({
          prompt: generationPrompt,
          audience: generationAudience,
          tone: generationTone,
          docxFile: sourceDocxFile,
        }),
      ].join("\n\n");

      const edited = await editPresentationWithAgent(created.id, {
        prompt: instruction,
        apply_commands: true,
      });

      const targetId = edited.presentation?.id ?? created.id;
      setScenarioOpen(false);
      setStatus("Презентация собрана. Переходим в страницу редактирования...");
      await refreshCollections();
      router.push(`/editor?presentationId=${targetId}`);
    } catch (generationError) {
      setError(generationError instanceof Error ? generationError.message : "Ошибка генерации");
      setStatus("Не удалось сгенерировать презентацию");
    } finally {
      setIsGenerating(false);
    }
  };

  const handleImproveExisting = async () => {
    if (!canImproveExisting || !existingPptxFile) {
      return;
    }

    setIsImproving(true);
    setError(null);
    setStatus("Загружаем существующую презентацию...");

    try {
      const uploaded = await uploadPresentation(existingPptxFile);
      let resultId = uploaded.id;

      if (improvePrompt.trim()) {
        setStatus("Применяем ИИ-правки к загруженной презентации...");
        const targetSlideId = uploaded.slides[0]?.id;
        if (targetSlideId) {
          const edited = await editPresentationWithAgent(uploaded.id, {
            prompt: improvePrompt.trim(),
            apply_commands: true,
          });
          resultId = edited.presentation?.id ?? uploaded.id;
        }
      }

      setScenarioOpen(false);
      setExistingPptxFile(null);
      setStatus("Изменения готовы. Переходим в страницу редактирования...");
      await refreshCollections();
      router.push(`/editor?presentationId=${resultId}`);
    } catch (improveError) {
      setError(improveError instanceof Error ? improveError.message : "Ошибка обработки презентации");
      setStatus("Не удалось обработать презентацию");
    } finally {
      setIsImproving(false);
    }
  };

  return (
    <WorkspaceShell
      title="Рабочая панель NovaBanner"
      subtitle="Единый список презентаций и быстрый запуск сценариев через pop-up."
      onRefresh={refreshCollections}
      isRefreshing={isRefreshing}
    >
      <Stack gap="md">
        <Card withBorder radius="lg" p="md">
          <Group justify="space-between" align="center" wrap="wrap">
            <Group gap="xs" wrap="wrap">
              <Badge variant="light" color="blue">
                Презентаций: {presentations.length}
              </Badge>
              <Badge variant="light" color="teal">
                Шаблонов: {templates.length}
              </Badge>
              <Badge variant="light" color="gray">
                {status}
              </Badge>
            </Group>

            <Group gap="xs" wrap="wrap">
              <Button variant="light" onClick={() => openScenarioModal("generate")}>Создать</Button>
              <Button variant="light" color="grape" onClick={() => openScenarioModal("improve")}>
                Улучшить
              </Button>
              <Button variant="light" color="indigo" onClick={() => router.push("/templates")}>Шаблоны</Button>
              <Button variant="light" color="cyan" onClick={() => router.push("/matcher")}>Подбор слайдов</Button>
            </Group>
          </Group>
        </Card>

        {error && (
          <Alert color="red" title="Ошибка">
            {error}
          </Alert>
        )}

        <Card withBorder radius="lg" p="md">
          <Stack gap="sm">
            <Group justify="space-between" align="center" wrap="wrap">
              <Title order={4}>Список презентаций</Title>
              <TextInput
                value={search}
                onChange={(event) => setSearch(event.currentTarget.value)}
                placeholder="Поиск по названию или ID"
                style={{ minWidth: 280 }}
              />
            </Group>

            <ScrollArea h={620} offsetScrollbars>
              <Stack gap="sm" pr="xs">
                {filteredPresentations.length === 0 && (
                  <Card withBorder radius="md" p="lg">
                    <Stack gap="xs" align="center">
                      <Text c="dimmed" size="sm">
                        Презентации не найдены. Создайте новую или измените фильтр.
                      </Text>
                      <Button size="xs" onClick={() => openScenarioModal("generate")}>Создать презентацию</Button>
                    </Stack>
                  </Card>
                )}

                {filteredPresentations.map((item) => (
                  <Card
                    key={item.id}
                    withBorder
                    radius="md"
                    p="md"
                    style={{ cursor: "pointer" }}
                    onClick={() => router.push(`/editor?presentationId=${item.id}`)}
                  >
                    <Group justify="space-between" align="flex-start" wrap="nowrap">
                      <div>
                        <Text fw={700}>{item.source_filename}</Text>
                        <Text size="sm" c="dimmed">
                          ID: {item.id}
                        </Text>
                      </div>
                      <Group gap="xs" wrap="wrap" justify="flex-end">
                        <Badge variant="light">Версия: {item.version}</Badge>
                        <Badge variant="light">Слайды: {item.slides_count}</Badge>
                        <Badge variant="light">{formatDateTime(item.updated_at)}</Badge>
                      </Group>
                    </Group>
                  </Card>
                ))}
              </Stack>
            </ScrollArea>
          </Stack>
        </Card>

        <Modal
          opened={scenarioOpen}
          onClose={() => {
            if (isGenerating || isImproving) {
              return;
            }
            setScenarioOpen(false);
          }}
          title="Новый сценарий работы"
          centered
          radius="lg"
          size="lg"
        >
          <Stack gap="sm">
            <SegmentedControl
              value={scenarioMode}
              onChange={(value) => setScenarioMode(value as ScenarioMode)}
              data={[
                { value: "generate", label: "Создать с нуля (текст/Word)" },
                { value: "improve", label: "Улучшить существующую (PPTX)" },
              ]}
            />

            {scenarioMode === "generate" ? (
              <Stack gap="sm">
                <TextInput
                  label="Целевая аудитория"
                  value={generationAudience}
                  onChange={(event) => setGenerationAudience(event.currentTarget.value)}
                />
                <TextInput
                  label="Тон"
                  value={generationTone}
                  onChange={(event) => setGenerationTone(event.currentTarget.value)}
                />
                <Textarea
                  label="Промпт"
                  minRows={7}
                  value={generationPrompt}
                  onChange={(event) => setGenerationPrompt(event.currentTarget.value)}
                />
                <FileInput
                  label="Word-документ (опционально)"
                  placeholder="Выберите .docx"
                  accept=".doc,.docx"
                  value={sourceDocxFile}
                  onChange={setSourceDocxFile}
                />
                <Group justify="flex-end" mt="xs">
                  <Button variant="light" onClick={() => setScenarioOpen(false)} disabled={isGenerating}>
                    Отмена
                  </Button>
                  <Button
                    loading={isGenerating}
                    disabled={!canGenerateFromScratch}
                    onClick={handleGenerateFromScratch}
                  >
                    Сгенерировать и открыть
                  </Button>
                </Group>
              </Stack>
            ) : (
              <Stack gap="sm">
                <FileInput
                  label="Файл презентации"
                  placeholder="Выберите .pptx"
                  accept=".pptx"
                  value={existingPptxFile}
                  onChange={setExistingPptxFile}
                />
                <Textarea
                  label="Что нужно исправить"
                  minRows={7}
                  value={improvePrompt}
                  onChange={(event) => setImprovePrompt(event.currentTarget.value)}
                />
                <Group justify="flex-end" mt="xs">
                  <Button variant="light" onClick={() => setScenarioOpen(false)} disabled={isImproving}>
                    Отмена
                  </Button>
                  <Button loading={isImproving} disabled={!canImproveExisting} onClick={handleImproveExisting}>
                    Загрузить и улучшить
                  </Button>
                </Group>
              </Stack>
            )}
          </Stack>
        </Modal>
      </Stack>
    </WorkspaceShell>
  );
}
