import React from 'react';
import { RouterProvider } from 'react-router';
import { router } from './routes';
import { AuthProvider, useAuth } from '@/lib/auth';
import { Login } from './pages/Login';

function AuthGate() {
  const { checked, required, authenticated } = useAuth();

  if (!checked) {
    return (
      <div className="min-h-screen bg-[#0A0A0F] flex items-center justify-center">
        <div className="w-5 h-5 border-2 border-white/10 border-t-[#7C6AEF] rounded-full animate-spin" />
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
    <AuthProvider>
      <AuthGate />
    </AuthProvider>
  );
}
