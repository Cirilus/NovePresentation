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
  Loader,
  Modal,
  ScrollArea,
  SimpleGrid,
  Stack,
  Text,
  TextInput,
  Title,
} from "@mantine/core";

import { BrandbookCard } from "@/components/brandbook-card";
import { SlideThumbnail } from "@/components/slide-thumbnail";
import { useSession } from "@/components/session-provider";
import { WorkspaceShell } from "@/components/workspace-shell";
import {
  createPresentationFromTemplate,
  extractTemplateBrandbook,
  getTemplate,
  getTemplateBrandbook,
  listTemplates,
  uploadTemplate,
} from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { BrandbookProfile, TemplateDocument, TemplateSummary } from "@/lib/types";

export default function TemplatesPage() {
  const router = useRouter();
  const { user } = useSession();

  const [templates, setTemplates] = useState<TemplateSummary[]>([]);
  const [search, setSearch] = useState("");

  const [status, setStatus] = useState("Выберите шаблон из списка или добавьте новый.");
  const [error, setError] = useState<string | null>(null);

  const [isRefreshing, setIsRefreshing] = useState(false);

  const [isUploadOpen, setIsUploadOpen] = useState(false);
  const [templateFile, setTemplateFile] = useState<File | null>(null);
  const [templateName, setTemplateName] = useState("");
  const [isUploading, setIsUploading] = useState(false);

  const [isPreviewOpen, setIsPreviewOpen] = useState(false);
  const [previewTemplateId, setPreviewTemplateId] = useState<string | null>(null);
  const [previewTemplate, setPreviewTemplate] = useState<TemplateDocument | null>(null);
  const [previewBrandbook, setPreviewBrandbook] = useState<BrandbookProfile | null>(null);
  const [previewBrandbookTrace, setPreviewBrandbookTrace] = useState<string[]>([]);
  const [isPreviewLoading, setIsPreviewLoading] = useState(false);
  const [isLoadingBrandbook, setIsLoadingBrandbook] = useState(false);
  const [isExtractingBrandbook, setIsExtractingBrandbook] = useState(false);
  const [isCreatingFromTemplate, setIsCreatingFromTemplate] = useState(false);

  const filteredTemplates = useMemo(() => {
    const query = search.trim().toLowerCase();
    if (!query) {
      return templates;
    }
    return templates.filter((item) => {
      const haystack = `${item.name} ${item.source_filename}`.toLowerCase();
      return haystack.includes(query);
    });
  }, [templates, search]);

  const canUpload = Boolean(user && templateFile) && !isUploading;
  const canLoadBrandbook = Boolean(previewTemplateId) && !isLoadingBrandbook;
  const canExtractBrandbook = Boolean(previewTemplateId) && !isExtractingBrandbook;
  const canCreateFromTemplate = Boolean(previewTemplateId) && !isCreatingFromTemplate;

  const refreshTemplates = async () => {
    if (!user) {
      setTemplates([]);
      return;
    }

    setIsRefreshing(true);
    try {
      const items = await listTemplates();
      setTemplates(items);
    } catch (refreshError) {
      setError(refreshError instanceof Error ? refreshError.message : "Не удалось загрузить шаблоны");
    } finally {
      setIsRefreshing(false);
    }
  };

  useEffect(() => {
    void refreshTemplates();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user]);

  const openTemplatePreview = async (templateId: string) => {
    setError(null);
    setIsPreviewOpen(true);
    setIsPreviewLoading(true);
    setPreviewTemplateId(templateId);
    setPreviewTemplate(null);
    setPreviewBrandbook(null);
    setPreviewBrandbookTrace([]);

    try {
      const template = await getTemplate(templateId);
      setPreviewTemplate(template);
      setPreviewBrandbook(template.brandbook);
      setStatus(`Открыт шаблон: ${template.name}`);
    } catch (previewError) {
      setError(previewError instanceof Error ? previewError.message : "Не удалось открыть шаблон");
    } finally {
      setIsPreviewLoading(false);
    }
  };

  const handleUploadTemplate = async () => {
    if (!templateFile) {
      return;
    }

    setIsUploading(true);
    setError(null);
    setStatus("Загружаем шаблон...");

    try {
      const uploaded = await uploadTemplate(templateFile, templateName);
      setTemplates((current) => [uploaded, ...current.filter((item) => item.id !== uploaded.id)]);
      setTemplateFile(null);
      setTemplateName("");
      setIsUploadOpen(false);
      setStatus(`Шаблон загружен: ${uploaded.name}`);
      await openTemplatePreview(uploaded.id);
    } catch (uploadError) {
      setError(uploadError instanceof Error ? uploadError.message : "Ошибка загрузки шаблона");
      setStatus("Не удалось загрузить шаблон");
    } finally {
      setIsUploading(false);
    }
  };

  const handleLoadBrandbook = async () => {
    if (!previewTemplateId) {
      return;
    }

    setIsLoadingBrandbook(true);
    setError(null);
    setStatus("Загружаем brandbook...");

    try {
      const result = await getTemplateBrandbook(previewTemplateId);
      setPreviewBrandbook(result.brandbook);
      setPreviewBrandbookTrace(result.observations);
      setTemplates((current) =>
        current.map((item) => (item.id === previewTemplateId ? { ...item, has_brandbook: true } : item)),
      );
      setPreviewTemplate((current) => (current ? { ...current, brandbook: result.brandbook } : current));
      setStatus(`Brandbook загружен: ${result.template_name}`);
    } catch (brandbookError) {
      setError(
        brandbookError instanceof Error ? brandbookError.message : "Не удалось загрузить brandbook",
      );
      setStatus("Не удалось загрузить brandbook");
    } finally {
      setIsLoadingBrandbook(false);
    }
  };

  const handleExtractBrandbook = async () => {
    if (!previewTemplateId) {
      return;
    }

    setIsExtractingBrandbook(true);
    setError(null);
    setStatus("Извлекаем brandbook через агентный пайплайн...");

    try {
      const result = await extractTemplateBrandbook(previewTemplateId, true);
      setPreviewBrandbook(result.brandbook);
      setPreviewBrandbookTrace(result.observations);
      setTemplates((current) =>
        current.map((item) => (item.id === previewTemplateId ? { ...item, has_brandbook: true } : item)),
      );
      setPreviewTemplate((current) => (current ? { ...current, brandbook: result.brandbook } : current));
      setStatus(`Brandbook обновлен: ${result.template_name}`);
    } catch (brandbookError) {
      setError(
        brandbookError instanceof Error ? brandbookError.message : "Не удалось переизвлечь brandbook",
      );
      setStatus("Не удалось обновить brandbook");
    } finally {
      setIsExtractingBrandbook(false);
    }
  };

  const handleCreateFromTemplate = async () => {
    if (!previewTemplateId) {
      return;
    }

    setIsCreatingFromTemplate(true);
    setError(null);
    setStatus("Создаем презентацию по шаблону...");

    try {
      const created = await createPresentationFromTemplate({
        template_id: previewTemplateId,
        filename: `nova_template_${Date.now()}.pptx`,
      });
      setStatus("Презентация создана. Переходим в редактор...");
      router.push(`/editor?presentationId=${created.id}`);
    } catch (createError) {
      setError(
        createError instanceof Error ? createError.message : "Ошибка создания презентации из шаблона",
      );
      setStatus("Не удалось создать презентацию из шаблона");
    } finally {
      setIsCreatingFromTemplate(false);
    }
  };

  return (
    <WorkspaceShell
      title="Библиотека шаблонов"
      subtitle="Единый каталог шаблонов: просматривайте структуру в pop-up и запускайте рабочие сценарии без перегруженного экрана."
      onRefresh={refreshTemplates}
      isRefreshing={isRefreshing}
    >
      <Stack gap="md">
        <Card withBorder radius="lg" p="md">
          <Group justify="space-between" align="center" wrap="wrap">
            <Group gap="xs" wrap="wrap">
              <Badge variant="light" color="teal">
                Шаблонов: {templates.length}
              </Badge>
              <Badge variant="light" color="gray">
                {status}
              </Badge>
            </Group>
            <Button onClick={() => setIsUploadOpen(true)}>Добавить шаблон</Button>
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
              <Title order={4}>Список шаблонов</Title>
              <TextInput
                value={search}
                onChange={(event) => setSearch(event.currentTarget.value)}
                placeholder="Поиск по названию или файлу"
                style={{ minWidth: 260 }}
              />
            </Group>

            <ScrollArea h={620} offsetScrollbars>
              <Stack gap="sm" pr="xs">
                {filteredTemplates.length === 0 && (
                  <Card withBorder radius="md" p="lg">
                    <Stack gap="xs" align="center">
                      <Text c="dimmed" size="sm">
                        Шаблоны не найдены. Загрузите первый шаблон или измените фильтр.
                      </Text>
                      <Button size="xs" variant="light" onClick={() => setIsUploadOpen(true)}>
                        Добавить шаблон
                      </Button>
                    </Stack>
                  </Card>
                )}

                {filteredTemplates.map((item) => (
                  <Card
                    key={item.id}
                    withBorder
                    radius="md"
                    p="md"
                    style={{ cursor: "pointer" }}
                    onClick={() => void openTemplatePreview(item.id)}
                  >
                    <Group justify="space-between" align="flex-start" wrap="nowrap">
                      <div>
                        <Text fw={700}>{item.name}</Text>
                        <Text size="sm" c="dimmed">
                          {item.source_filename}
                        </Text>
                      </div>
                      <Group gap="xs" wrap="wrap" justify="flex-end">
                        <Badge variant="light">Слайды: {item.slides_count}</Badge>
                        <Badge variant="light" color={item.has_brandbook ? "teal" : "gray"}>
                          {item.has_brandbook ? "Style ready" : "Style pending"}
                        </Badge>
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
          opened={isUploadOpen}
          onClose={() => {
            if (isUploading) {
              return;
            }
            setIsUploadOpen(false);
          }}
          title="Добавить шаблон"
          centered
          radius="lg"
        >
          <Stack gap="sm">
            <FileInput
              value={templateFile}
              onChange={setTemplateFile}
              accept=".pptx"
              label="Файл шаблона"
              placeholder="Выберите .pptx"
            />
            <TextInput
              label="Название (опционально)"
              value={templateName}
              onChange={(event) => setTemplateName(event.currentTarget.value)}
              placeholder="Например: Финансовый отчет 2026"
            />
            <Group justify="flex-end" mt="xs">
              <Button variant="light" onClick={() => setIsUploadOpen(false)} disabled={isUploading}>
                Отмена
              </Button>
              <Button onClick={() => void handleUploadTemplate()} disabled={!canUpload} loading={isUploading}>
                Загрузить
              </Button>
            </Group>
          </Stack>
        </Modal>

        <Modal
          opened={isPreviewOpen}
          onClose={() => setIsPreviewOpen(false)}
          title="Просмотр шаблона"
          centered
          size="85%"
          radius="lg"
        >
          {isPreviewLoading ? (
            <Group gap="xs" align="center">
              <Loader size="sm" />
              <Text size="sm" c="dimmed">
                Загружаем шаблон...
              </Text>
            </Group>
          ) : previewTemplate ? (
            <Stack gap="md">
              <Group justify="space-between" align="flex-start" wrap="wrap">
                <div>
                  <Title order={4}>{previewTemplate.name}</Title>
                  <Text size="sm" c="dimmed">
                    {previewTemplate.source_filename}
                  </Text>
                </div>
                <Group gap="xs" wrap="wrap">
                  <Badge variant="light">Слайды: {previewTemplate.slides.length}</Badge>
                  <Badge variant="light">Обновлено: {formatDateTime(previewTemplate.updated_at)}</Badge>
                </Group>
              </Group>

              <Group gap="sm" wrap="wrap">
                <Button
                  variant="light"
                  color="teal"
                  onClick={() => void handleLoadBrandbook()}
                  disabled={!canLoadBrandbook}
                  loading={isLoadingBrandbook}
                >
                  Загрузить brandbook
                </Button>
                <Button
                  variant="light"
                  color="grape"
                  onClick={() => void handleExtractBrandbook()}
                  disabled={!canExtractBrandbook}
                  loading={isExtractingBrandbook}
                >
                  Переизвлечь стиль
                </Button>
                <Button
                  variant="light"
                  color="indigo"
                  onClick={() =>
                    router.push(
                      `/matcher?sourceKind=template&sourceId=${encodeURIComponent(previewTemplate.id)}`,
                    )
                  }
                >
                  Подобрать слайды
                </Button>
                <Button
                  onClick={() => void handleCreateFromTemplate()}
                  disabled={!canCreateFromTemplate}
                  loading={isCreatingFromTemplate}
                >
                  Создать презентацию
                </Button>
              </Group>

              <SimpleGrid cols={{ base: 1, xl: 3 }} spacing="md">
                <Card withBorder radius="md" p="sm" style={{ gridColumn: "span 1" }}>
                  <Stack gap="xs">
                    <Title order={5}>Brandbook</Title>
                    {previewBrandbook ? (
                      <BrandbookCard brandbook={previewBrandbook} observations={previewBrandbookTrace} />
                    ) : (
                      <Text size="sm" c="dimmed">
                        Brandbook пока не загружен.
                      </Text>
                    )}
                  </Stack>
                </Card>

                <Card withBorder radius="md" p="sm" style={{ gridColumn: "span 2" }}>
                  <Stack gap="xs">
                    <Title order={5}>Слайды шаблона</Title>
                    <ScrollArea h={540} offsetScrollbars>
                      <SimpleGrid cols={{ base: 1, sm: 2 }} spacing="sm" pr="xs">
                        {previewTemplate.slides.map((slide) => (
                          <SlideThumbnail key={slide.id} slide={slide} />
                        ))}
                      </SimpleGrid>
                    </ScrollArea>
                  </Stack>
                </Card>
              </SimpleGrid>
            </Stack>
          ) : (
            <Text c="dimmed" size="sm">
              Не удалось загрузить шаблон.
            </Text>
          )}
        </Modal>
      </Stack>
    </WorkspaceShell>
  );
}
