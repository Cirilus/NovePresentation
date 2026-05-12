"use client";

import { useState } from "react";

import { Alert, Button, Card, Group, PasswordInput, Stack, Text, TextInput, Title } from "@mantine/core";

import { useSession } from "@/components/session-provider";

export function AuthPanel() {
  const { loginUser, isAuthenticating } = useSession();
  const [username, setUsername] = useState("admin");
  const [password, setPassword] = useState("novabanner");
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async () => {
    setError(null);
    try {
      await loginUser(username.trim(), password);
    } catch (authError) {
      setError(authError instanceof Error ? authError.message : "Ошибка авторизации");
    }
  };

  return (
    <div className="auth-root">
      <Card withBorder shadow="md" radius="xl" className="auth-card">
        <Stack gap="md">
          <div>
            <Title order={2}>NovaBanner</Title>
            <Text c="dimmed" size="sm">
              ИИ-сервис для генерации и редактирования корпоративных презентаций
            </Text>
          </div>

          <TextInput
            label="Логин"
            value={username}
            onChange={(event) => setUsername(event.currentTarget.value)}
            autoComplete="username"
          />
          <PasswordInput
            label="Пароль"
            value={password}
            onChange={(event) => setPassword(event.currentTarget.value)}
            autoComplete="current-password"
          />

          <Group justify="space-between" align="center">
            <Text size="xs" c="dimmed">
              По умолчанию: `admin / novabanner`
            </Text>
            <Button onClick={handleSubmit} loading={isAuthenticating}>
              Войти
            </Button>
          </Group>

          {error && (
            <Alert color="red" title="Ошибка входа">
              {error}
            </Alert>
          )}
        </Stack>
      </Card>
    </div>
  );
}
