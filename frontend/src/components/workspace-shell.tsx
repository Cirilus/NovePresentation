"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { type ReactNode } from "react";

import { ActionIcon, Badge, Button, Group, Loader, Paper, Stack, Text, Title, Tooltip } from "@mantine/core";

import { AuthPanel } from "@/components/auth-panel";
import { useSession } from "@/components/session-provider";

interface WorkspaceShellProps {
  title: string;
  subtitle: string;
  children: ReactNode;
  onRefresh?: () => Promise<void> | void;
  isRefreshing?: boolean;
}

const navItems = [
  { href: "/", label: "Панель" },
  { href: "/templates", label: "Шаблоны" },
  { href: "/matcher", label: "Подбор слайдов" },
];

export function WorkspaceShell({
  title,
  subtitle,
  children,
  onRefresh,
  isRefreshing = false,
}: WorkspaceShellProps) {
  const pathname = usePathname();
  const { user, authChecked, logoutUser } = useSession();

  if (!authChecked) {
    return (
      <div className="auth-root">
        <Loader />
      </div>
    );
  }

  if (!user) {
    return <AuthPanel />;
  }

  return (
    <main className="workspace-root">
      <Paper withBorder radius="xl" p="lg" className="workspace-topbar">
        <Stack gap="md">
          <Group justify="space-between" align="start" wrap="wrap">
            <div>
              <Title order={2}>{title}</Title>
              <Text c="dimmed" size="sm">
                {subtitle}
              </Text>
            </div>

            <Group gap="xs" wrap="wrap">
              <Badge variant="light" color="teal">
                {user.display_name}
              </Badge>
              {onRefresh && (
                <Tooltip label="Обновить данные">
                  <ActionIcon
                    variant="light"
                    color="blue"
                    onClick={() => void onRefresh()}
                    loading={isRefreshing}
                    aria-label="Обновить данные"
                  >
                    ↻
                  </ActionIcon>
                </Tooltip>
              )}
              <Button variant="light" color="red" onClick={logoutUser}>
                Выйти
              </Button>
            </Group>
          </Group>

          <Group gap="xs" wrap="wrap">
            {navItems.map((item) => {
              const active = pathname === item.href;
              return (
                <Button
                  key={item.href}
                  component={Link}
                  href={item.href}
                  variant={active ? "filled" : "light"}
                >
                  {item.label}
                </Button>
              );
            })}
          </Group>
        </Stack>
      </Paper>

      <div className="workspace-content">{children}</div>
    </main>
  );
}
