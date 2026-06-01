import { create } from 'zustand';
import { apiGet, apiPost, apiPatch, apiDelete } from '../lib/api';
import type { Project } from '../types/project';

interface ProjectStore {
  projects: Project[];
  current: Project | null;
  loading: boolean;
  fetchProjects: () => Promise<void>;
  fetchProject: (id: string) => Promise<void>;
  createProject: (data: CreateProject) => Promise<Project>;
  updateProject: (id: string, data: Partial<CreateProject>) => Promise<void>;
  deleteProject: (id: string) => Promise<void>;
}

interface CreateProject {
  name: string;
  description?: string;
  target_subnets?: string[];
  gateway?: string;
  interface?: string;
}

export const useProjectStore = create<ProjectStore>((set, get) => ({
  projects: [],
  current: null,
  loading: false,

  fetchProjects: async () => {
    set({ loading: true });
    const res = await apiGet<{ projects: Project[] }>('/api/projects');
    set({ projects: res.projects, loading: false });
  },

  fetchProject: async (id: string) => {
    set({ loading: true });
    try {
      const project = await apiGet<Project>(`/api/projects/${id}`);
      set({ current: project, loading: false });
    } catch {
      set({ current: null, loading: false });
      throw new Error('Project not found');
    }
  },

  createProject: async (data: CreateProject) => {
    const project = await apiPost<Project>('/api/projects', data);
    set((s) => ({ projects: [project, ...s.projects] }));
    return project;
  },

  updateProject: async (id: string, data: Partial<CreateProject>) => {
    const project = await apiPatch<Project>(`/api/projects/${id}`, data);
    set((s) => ({
      projects: s.projects.map((p) => (p.id === id ? project : p)),
      current: s.current?.id === id ? project : s.current,
    }));
  },

  deleteProject: async (id: string) => {
    await apiDelete(`/api/projects/${id}`);
    set((s) => ({
      projects: s.projects.filter((p) => p.id !== id),
      current: s.current?.id === id ? null : s.current,
    }));
  },
}));
