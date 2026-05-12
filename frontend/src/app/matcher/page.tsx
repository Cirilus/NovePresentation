"use client";

import { useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";

import {
  Alert,
  Badge,
  Button,
  Card,
  Group,
  Loader,
  SegmentedControl,
  Select,
  SimpleGrid,
  Stack,
  Text,
  Textarea,
  Title,
} from "@mantine/core";

import { SlideThumbnail } from "@/components/slide-thumbnail";
import { useSession } from "@/components/session-provider";
import { WorkspaceShell } from "@/components/workspace-shell";
import {
  createPresentationFromTemplate,
  getPresentation,
  getTemplate,
  listPresentations,
  listTemplates,
  matchPresentationSlides,
  matchTemplateSlides,
} from "@/lib/api";
import {
  PresentationDocument,
  PresentationSummary,
  SlideMatchResult,
  TemplateDocument,
  TemplateSummary,
} from "@/lib/types";

type SourceKind = "template" | "presentation";

export default function MatcherPage() {
  const router = useRouter();
  const { user } = useSession();

  const [sourceKind, setSourceKind] = useState<SourceKind>("template");
  const [sourceId, setSourceId] = useState<string | null>(null);
  const [templates, setTemplates] = useState<TemplateSummary[]>([]);
  const [presentations, setPresentations] = useState<PresentationSummary[]>([]);

  const [sourceTemplate, setSourceTemplate] = useState<TemplateDocument | null>(null);
  const [sourcePresentation, setSourcePresentation] = useState<PresentationDocument | null>(null);

  const [query, setQuery] = useState("Слайд с ключевыми KPI, динамикой и рисками");
  const [topK, setTopK] = useState("6");
  const [matches, setMatches] = useState<SlideMatchResult[]>([]);

  const [status, setStatus] = useState("Выберите источник и запустите подбор.");
  const [error, setError] = useState<string | null>(null);

  const [isRefreshing, setIsRefreshing] = useState(false);
  const [isLoadingSource, setIsLoadingSource] = useState(false);
  const [isMatching, setIsMatching] = useState(false);
  const [isCreatingFromTemplate, setIsCreatingFromTemplate] = useState(false);

  const sourceOptions = useMemo(() => {
    if (sourceKind === "template") {
      return templates.map((item) => ({
        value: item.id,
        label: `${item.name} (${item.slides_count} слайдов)`,
      }));
    }

    return presentations.map((item) => ({
      value: item.id,
      label: `${item.source_filename} (v${item.version})`,
    }));
  }, [sourceKind, templates, presentations]);

  const sourceSlides = useMemo(() => {
    if (sourceKind === "template") {
      return sourceTemplate?.slides ?? [];
    }
    return sourcePresentation?.slides ?? [];
  }, [sourceKind, sourceTemplate, sourcePresentation]);

  const canMatch = Boolean(sourceId && query.trim()) && !isMatching;
  const canCreateFromTemplate = sourceKind === "template" && Boolean(sourceId) && !isCreatingFromTemplate;

  const refreshCollections = async () => {
    if (!user) {
      setTemplates([]);
      setPresentations([]);
      setSourceId(null);
      return;
    }

    setIsRefreshing(true);
    try {
      const [templateItems, presentationItems] = await Promise.all([
        listTemplates(),
        listPresentations(),
      ]);
      setTemplates(templateItems);
      setPresentations(presentationItems);
    } catch (refreshError) {
      setError(refreshError instanceof Error ? refreshError.message : "Не удалось загрузить данные");
    } finally {
      setIsRefreshing(false);
    }
  };

  useEffect(() => {
    void refreshCollections();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user]);

  useEffect(() => {
    if (typeof window === "undefined") {
      return;
    }

    const params = new URLSearchParams(window.location.search);
    const querySourceKind = params.get("sourceKind");
    const querySourceId = params.get("sourceId");

    if (querySourceKind === "template" || querySourceKind === "presentation") {
      setSourceKind(querySourceKind);
    }

    if (querySourceId) {
      setSourceId(querySourceId);
    }
  }, []);

  useEffect(() => {
    const collection = sourceKind === "template" ? templates : presentations;
    if (collection.length === 0) {
      setSourceId(null);
      return;
    }

    setSourceId((current) => {
      if (current && collection.some((item) => item.id === current)) {
        return current;
      }
      return collection[0]?.id ?? null;
    });
  }, [sourceKind, templates, presentations]);

  useEffect(() => {
    if (!sourceId) {
      setSourceTemplate(null);
      setSourcePresentation(null);
      setMatches([]);
      return;
    }

    let cancelled = false;

    const loadSource = async () => {
      setIsLoadingSource(true);
      setError(null);

      try {
        if (sourceKind === "template") {
          const template = await getTemplate(sourceId);
          if (!cancelled) {
            setSourceTemplate(template);
            setSourcePresentation(null);
            setStatus(`Источник: шаблон «${template.name}»`);
          }
        } else {
          const presentation = await getPresentation(sourceId);
          if (!cancelled) {
            setSourcePresentation(presentation);
            setSourceTemplate(null);
            setStatus(`Источник: презентация «${presentation.source_filename}»`);
          }
        }

        if (!cancelled) {
          setMatches([]);
        }
      } catch (loadError) {
        if (!cancelled) {
          setError(loadError instanceof Error ? loadError.message : "Не удалось загрузить источник");
        }
      } finally {
        if (!cancelled) {
          setIsLoadingSource(false);
        }
      }
    };

    void loadSource();

    return () => {
      cancelled = true;
    };
  }, [sourceKind, sourceId]);

  const handleMatch = async () => {
    if (!sourceId || !query.trim()) {
      return;
    }

    setIsMatching(true);
    setError(null);
    setStatus("Выполняем семантический подбор...");

    const parsedTopK = Number.parseInt(topK, 10);
    const topKValue = Number.isFinite(parsedTopK) ? Math.min(Math.max(parsedTopK, 1), 20) : 6;

    try {
      const payload = {
        query_text: query.trim(),
        top_k: topKValue,
        include_semantic_text: true,
      };

      const response =
        sourceKind === "template"
          ? await matchTemplateSlides(sourceId, payload)
          : await matchPresentationSlides(sourceId, payload);

      setMatches(response.results);
      setStatus(`Подбор завершен. Найдено: ${response.results.length}`);
    } catch (matchError) {
      setError(matchError instanceof Error ? matchError.message : "Не удалось выполнить подбор");
      setStatus("Ошибка подбора");
    } finally {
      setIsMatching(false);
    }
  };

  const handleCreateFromTemplate = async () => {
    if (sourceKind !== "template" || !sourceId) {
      return;
    }

    setIsCreatingFromTemplate(true);
    setError(null);
    setStatus("Создаем презентацию из выбранного шаблона...");

    try {
      const created = await createPresentationFromTemplate({
        template_id: sourceId,
        filename: `nova_template_${Date.now()}.pptx`,
      });
      router.push(`/editor?presentationId=${created.id}`);
    } catch (createError) {
      setError(
        createError instanceof Error ? createError.message : "Не удалось создать презентацию из шаблона",
      );
    } finally {
      setIsCreatingFromTemplate(false);
    }
  };

  return (
    <WorkspaceShell
      title="Подбор слайдов"
      subtitle="Отдельный экран для семантического матчинга с визуальным превью найденных слайдов."
      onRefresh={refreshCollections}
      isRefreshing={isRefreshing}
    >
      <Stack gap="md">
        <Card withBorder radius="lg" p="md">
          <Group gap="xs" wrap="wrap" justify="space-between">
            <Group gap="xs" wrap="wrap">
              <Badge variant="light" color="teal">
                Шаблонов: {templates.length}
              </Badge>
              <Badge variant="light" color="blue">
                Презентаций: {presentations.length}
              </Badge>
            </Group>
            <Badge variant="light" color="gray">
              {status}
            </Badge>
          </Group>
        </Card>

        {error && (
          <Alert color="red" title="Ошибка">
            {error}
          </Alert>
        )}

        <Card withBorder radius="lg" p="md">
          <Stack gap="sm">
            <Title order={4}>Параметры подбора</Title>
            <SegmentedControl
              value={sourceKind}
              onChange={(value) => setSourceKind(value as SourceKind)}
              data={[
                { value: "template", label: "По шаблону" },
                { value: "presentation", label: "По презентации" },
              ]}
            />
            <Select
              label={sourceKind === "template" ? "Шаблон" : "Презентация"}
              placeholder="Выберите источник"
              searchable
              clearable
              data={sourceOptions}
              value={sourceId}
              onChange={setSourceId}
            />
            <Textarea
              label="Запрос"
              minRows={4}
              value={query}
              onChange={(event) => setQuery(event.currentTarget.value)}
              placeholder="Опишите, какой слайд нужен"
            />
            <Select
              label="Количество результатов"
              value={topK}
              onChange={(value) => setTopK(value ?? "6")}
              data={[
                { value: "3", label: "3" },
                { value: "5", label: "5" },
                { value: "6", label: "6" },
                { value: "8", label: "8" },
                { value: "10", label: "10" },
              ]}
              style={{ maxWidth: 220 }}
            />
            <Group gap="sm" wrap="wrap">
              <Button onClick={() => void handleMatch()} disabled={!canMatch} loading={isMatching}>
                Подобрать слайды
              </Button>
              {sourceKind === "template" && (
                <Button
                  variant="light"
                  onClick={() => void handleCreateFromTemplate()}
                  disabled={!canCreateFromTemplate}
                  loading={isCreatingFromTemplate}
                >
                  Создать презентацию по шаблону
                </Button>
              )}
            </Group>
          </Stack>
        </Card>

        <Card withBorder radius="lg" p="md">
          <Stack gap="sm">
            <Group justify="space-between" align="center">
              <Title order={4}>Результаты подбора</Title>
              {isLoadingSource && (
                <Group gap="xs" align="center">
                  <Loader size="xs" />
                  <Text size="xs" c="dimmed">
                    Загружаем слайды источника...
                  </Text>
                </Group>
              )}
            </Group>

            {matches.length === 0 ? (
              <Text size="sm" c="dimmed">
                Здесь появятся найденные слайды с визуальными миниатюрами.
              </Text>
            ) : (
              <SimpleGrid cols={{ base: 1, md: 2, xl: 3 }} spacing="sm">
                {matches.map((match) => {
                  const slide = sourceSlides.find((item) => item.id === match.slide_id);
                  if (!slide) {
                    return (
                      <Card key={`${match.slide_id}-${match.rank}`} withBorder radius="md" p="sm">
                        <Text size="sm" c="dimmed">
                          #{match.rank} {match.slide_id} (слайд не найден в источнике)
                        </Text>
                      </Card>
                    );
                  }

                  return (
                    <SlideThumbnail
                      key={`${match.slide_id}-${match.rank}`}
                      slide={slide}
                      score={match.score}
                      matchedSignals={match.matched_signals}
                      title={`#${match.rank} · ${slide.title || slide.id}`}
                    />
                  );
                })}
              </SimpleGrid>
            )}
          </Stack>
        </Card>
      </Stack>
    </WorkspaceShell>
  );
}
