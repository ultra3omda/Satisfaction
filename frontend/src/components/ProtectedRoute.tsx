import { useEffect, useState, type ReactNode } from 'react';
import { Navigate } from 'react-router-dom';
import { fetchMe } from '@/lib/auth';
import type { User } from '@/types';

export default function ProtectedRoute({ children }: { children: ReactNode }) {
  const [state, setState] = useState<'loading' | User | null>('loading');

  useEffect(() => {
    fetchMe().then(setState).catch(() => setState(null));
  }, []);

  if (state === 'loading') {
    return <div className="flex h-screen items-center justify-center">Chargement…</div>;
  }
  if (state === null) return <Navigate to="/login" replace />;
  return <>{children}</>;
}
