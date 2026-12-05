import { api } from './client';

export const authApi = {
  current: () => api.get('/users/me'),
  login: (payload) => api.post('/auth/login', payload),
  logout: () => api.post('/auth/logout'),
};