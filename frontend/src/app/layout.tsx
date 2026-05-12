import "@mantine/core/styles.css";
import type { Metadata } from "next";
import { ColorSchemeScript, MantineProvider, createTheme, mantineHtmlProps } from "@mantine/core";

import { SessionProvider } from "@/components/session-provider";

import "./globals.css";

export const metadata: Metadata = {
  title: "NovaBanner AI Studio",
  description: "Генерация и редактирование корпоративных презентаций с ИИ",
};

const theme = createTheme({
  primaryColor: "teal",
  fontFamily: '"IBM Plex Sans", "Segoe UI", sans-serif',
  defaultRadius: "md",
});

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="ru" {...mantineHtmlProps}>
      <head>
        <ColorSchemeScript />
      </head>
      <body>
        <MantineProvider theme={theme} defaultColorScheme="light">
          <SessionProvider>{children}</SessionProvider>
        </MantineProvider>
      </body>
    </html>
  );
}
