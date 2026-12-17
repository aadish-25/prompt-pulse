import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import {
  apiGetCitations,
  apiGetModels,
  apiGetProject,
  apiGetProjectSettings,
  apiGetProjects,
  apiGetPrompts,
  apiGetTrial,
  apiGetRunStats,
  apiGetSummary,
  apiUpdateProjectSettings,
  CACHE_REFRESHED_EVENT,
} from '../services/api';
import { DEFAULT_ENGINE } from '../constants/providers';
import { useAuth } from './AuthContext';

const ProjectContext = createContext(null);
const STORAGE_KEY = 'promptpulse_project';

const readStoredId = () => {
  try {
    return sessionStorage.getItem(STORAGE_KEY) || '';
  } catch {
    return '';
  }
};
const storeId = (id) => {
  try {
    if (id) sessionStorage.setItem(STORAGE_KEY, String(id));
    else sessionStorage.removeItem(STORAGE_KEY);
  } catch {
    /* storage unavailable */
  }
};

const DEFAULT_CONFIG = {
  frequency: 'manual',
  models: [DEFAULT_ENGINE],
  scheduleTime: '09:00',
  brandContext: {},
};

const EMPTY_DATA = { project: null, prompts: [], summary: null, citations: [], runStats: null, trial: null, version: 0 };

function configFromSettings(cfg) {
  return {
    models: cfg?.models?.length ? cfg.models : [DEFAULT_ENGINE],
    brandContext: cfg?.brand_context || {},
    frequency: cfg?.schedule?.enabled === false ? 'manual' : cfg?.schedule?.frequency || 'manual',
    scheduleTime: cfg?.schedule?.time || '09:00',
    timezone: cfg?.schedule?.timezone || '',
    scheduleStatus: cfg?.schedule_status || '',
    lastScheduledRunAt: cfg?.last_scheduled_run_at || null,
  };
}

export const browserTimeZone = () => Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC';

export function settingsPayload(config) {
  return {
    models: config.models || [],
    brand_context: config.brandContext || {},
    schedule: {
      frequency: config.frequency || 'manual',
      enabled: (config.frequency || 'manual') !== 'manual',
      // Keep the zone the schedule was set in; a save from another zone mustn't move it.
      timezone: config.timezone || browserTimeZone(),
      time: config.scheduleTime || '09:00',
    },
  };
}

