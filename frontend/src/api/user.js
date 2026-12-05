import { api } from './client';

export const userApi = {
  register: (payload) => api.post('/users/register', payload),
};