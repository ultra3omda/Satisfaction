import { api } from './api';
import type { User } from '@/types';

export async function fetchMe(): Promise<User> {
  const { data } = await api.get<User>('/api/auth/me');
  return data;
}

export async function login(email: string, password: string): Promise<User> {
  const { data } = await api.post<{ user: User }>('/api/auth/login', { email, password });
  return data.user;
}

export async function logout(): Promise<void> {
  await api.post('/api/auth/logout');
}