export function ProjectProvider({ children }) {
  const { isAuthenticated } = useAuth();

  // 'idle' (signed out) → 'loading' → 'ready'. The UI must not show the
  // "create your first project" state until this is 'ready'.
  const [projectsStatus, setProjectsStatus] = useState('idle');
  const [projects, setProjects] = useState([]);
  const [projectId, setProjectIdState] = useState('');
  const [data, setData] = useState(EMPTY_DATA);
  const [dataProjectId, setDataProjectId] = useState('');
  const [models, setModels] = useState({ default_model: '', supported_models: [] });
  const [projectConfig, setProjectConfig] = useState(DEFAULT_CONFIG);
  const [activeCycle, setActiveCycle] = useState(null);
  const [pageLoading, setPageLoading] = useState(false);
  const [loadError, setLoadError] = useState('');

  // Responses for a project the user has already switched away from are dropped.
  const requestSeq = useRef(0);

  /** Re-reads the free-trial allowance, e.g. right after a run or suggestion used some. */
  const refreshTrial = useCallback(async () => {
    try {
      const trial = await apiGetTrial();
      setData((old) => ({ ...old, trial }));
    } catch {
      /* the next project load retries */
    }
  }, []);

  // Every reading goes through the API cache, so opening a project seen before this
  // session (or reloading after a change) only fetches what isn't cached. The free-trial
  // allowance belongs to the account, not the project: it is read on sign-in and after
  // anything that uses it (refreshTrial), not on every project switch.
  const loadProjectData = useCallback(async (id, { quiet = false } = {}) => {
    if (!id) return;
    const seq = ++requestSeq.current;
    if (!quiet) setPageLoading(true);
    const [p, prompts, summary, citations, runStats, settings] = await Promise.allSettled([
      apiGetProject(id),
      apiGetPrompts(id),
      apiGetSummary(id),
      apiGetCitations(id),
      apiGetRunStats(id),
      apiGetProjectSettings(id),
    ]);
    if (seq !== requestSeq.current) return;

    const value = (r, fallback) => (r.status === 'fulfilled' ? r.value : fallback);
    setData((old) => {
      const same = String(old.project?.id) === String(id);
      return {
        project: value(p, same ? old.project : null),
        prompts: value(prompts, same ? old.prompts : []),
        summary: value(summary, same ? old.summary : null),
        citations: value(citations, same ? old.citations : []),
        runStats: value(runStats, same ? old.runStats : null),
        trial: old.trial,
        // Bumped on every load so pages that fetch their own run data refetch too.
        version: old.version + 1,
      };
    });
    if (settings.status === 'fulfilled') setProjectConfig(configFromSettings(settings.value));
    setDataProjectId(String(id));

    const failed = [p, prompts, summary, citations, runStats, settings].find((r) => r.status === 'rejected');
    setLoadError(failed && !failed.reason?.isAuthExpired ? failed.reason?.message || 'Some project data could not be loaded.' : '');
    if (!quiet) setPageLoading(false);
  }, []);

  /** Reloads the project list and selects `preferredId`, the current project, or the first one. */
  const refreshProjects = useCallback(async (preferredId) => {
    const list = await apiGetProjects();
    setProjects(list);
    setProjectIdState((current) => {
      const wanted = [preferredId, current, readStoredId()].map((x) => (x ? String(x) : '')).find((x) => x && list.some((p) => String(p.id) === x));
      const next = wanted || (list[0] ? String(list[0].id) : '');
      storeId(next);
      return next;
    });
    setProjectsStatus('ready');
    return list;
  }, []);

  // Sign-in / sign-out.
  useEffect(() => {
    if (!isAuthenticated) {
      requestSeq.current += 1;
      setProjectsStatus('idle');
      setProjects([]);
      setProjectIdState('');
      setData(EMPTY_DATA);
      setDataProjectId('');
      setActiveCycle(null);
      setProjectConfig(DEFAULT_CONFIG);
      return;
    }
    setProjectsStatus('loading');
    apiGetModels()
      .then(setModels)
      .catch(() => {});
    refreshTrial();
    refreshProjects().catch((e) => {
      setLoadError(e.message || 'Could not load your projects.');
      setProjectsStatus('ready');
    });
  }, [isAuthenticated, refreshProjects, refreshTrial]);

  // Project switch.
  useEffect(() => {
    if (!isAuthenticated || !projectId) return;
    setActiveCycle(null);
    loadProjectData(projectId);
  }, [isAuthenticated, projectId, loadProjectData]);

  // A cached reading was refreshed in the background and changed: redraw from the
  // cache (no new request). Several refreshes close together cause one redraw.
  useEffect(() => {
    if (!isAuthenticated) return undefined;
    let timer = 0;
    const onRefreshed = (e) => {
      const path = e.detail?.path || '';
      if (path === '/projects') {
        apiGetProjects().then(setProjects).catch(() => {});
        return;
      }
      if (!projectId || !(path === `/projects/${projectId}` || path.startsWith(`/projects/${projectId}/`) || path.startsWith(`/projects/${projectId}?`))) return;
      window.clearTimeout(timer);
      timer = window.setTimeout(() => loadProjectData(projectId, { quiet: true }), 300);
    };
    window.addEventListener(CACHE_REFRESHED_EVENT, onRefreshed);
    return () => {
      window.removeEventListener(CACHE_REFRESHED_EVENT, onRefreshed);
      window.clearTimeout(timer);
    };
  }, [isAuthenticated, projectId, loadProjectData]);

  const selectProject = useCallback((id) => {
    storeId(id);
    setProjectIdState(String(id));
  }, []);

  const saveProjectConfig = useCallback(
    async (config) => {
      if (!projectId) return;
      const saved = await apiUpdateProjectSettings(projectId, settingsPayload(config));
      setProjectConfig(configFromSettings(saved));
    },
    [projectId]
  );

  const setPrompts = useCallback((updater) => setData((d) => ({ ...d, prompts: updater(d.prompts) })), []);
  const setProject = useCallback((project) => setData((d) => ({ ...d, project })), []);

  // While switching, `data` still holds the previous project's numbers. Expose
  // the project only once its own data has arrived.
  const ready = projectId && dataProjectId === projectId;

  const value = useMemo(
    () => ({
      projectsStatus,
      projects,
      projectId,
      selectProject,
      refreshProjects,
      project: ready ? data.project : null,
      projectLoading: Boolean(projectId) && !ready,
      prompts: ready ? data.prompts : [],
      summary: ready ? data.summary : null,
      citations: ready ? data.citations : [],
      runStats: ready ? data.runStats : null,
      dataVersion: data.version,
      trial: data.trial,
      refreshTrial,
      setPrompts,
      setProject,
      models,
      projectConfig,
      setProjectConfig,
      saveProjectConfig,
      activeCycle,
      setActiveCycle,
      pageLoading,
      loadError,
      setLoadError,
      loadProjectData,
    }),
    [
      projectsStatus,
      projects,
      projectId,
      selectProject,
      refreshProjects,
      ready,
      data,
      refreshTrial,
      setPrompts,
      setProject,
      models,
      projectConfig,
      saveProjectConfig,
      activeCycle,
      pageLoading,
      loadError,
      loadProjectData,
    ]
  );

  return <ProjectContext.Provider value={value}>{children}</ProjectContext.Provider>;
}

export function useProject() {
  const context = useContext(ProjectContext);
  if (!context) throw new Error('useProject must be used within a ProjectProvider');
  return context;
}
