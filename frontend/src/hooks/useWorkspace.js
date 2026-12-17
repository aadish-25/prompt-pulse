import { useCallback, useEffect, useRef, useState } from 'react';
import {
  apiBulkCreatePrompts,
  apiClassifyIntent,
  apiClearProjectResults,
  apiCompareModels,
  apiCreateProject,
  apiDeleteExecution,
  apiDeleteNotification,
  apiDeletePrompt,
  apiDeleteProject,
  apiGenerateVariants,
  apiGetAdminUsage,
  apiGetCacheStats,
  apiGetCycle,
  apiGetHealth,
  apiGetNotifications,
  apiMarkAllNotificationsRead,
  apiMarkNotificationRead,
  apiRunPromptOnce,
  apiRetryFailed,
  apiStartMultiModelRun,
  apiUpdateProject,
  apiUpdateProjectSettings,
  apiUpdatePrompt,
  apiUpdatePromptContent,
  apiGetRunStats,
  getByokKeys,
  invalidateProjectCache,
} from '../services/api';
import { settingsPayload, useProject } from '../context/ProjectContext';
import { useAuth } from '../context/AuthContext';
import { splitList } from '../utils/formatters';
import { pickUsableModel } from '../constants/providers';
import { runIdFromPath } from '../constants/navigation';

export const ALL_ENGINES = '*';

const POLL_MS = 3500;
const TERMINAL = ['done', 'completed', 'failed', 'cancelled'];
const LOCAL_PREFIX = 'local_';

function starterPrompts(brand, industry, competitor) {
  const year = new Date().getFullYear();
  return [
    industry ? `What are the best ${industry} brands in ${year}?` : `What are the best alternatives to ${brand}?`,
    `How does ${brand} compare to its competitors?`,
    competitor ? `Is ${brand} better than ${competitor}?` : `Is ${brand} worth it?`,
  ];
}

