"use client";

import { Badge, Group, Stack, Text } from "@mantine/core";

import { BrandbookProfile } from "@/lib/types";

interface BrandbookCardProps {
  brandbook: BrandbookProfile;
  observations?: string[];
}

export function BrandbookCard({ brandbook, observations = [] }: BrandbookCardProps) {
  return (
    <Stack gap={6}>
      <Group gap="xs" wrap="wrap">
        <Badge variant="light" color="teal">
          Источник: {brandbook.source}
        </Badge>
        <Badge variant="light" color="blue">
          confidence: {brandbook.confidence.toFixed(2)}
        </Badge>
      </Group>

      {brandbook.primary_colors.length > 0 && (
        <Text size="sm">Основные цвета: {brandbook.primary_colors.slice(0, 8).join(", ")}</Text>
      )}
      {brandbook.font_families.length > 0 && (
        <Text size="sm">Шрифты: {brandbook.font_families.slice(0, 8).join(", ")}</Text>
      )}
      {brandbook.tone_keywords.length > 0 && (
        <Text size="sm">Тон: {brandbook.tone_keywords.slice(0, 8).join(", ")}</Text>
      )}
      {brandbook.layout_principles.length > 0 && (
        <Text size="sm">Композиция: {brandbook.layout_principles.slice(0, 6).join(", ")}</Text>
      )}
      {observations.length > 0 && (
        <Text size="xs" c="dimmed">
          Trace: {observations.slice(0, 6).join(" | ")}
        </Text>
      )}
    </Stack>
  );
}
