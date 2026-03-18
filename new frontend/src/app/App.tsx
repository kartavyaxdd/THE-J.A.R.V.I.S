import React from 'react';
import { RouterProvider } from 'react-router';
import { ThemeProvider } from 'next-themes';
import { router } from './routes';
import { AuthProvider, useAuth } from '@/lib/auth';
import { Login } from './pages/Login';

function AuthGate() {
  const { checked, required, authenticated } = useAuth();

  if (!checked) {
    return (
      <div className="min-h-screen flex items-center justify-center px-4" style={{ background: "var(--app-bg)" }}>
        <div className="jarvis-surface-strong flex items-center gap-3 px-5 py-4">
          <div
            className="h-4 w-4 rounded-full border-2 border-transparent animate-spin"
            style={{ borderTopColor: "var(--app-accent)", borderRightColor: "color-mix(in srgb, var(--app-accent) 45%, transparent)" }}
          />
          <span className="text-sm jarvis-muted">Loading J.A.R.V.I.S...</span>
        </div>
      </div>
    );
  }

  if (required && !authenticated) {
    return <Login />;
  }

  return <RouterProvider router={router} />;
}

export default function App() {
  return (
    <ThemeProvider attribute="class" defaultTheme="light" enableSystem={false} storageKey="jarvis-theme-mode" disableTransitionOnChange>
      <AuthProvider>
        <AuthGate />
      </AuthProvider>
    </ThemeProvider>
  );
}
