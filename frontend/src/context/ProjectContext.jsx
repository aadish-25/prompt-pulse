import { createContext, useContext, useState, useEffect, useCallback, useRef } from 'react';
import {
  api,
  apiGetProjects,
  apiGetProject,
  apiCreateProject,
  apiUpdateProject,
  apiDeleteProject,
  apiGetModels,
  apiGetProjectSettings,
  apiUpdateProjectSettings,
  apiGetPrompts,
  apiGetSummary,
  apiGetCitations,
  apiGetResults,
  apiGetQuota,
} from '../services/api';
import { useAuth } from './AuthContext';

const ProjectContext = createContext(null);

export function ProjectProvider({ children }) {
  const { isAuthenticated, tokenReady } = useAuth();
  const [projects, setProjects] = useState([]);
  const [projectId, setProjectId] = useState(() => {
    try {
      return sessionStorage.getItem('promptpulse_project') || '';
    } catch {
      return '';
    }
  });
  const [project, setProject] = useState(null);
  const [models, setModels] = useState({ default_model: '', supported_models: [] });
  const [selectedModel, setSelectedModel] = useState('');
  const [selectedModels, setSelectedModels] = useState(['OR: openai/gpt-4o-mini']);
  const [projectConfig, setProjectConfig] = useState({
    frequency: 'manual',
    models: ['OR: openai/gpt-4o-mini'],
    autoRun: false,
    scheduleTime: '09:00',
    brandContext: {},
  });
  const [prompts, setPrompts] = useState([]);
  const [summary, setSummary] = useState(null);
  const [citations, setCitations] = useState([]);
  const [results, setResults] = useState([]);
  const [quota, setQuota] = useState(null);
  const [activeBatch, setActiveBatch] = useState(null);
  const [pageLoading, setPageLoading] = useState(false);
  const [error, setError] = useState('');

  const loadProjectData = useCallback(async (id, quiet = false) => {
    if (!id) return false;
    if (!quiet) setPageLoading(true);
    setError('');
    const tasks = await Promise.allSettled([
      apiGetProject(id),
      apiGetPrompts(id),
      apiGetSummary(id),
      apiGetCitations(id),
      apiGetResults(id),
      apiGetQuota(id),
      apiGetProjectSettings(id),
    ]);
    const [p, pr, su, ci, re, qu, settings] = tasks;
    if (p.status === 'fulfilled') setProject(p.value);
    if (settings.status === 'fulfilled') {
      const cfg = settings.value;
      const savedModels = cfg.models?.length ? cfg.models : ['OR: openai/gpt-4o-mini'];
      setProjectConfig({
        models: savedModels,
        brandContext: cfg.brand_context || {},
        frequency: cfg.schedule?.frequency || 'manual',
        autoRun: !!cfg.schedule?.enabled,
        scheduleTime: cfg.schedule?.time || '09:00',
      });
      setSelectedModels(savedModels);
    }
    if (pr.status === 'fulfilled') setPrompts(pr.value);
    if (su.status === 'fulfilled') setSummary(su.value);
    if (ci.status === 'fulfilled') setCitations(ci.value);
    if (re.status === 'fulfilled') setResults(re.value);
    if (qu.status === 'fulfilled') setQuota(qu.value);

    const failed = tasks.find((x) => x.status === 'rejected');
    if (failed && !quiet) {
      setError(failed.reason?.message || 'Some project data could not be loaded.');
    }
    if (!quiet) setPageLoading(false);
    return !failed;
  }, []);

  const loadProjects = useCallback(async () => {
    try {
      const list = await apiGetProjects();
      setProjects(list);
      const wanted = list.some((p) => String(p.id) === String(projectId))
        ? String(projectId)
        : list[0]
        ? String(list[0].id)
        : '';
      setProjectId(wanted);
      if (wanted) {
        sessionStorage.setItem('promptpulse_project', wanted);
      } else {
        sessionStorage.removeItem('promptpulse_project');
      }
      return wanted;
    } catch (e) {
      setError(e.message || 'Failed to load projects');
      return '';
    }
  }, [projectId]);

  useEffect(() => {
    if (!isAuthenticated || !tokenReady) {
      setProjects([]);
      setProject(null);
      setProjectId('');
      setPrompts([]);
      setSummary(null);
      setCitations([]);
      setResults([]);
      return;
    }

    (async () => {
      try {
        const modelData = await apiGetModels();
        setModels(modelData);
        setSelectedModel(modelData.default_model || '');
      } catch (e) {
        console.warn('Failed to load models:', e);
      }
      const id = await loadProjects();
      if (id) {
        await loadProjectData(id, true);
      }
    })();
  }, [isAuthenticated, tokenReady, loadProjects, loadProjectData]);

  useEffect(() => {
    if (!tokenReady || !isAuthenticated || !projectId) return;
    sessionStorage.setItem('promptpulse_project', projectId);
    loadProjectData(projectId);
  }, [projectId, tokenReady, isAuthenticated, loadProjectData]);

  const selectProject = (id) => {
    setProjectId(String(id));
    sessionStorage.setItem('promptpulse_project', String(id));
  };

  const saveProjectConfig = async () => {
    if (!project) return;
    const payload = {
      models: projectConfig.models || [],
      brand_context: projectConfig.brandContext || {},
      schedule: {
        frequency: projectConfig.frequency || 'manual',
        enabled: projectConfig.frequency !== 'manual',
        timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC',
        time: projectConfig.scheduleTime || '09:00',
      },
    };
    const saved = await apiUpdateProjectSettings(project.id, payload);
    setProjectConfig((old) => ({
      ...old,
      brandContext: saved.brand_context || old.brandContext,
      models: saved.models || old.models,
      frequency: saved.schedule?.frequency || old.frequency,
      scheduleTime: saved.schedule?.time || old.scheduleTime,
    }));
    setSelectedModels(saved.models || []);
    return saved;
  };

  return (
    <ProjectContext.Provider
      value={{
        projects,
        projectId,
        setProjectId: selectProject,
        project,
        setProject,
        models,
        selectedModel,
        setSelectedModel,
        selectedModels,
        setSelectedModels,
        projectConfig,
        setProjectConfig,
        prompts,
        setPrompts,
        summary,
        setSummary,
        citations,
        setCitations,
        results,
        setResults,
        quota,
        setQuota,
        activeBatch,
        setActiveBatch,
        pageLoading,
        error,
        setError,
        loadProjects,
        loadProjectData,
        saveProjectConfig,
      }}
    >
      {children}
    </ProjectContext.Provider>
  );
}

export function useProject() {
  const context = useContext(ProjectContext);
  if (!context) {
    throw new Error('useProject must be used within a ProjectProvider');
  }
  return context;
}
