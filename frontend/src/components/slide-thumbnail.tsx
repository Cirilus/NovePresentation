"use client";

import { Badge, Card, Group, Stack, Text } from "@mantine/core";

import { SlideElement, SlideModel } from "@/lib/types";

interface SlideThumbnailProps {
  slide: SlideModel;
  score?: number;
  matchedSignals?: string[];
  title?: string;
  onClick?: () => void;
}

const kindPalette: Record<SlideElement["kind"], { bg: string; border: string; label: string }> = {
  text: { bg: "#f5f9ff", border: "#b6d0f8", label: "T" },
  image: { bg: "#f2f4f7", border: "#c8d0da", label: "IMG" },
  table: { bg: "#effaf5", border: "#9fd6b8", label: "TB" },
  chart: { bg: "#fff7eb", border: "#f2c078", label: "CH" },
  shape: { bg: "#f3f3ff", border: "#b9b7f0", label: "SH" },
  group: { bg: "#f8f8f8", border: "#d6d6d6", label: "GR" },
  media: { bg: "#f9eef8", border: "#d8a8d0", label: "MD" },
  placeholder: { bg: "#f0f8ff", border: "#9ec7e7", label: "PH" },
  unknown: { bg: "#f4f4f4", border: "#cdcdcd", label: "?" },
};

function truncate(text: string, max = 110): string {
  if (text.length <= max) {
    return text;
  }
  return `${text.slice(0, max - 1)}…`;
}

export function SlideThumbnail({
  slide,
  score,
  matchedSignals = [],
  title,
  onClick,
}: SlideThumbnailProps) {
  const sortedElements = [...slide.elements].sort((a, b) => a.shape_id - b.shape_id).slice(0, 80);

  return (
    <Card
      withBorder
      radius="md"
      p="sm"
      style={{ cursor: onClick ? "pointer" : "default" }}
      onClick={onClick}
    >
      <Stack gap={6}>
        <Group justify="space-between" align="flex-start" wrap="nowrap">
          <div>
            <Text fw={600} size="sm" lineClamp={1}>
              {title || slide.title || slide.id}
            </Text>
            <Text size="xs" c="dimmed">
              {slide.id} · элементов: {slide.elements.length}
            </Text>
          </div>
          {typeof score === "number" && (
            <Badge variant="light" color="grape">
              {score.toFixed(3)}
            </Badge>
          )}
        </Group>

        <div className="slide-thumb-canvas">
          {sortedElements.map((element) => {
            const palette = kindPalette[element.kind];
            const text = element.kind === "text" ? truncate(element.text.replace(/\s+/g, " ")) : palette.label;
            return (
              <div
                key={element.id}
                className="slide-thumb-element"
                style={{
                  left: `${element.x * 100}%`,
                  top: `${element.y * 100}%`,
                  width: `${element.width * 100}%`,
                  height: `${element.height * 100}%`,
                  background: palette.bg,
                  borderColor: palette.border,
                }}
                title={`${element.id} · ${element.kind}`}
              >
                <span>{text || palette.label}</span>
              </div>
            );
          })}
        </div>

        {matchedSignals.length > 0 && (
          <Text size="xs" c="dimmed" lineClamp={2}>
            Сигналы: {matchedSignals.slice(0, 6).join(", ")}
          </Text>
        )}
      </Stack>
    </Card>
  );
}