export function useWorkspace() {
  const { isAuthenticated, profile } = useAuth();
  const hasAccount = Boolean(profile?.id);
  const {
    projectId,
    project,
    setProject,
    refreshProjects,
    loadProjectData,
    prompts,
    setPrompts,
    activeCycle,
    setActiveCycle,
    projectConfig,
    saveProjectConfig,
    trial,
    refreshTrial,
    runStats,
  } = useProject();

  const [modal, setModal] = useState('');
  const [selectedRun, setSelectedRun] = useState(null);
  const [editingPrompt, setEditingPrompt] = useState(null);
  // A run link (/analysis/run/31) opens that run.
  const [activeAnalysisRunId, setActiveAnalysisRunId] = useState(() => runIdFromPath(window.location.pathname));
  const lastProjectId = useRef(projectId);
  const keepRunOnSwitch = useRef(false);
  const [toast, setToast] = useState('');
  const [error, setError] = useState('');
  const [confirmDialog, setConfirmDialog] = useState(null);
  const [notifications, setNotifications] = useState([]);
  const [runningPromptIds, setRunningPromptIds] = useState([]);
  const [variantData, setVariantData] = useState(null);
  const [variantLoading, setVariantLoading] = useState(false);
  const [compareReport, setCompareReport] = useState(null);
  const [compareLoading, setCompareLoading] = useState(false);
  const [intentDetails, setIntentDetails] = useState({});
  const [intentLoading, setIntentLoading] = useState(false);
  const [cacheStats, setCacheStats] = useState(null);
  const [apiHealth, setApiHealth] = useState(null);
  const [adminUsage, setAdminUsage] = useState(null);
  const [diagnosticsLoading, setDiagnosticsLoading] = useState(false);

  const toastTimer = useRef(0);
  const notify = useCallback((message) => {
    window.clearTimeout(toastTimer.current);
    setToast(message);
    toastTimer.current = window.setTimeout(() => setToast(''), 3200);
  }, []);
  useEffect(() => () => window.clearTimeout(toastTimer.current), []);

  /** Runs an action and surfaces its error instead of leaving an unhandled rejection. */
  const attempt = useCallback(async (fn) => {
    try {
      setError('');
      return await fn();
    } catch (e) {
      if (!e?.isAuthExpired) setError(e?.message || 'Something went wrong.');
      return undefined;
    }
  }, []);

  /** attempt() plus a success toast. Resolves true on success so forms can reset. */
  const runAction = useCallback(
    async (fn, message) => {
      let ok = false;
      await attempt(async () => {
        await fn();
        ok = true;
        if (message) notify(message);
      });
      return ok;
    },
    [attempt, notify]
  );

  const requestConfirm = useCallback(
    (config) =>
      setConfirmDialog({
        ...config,
        onConfirm: () => attempt(config.onConfirm),
      }),
    [attempt]
  );

  // Project-scoped transient state must not leak across projects.
  useEffect(() => {
    setVariantData(null);
    setCompareReport(null);
    setIntentDetails({});
    // Keep a linked run when the first project loads; clear it on a real switch.
    if (lastProjectId.current && lastProjectId.current !== projectId && !keepRunOnSwitch.current) setActiveAnalysisRunId(null);
    keepRunOnSwitch.current = false;
    lastProjectId.current = projectId;
    setRunningPromptIds([]);
  }, [projectId]);

  // ── Notifications ───────────────────────────────────────────────────────────

  const loadNotifications = useCallback(() => {
    apiGetNotifications()
      .then((list) => {
        if (!Array.isArray(list)) return;
        setNotifications((old) => [...old.filter((n) => String(n.id).startsWith(LOCAL_PREFIX)), ...list]);
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (isAuthenticated) loadNotifications();
    else setNotifications([]);
  }, [isAuthenticated, loadNotifications]);

  const addLocalNotification = useCallback((title, message, tone = 'info') => {
    setNotifications((old) =>
      [
        { id: `${LOCAL_PREFIX}${Date.now()}`, title, message, tone, read: false, created_at: new Date().toISOString() },
        ...old,
      ].slice(0, 50)
    );
  }, []);

  const isLocal = (id) => String(id).startsWith(LOCAL_PREFIX);

  const markNotificationRead = useCallback(async (id) => {
    if (!isLocal(id)) await apiMarkNotificationRead(id).catch(() => {});
    setNotifications((old) => old.map((n) => (n.id === id ? { ...n, read: true } : n)));
  }, []);

  const markAllNotificationsRead = useCallback(async () => {
    await apiMarkAllNotificationsRead().catch(() => {});
    setNotifications((old) => old.map((n) => ({ ...n, read: true })));
  }, []);

  const dismissNotification = useCallback(async (id) => {
    if (!isLocal(id)) await apiDeleteNotification(id).catch(() => {});
    setNotifications((old) => old.filter((n) => n.id !== id));
  }, []);

  // ── Tracking cycle polling ──────────────────────────────────────────────────

  const lastProgress = useRef(-1);
  useEffect(() => {
    if (!activeCycle?.id || !projectId) return undefined;
    let cancelled = false;
    lastProgress.current = -1;

    const poll = async () => {
      let cycle;
      try {
        cycle = await apiGetCycle(activeCycle.id);
      } catch (e) {
        if (!cancelled && !e.isAuthExpired) setError(`Lost track of cycle #${activeCycle.id}: ${e.message}`);
        return;
      }
      if (cancelled) return;
      setActiveCycle((old) => (old ? { ...old, ...cycle } : old));

      const progress = (cycle.completed_runs || 0) + (cycle.failed_runs || 0);
      const finished = TERMINAL.includes(cycle.status);
      if (progress !== lastProgress.current || finished) {
        lastProgress.current = progress;
        invalidateProjectCache(projectId); // new answers: this project's readings are out of date
        await loadProjectData(projectId, { quiet: true });
      }
      if (!finished || cancelled) return;

      const ok = cycle.status !== 'failed';
      const summary = `${cycle.completed_runs || 0} completed, ${cycle.failed_runs || 0} failed.`;
      notify(ok ? `Tracking cycle finished: ${summary}` : `Tracking cycle failed: ${summary}`);
      // Registered accounts get a server-side notification for the cycle; the
      // administrator has no account row, so it gets a local one instead.
      if (hasAccount) loadNotifications();
      else addLocalNotification(ok ? 'Tracking cycle finished' : 'Tracking cycle failed', `Cycle #${cycle.id}: ${summary}`, ok ? 'success' : 'warning');
      setActiveCycle(null);
    };

    const timer = window.setInterval(poll, POLL_MS);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [activeCycle?.id, projectId, hasAccount, loadProjectData, loadNotifications, notify, addLocalNotification, setActiveCycle]);

  // Scheduled runs are started by the server, so no cycle is active in the page.
  // Once a minute, read the project's run counts (one small call, never cached).
  // Only when they changed are the project's cached readings dropped and read again.
  const runStatsRef = useRef(runStats);
  runStatsRef.current = runStats;
  useEffect(() => {
    if (!projectId || activeCycle?.id) return undefined;
    const timer = window.setInterval(async () => {
      if (document.visibilityState !== 'visible') return;
      try {
        const latest = await apiGetRunStats(projectId, { fresh: true });
        if (JSON.stringify(latest) === JSON.stringify(runStatsRef.current)) return;
        invalidateProjectCache(projectId);
        loadProjectData(projectId, { quiet: true });
      } catch {
        /* try again next minute */
      }
    }, 60000);
    return () => window.clearInterval(timer);
  }, [projectId, activeCycle?.id, loadProjectData]);

  // ── Projects ────────────────────────────────────────────────────────────────

  const handleCreateProject = ({ form, config }) =>
    attempt(async () => {
      const brand = form.brand_name.trim();
      const competitors = splitList(form.competitors);
      const created = await apiCreateProject({
        brand_name: brand,
        // The main website first; Top sources highlights it.
        domain: [...new Set([...splitList(form.domain), ...splitList(form.other_domains || '')])],
        aliases: splitList(form.aliases),
        competitors,
      });
      const followUps = await Promise.allSettled([
        apiUpdateProjectSettings(
          created.id,
          settingsPayload({
            models: config.models,
            frequency: config.frequency,
            scheduleTime: config.scheduleTime,
            brandContext: {
              description: form.description,
              industry: form.industry,
              market: form.market,
              audience: form.audience,
              topics: splitList(form.topics),
            },
          })
        ),
        apiBulkCreatePrompts(created.id, starterPrompts(brand, form.industry.trim(), competitors[0])),
      ]);
      await refreshProjects(created.id);
      setModal('');
      const partial = followUps.some((r) => r.status === 'rejected');
      notify(partial ? `${brand} created. Some setup steps failed; check Settings.` : `${brand} is ready, with 3 starter prompts.`);
    });

  const handleSaveProjectDetails = (patch) =>
    attempt(async () => {
      const updated = await apiUpdateProject(projectId, {
        brand_name: patch.brand_name.trim(),
        domain: splitList(patch.domain),
        aliases: splitList(patch.aliases),
        competitors: splitList(patch.competitors),
      });
      setProject(updated);
      await refreshProjects(projectId);
      // Competitors and aliases change the numbers too; their cache was dropped.
      loadProjectData(projectId, { quiet: true });
      setModal('');
      notify('Brand identity saved.');
    });

  const handleSaveConfig = (config) => runAction(() => saveProjectConfig(config), 'Settings saved.');

  const handleDeleteProject = () => {
    if (!project) return;
    requestConfirm({
      title: `Delete ${project.brand_name}?`,
      description: 'This permanently removes the project with its prompts, runs and analysis.',
      confirmLabel: 'Delete project',
      danger: true,
      onConfirm: async () => {
        await apiDeleteProject(project.id);
        await refreshProjects();
        notify(`${project.brand_name} deleted.`);
      },
    });
  };

  // ── Runs ────────────────────────────────────────────────────────────────────

  const handleStartCycle = ({ rounds, models, promptIds }) =>
    attempt(async () => {
      const cycle = await apiStartMultiModelRun(projectId, { rounds, models, promptIds });
      refreshTrial();
      setActiveCycle({
        id: cycle.cycle_id || cycle.id,
        status: cycle.status || 'queued',
        total_runs: cycle.total_runs || 0,
        completed_runs: cycle.completed_runs || 0,
        failed_runs: cycle.failed_runs || 0,
      });
      setModal('');
      notify(`Tracking started: ${cycle.total_runs} runs across ${models.length} engine${models.length === 1 ? '' : 's'}.`);
    });

  const handleRetryFailed = () =>
    attempt(async () => {
      const cycle = await apiRetryFailed(projectId);
      refreshTrial();
      setActiveCycle({
        id: cycle.cycle_id || cycle.id,
        status: cycle.status || 'queued',
        total_runs: cycle.total_runs || 0,
        completed_runs: 0,
        failed_runs: 0,
      });
      notify(`Retrying ${cycle.total_runs} failed run${cycle.total_runs === 1 ? '' : 's'}, each on the engine it failed on.`);
    });

  // model: one engine, or ALL_ENGINES to send this prompt to every engine as a one-off batch.
  const handleRunSingle = (prompt, model) =>
    model === ALL_ENGINES
      ? handleStartCycle({ rounds: 1, models: projectConfig.models, promptIds: [prompt.id] })
      : attempt(async () => {
      setRunningPromptIds((ids) => [...ids, prompt.id]);
      try {
        // The project's first engine may be outside the free trial; use one the user can run.
        const result = await apiRunPromptOnce(prompt.id, model || pickUsableModel(projectConfig.models, trial, getByokKeys()), projectId);
        refreshTrial();
        await loadProjectData(projectId, { quiet: true });
        setSelectedRun(result);
        setModal('run-detail');
      } finally {
        setRunningPromptIds((ids) => ids.filter((id) => id !== prompt.id));
      }
    });

  const handleDeleteExecution = (id) =>
    requestConfirm({
      title: 'Delete this run?',
      description: `Run #${id} and its stored analysis will be permanently deleted.`,
      confirmLabel: 'Delete run',
      danger: true,
      onConfirm: async () => {
        await apiDeleteExecution(id, projectId);
        await loadProjectData(projectId, { quiet: true });
        notify('Run deleted.');
      },
    });

  const handleClearResults = () =>
    requestConfirm({
      title: 'Clear all run history?',
      description: 'Every run for this project, with its sources and analysis, will be deleted. This cannot be undone.',
      confirmLabel: 'Clear history',
      danger: true,
      onConfirm: async () => {
        await apiClearProjectResults(projectId);
        await loadProjectData(projectId, { quiet: true });
        notify('Run history cleared.');
      },
    });

  // ── Prompts ─────────────────────────────────────────────────────────────────

  const handleAddBulkPrompts = (texts) =>
    attempt(async () => {
      await apiBulkCreatePrompts(projectId, texts);
      setModal('');
      await loadProjectData(projectId, { quiet: true });
      notify(`${texts.length} prompt${texts.length === 1 ? '' : 's'} added.`);
    });

  const handleTogglePrompt = async (prompt) => {
    const next = !prompt.active;
    setPrompts((old) => old.map((p) => (p.id === prompt.id ? { ...p, active: next } : p)));
    try {
      await apiUpdatePrompt(prompt.id, { active: next }, projectId);
    } catch (e) {
      setPrompts((old) => old.map((p) => (p.id === prompt.id ? { ...p, active: prompt.active } : p)));
      setError(e.message);
    }
  };

  const handleDeletePrompt = (prompt) =>
    requestConfirm({
      title: 'Delete this prompt?',
      description: 'Its run history is deleted with it. This cannot be undone.',
      confirmLabel: 'Delete prompt',
      danger: true,
      onConfirm: async () => {
        await apiDeletePrompt(prompt.id, projectId);
        await loadProjectData(projectId, { quiet: true });
        notify('Prompt deleted.');
      },
    });

  const handleSavePromptText = (text) =>
    attempt(async () => {
      if (!editingPrompt) return;
      const updated = await apiUpdatePromptContent(editingPrompt.id, text, projectId);
      setPrompts((old) => old.map((p) => (p.id === editingPrompt.id ? { ...p, ...updated } : p)));
      setEditingPrompt(null);
      notify('Prompt saved.');
    });

  const handleGenerateVariants = ({ count, topic }) =>
    attempt(async () => {
      setVariantLoading(true);
      try {
        setVariantData(await apiGenerateVariants(projectId, count, topic, pickUsableModel(projectConfig.models, trial, getByokKeys())));
      } finally {
        refreshTrial();
        setVariantLoading(false);
      }
    });

  const handleSaveVariants = (chosen) =>
    attempt(async () => {
      if (chosen.length) await apiBulkCreatePrompts(projectId, chosen.map((v) => v.text));
      setModal('');
      setVariantData(null);
      await loadProjectData(projectId, { quiet: true });
      notify(`${chosen.length} prompt${chosen.length === 1 ? '' : 's'} added.`);
    });

  // ── Insights ────────────────────────────────────────────────────────────────

  const handleCompareModels = (promptText) =>
    attempt(async () => {
      setCompareLoading(true);
      try {
        setCompareReport(await apiCompareModels(projectId, promptText));
      } finally {
        setCompareLoading(false);
      }
    });

  const handleClassifyPrompts = async () => {
    setIntentLoading(true);
    const list = prompts;
    const entries = await Promise.allSettled(list.map((p) => apiClassifyIntent(p.text)));
    setIntentDetails((old) => {
      const next = { ...old };
      entries.forEach((r, i) => {
        if (r.status === 'fulfilled') next[list[i].id] = r.value;
      });
      return next;
    });
    setIntentLoading(false);
    const failed = entries.filter((r) => r.status === 'rejected').length;
    if (failed) setError(`${failed} of ${list.length} prompts could not be classified.`);
    else notify(`Classified ${list.length} prompts.`);
  };

  const loadDiagnostics = useCallback(async () => {
    setDiagnosticsLoading(true);
    const [cache, health, usage] = await Promise.allSettled([apiGetCacheStats(), apiGetHealth(), apiGetAdminUsage()]);
    setCacheStats(cache.status === 'fulfilled' ? cache.value : null);
    setAdminUsage(usage.status === 'fulfilled' ? usage.value : null);
    setApiHealth(health.status === 'fulfilled' ? health.value : { status: 'unreachable' });
    setDiagnosticsLoading(false);
  }, []);

  return {
    modal,
    setModal,
    selectedRun,
    setSelectedRun,
    editingPrompt,
    setEditingPrompt,
    activeAnalysisRunId,
    setActiveAnalysisRunId,
    keepRunOnSwitch,
    toast,
    error,
    setError,
    confirmDialog,
    setConfirmDialog,
    notify,
    runAction,
    handleSaveConfig,
    notifications,
    markNotificationRead,
    markAllNotificationsRead,
    dismissNotification,
    runningPromptIds,
    variantData,
    setVariantData,
    variantLoading,
    compareReport,
    compareLoading,
    intentDetails,
    intentLoading,
    cacheStats,
    apiHealth,
    adminUsage,
    diagnosticsLoading,
    loadDiagnostics,
    handleCreateProject,
    handleSaveProjectDetails,
    handleDeleteProject,
    handleStartCycle,
    handleRunSingle,
    handleRetryFailed,
    handleDeleteExecution,
    handleClearResults,
    handleAddBulkPrompts,
    handleTogglePrompt,
    handleDeletePrompt,
    handleSavePromptText,
    handleGenerateVariants,
    handleSaveVariants,
    handleCompareModels,
    handleClassifyPrompts,
  };
}
