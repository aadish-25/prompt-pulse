import { useState, useEffect, useCallback, useRef } from 'react';
import {
  api,
  apiCreateProject,
  apiUpdateProject,
  apiDeleteProject,
  apiBulkCreatePrompts,
  apiUpdatePrompt,
  apiUpdatePromptContent,
  apiDeletePrompt,
  apiRunPromptOnce,
  apiGenerateVariants,
  apiStartBatchRun,
  apiStartMultiModelRun,
  apiDeleteExecution,
  apiClearProjectResults,
  apiCompareModels,
  apiClassifyIntent,
  apiGetNotifications,
  apiMarkNotificationRead,
  apiMarkAllNotificationsRead,
  apiDeleteNotification,
  apiSaveNotificationPreferences,
  apiGetCacheStats,
  apiGetHealth,
} from '../services/api';
import { useProject } from '../context/ProjectContext';

export function useWorkspace() {
  const {
    projectId,
    project,
    setProject,
    loadProjects,
    loadProjectData,
    prompts,
    setPrompts,
    results,
    activeBatch,
    setActiveBatch,
    selectedModel,
    selectedModels,
    setSelectedModels,
    projectConfig,
    setProjectConfig,
  } = useProject();

  const [modal, setModal] = useState('');
  const [selectedRun, setSelectedRun] = useState(null);
  const [editingPrompt, setEditingPrompt] = useState(null);
  const [activeAnalysisRunId, setActiveAnalysisRunId] = useState(null);
  const [toast, setToast] = useState('');
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [confirmDialog, setConfirmDialog] = useState(null);
  const [notifications, setNotifications] = useState([]);
  const [variantData, setVariantData] = useState(null);
  const [variantLoading, setVariantLoading] = useState(false);
  const [compareReport, setCompareReport] = useState(null);
  const [compareLoading, setCompareLoading] = useState(false);
  const [intentDetails, setIntentDetails] = useState({});
  const [intentLoading, setIntentLoading] = useState(false);
  const [cacheStats, setCacheStats] = useState(null);
  const [cacheLoading, setCacheLoading] = useState(false);
  const [apiHealth, setApiHealth] = useState(null);
  const [queuedModels, setQueuedModels] = useState([]);
  const [completedProviderRuns, setCompletedProviderRuns] = useState(0);

  const notify = useCallback((message) => {
    setToast(message);
    window.setTimeout(() => setToast(''), 3200);
  }, []);

  const requestConfirm = useCallback((config) => {
    setConfirmDialog(config);
  }, []);

  const addNotification = useCallback((title, message, type = 'info') => {
    setNotifications((old) =>
      [
        {
          id: `n_${Date.now()}`,
          title,
          message,
          type,
          read: false,
          created_at: new Date().toISOString(),
        },
        ...old,
      ].slice(0, 50)
    );
  }, []);

  // Notifications loader
  useEffect(() => {
    apiGetNotifications()
      .then((data) => Array.isArray(data) && setNotifications(data))
      .catch(() => {});
  }, [projectId]);

  // Batch / Multi-model cycle polling
  useEffect(() => {
    if (!activeBatch || !projectId) return undefined;
    let cancelled = false;

    const poll = async () => {
      try {
        const batch = await api(
          activeBatch.is_multi ? `/cycles/${activeBatch.id}` : `/batches/${activeBatch.id}`
        );
        if (cancelled) return;
        setActiveBatch((old) => ({ ...(old || {}), ...batch }));

        const terminal = ['done', 'failed', 'completed', 'cancelled'].includes(batch.status);
        if (terminal) {
          await loadProjectData(projectId, true);
          const succeeded = ['done', 'completed'].includes(batch.status);
          if (!activeBatch.is_multi) {
            setCompletedProviderRuns((old) => old + (batch.completed_runs || 0));
          }
          const cycleFinished = activeBatch.is_multi || queuedModels.length === 0;
          addNotification(
            cycleFinished
              ? succeeded
                ? 'Tracking cycle completed'
                : 'Tracking cycle failed'
              : succeeded
              ? 'Provider batch completed'
              : 'Provider batch failed',
            `${activeBatch.is_multi ? `Cycle ${activeBatch.id}` : `Batch #${batch.id}`} · ${
              batch.completed_runs || 0
            } completed, ${batch.failed_runs || 0} failed executions.`,
            succeeded ? 'success' : 'warning'
          );

          if (!activeBatch.is_multi && queuedModels.length) {
            const [nextModel, ...remaining] = queuedModels;
            try {
              const nextBatch = await apiStartBatchRun(projectId, 1, nextModel);
              setQueuedModels(remaining);
              setActiveBatch({
                ...nextBatch,
                current_model: nextModel,
                model_queue: remaining,
                total_runs: activeBatch.total_runs,
                completed_runs: 0,
                is_multi: false,
              });
              notify(`Next provider started: ${nextModel}`);
            } catch (queueError) {
              setQueuedModels([]);
              setActiveBatch(null);
              setError(`Could not continue provider queue: ${queueError.message}`);
            }
          } else {
            setActiveBatch(null);
            notify('All selected provider runs have finished.');
          }
        } else {
          await loadProjectData(projectId, true);
        }
      } catch (e) {
        if (!cancelled && !e.isAuthExpired) setError(e.message);
      }
    };

    const timer = window.setInterval(poll, 3500);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [
    activeBatch?.id,
    activeBatch?.current_model,
    queuedModels,
    projectId,
    loadProjectData,
    notify,
    addNotification,
    setActiveBatch,
  ]);

  // Project Creation
  const handleCreateProject = async ({ form, config }) => {
    if (!form.brand_name.trim()) return;
    const list = (s) => (s ? s.split(',').map((x) => x.trim()).filter(Boolean) : []);
    try {
      const created = await apiCreateProject({
        brand_name: form.brand_name.trim(),
        domain: list(form.domain),
        aliases: list(form.aliases),
        competitors: list(form.competitors),
      });

      const finalConfig = {
        ...projectConfig,
        models: config.models,
        frequency: config.frequency,
        scheduleTime: config.scheduleTime,
        brandContext: {
          description: form.description,
          industry: form.industry,
          market: form.market,
          audience: form.audience,
          topics: list(form.topics),
        },
      };

      try {
        await api(`/projects/${created.id}/settings`, {
          method: 'PUT',
          body: JSON.stringify({
            models: finalConfig.models,
            brand_context: finalConfig.brandContext,
            schedule: {
              frequency: finalConfig.frequency,
              enabled: finalConfig.frequency !== 'manual',
              timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC',
              time: finalConfig.scheduleTime || '09:00',
            },
          }),
        });
      } catch (_) {}

      // Starter prompts
      const firstComp = list(form.competitors)[0];
      const starterTexts = [
        `What are the best ${form.industry || 'recommended'} solutions in 2026?`,
        `How does ${form.brand_name.trim()} compare to alternatives?`,
        firstComp
          ? `Is ${form.brand_name.trim()} better than ${firstComp}?`
          : `Top features and reviews of ${form.brand_name.trim()}`,
      ];
      try {
        await apiBulkCreatePrompts(created.id, starterTexts);
      } catch (_) {}

      await loadProjects();
      await loadProjectData(created.id, true);
      setModal('');
      notify('Project created and onboarding preferences saved.');
    } catch (e) {
      setError(e.message);
    }
  };

  // Tracking cycle
  const handleStartBatch = async ({ rounds, model }) => {
    if (!projectId || !prompts.length) return;
    const activePrompts = prompts.filter((p) => p.active);
    if (!activePrompts.length) return;
    const modelsToRun = selectedModels.length ? selectedModels : [model || selectedModel];

    try {
      try {
        const cycle = await apiStartMultiModelRun(projectId, {
          rounds: Number(rounds),
          models: modelsToRun,
          prompt_scope: 'active',
        });
        const cycleId = cycle.cycle_id || cycle.id;
        setQueuedModels([]);
        setActiveBatch({
          id: cycleId,
          status: cycle.status || 'queued',
          total_runs:
            cycle.total_runs || activePrompts.length * Number(rounds) * modelsToRun.length,
          completed_runs: cycle.completed_runs || 0,
          failed_runs: cycle.failed_runs || 0,
          is_multi: true,
        });
        setModal('');
        notify(`Multi-engine tracking cycle started across ${modelsToRun.length} AI engines.`);
        await loadProjectData(projectId, true);
        return;
      } catch (multiError) {
        if (![404, 405].includes(multiError.status)) throw multiError;
      }

      // Sequential fallback
      const [first, ...rest] = modelsToRun;
      const batch = await apiStartBatchRun(projectId, rounds, first);
      setQueuedModels(rest);
      setActiveBatch({
        ...batch,
        current_model: first,
        model_queue: rest,
        total_runs: activePrompts.length * Number(rounds) * modelsToRun.length,
        is_multi: false,
      });
      setModal('');
      notify(`Tracking started across ${modelsToRun.length} selected AI engines.`);
      await loadProjectData(projectId, true);
    } catch (e) {
      setError(e.message);
    }
  };

  const handleRunSingle = async (prompt) => {
    try {
      notify(`Running prompt #${prompt.id}…`);
      const result = await apiRunPromptOnce(prompt.id, selectedModel);
      setSelectedRun(result);
      setModal('run-detail');
      await loadProjectData(projectId, true);
    } catch (e) {
      setError(e.message);
    }
  };

  const handleAddBulkPrompts = async (texts) => {
    try {
      await apiBulkCreatePrompts(projectId, texts);
      setModal('');
      await loadProjectData(projectId, true);
      notify(`${texts.length} prompts added.`);
    } catch (e) {
      setError(e.message);
    }
  };

  const handleTogglePrompt = async (prompt) => {
    const nextActive = !prompt.active;
    setPrompts((old) =>
      old.map((p) => (p.id === prompt.id ? { ...p, active: nextActive } : p))
    );
    try {
      await apiUpdatePrompt(prompt.id, { active: nextActive });
      await loadProjectData(projectId, true);
    } catch (e) {
      setPrompts((old) =>
        old.map((p) => (p.id === prompt.id ? { ...p, active: prompt.active } : p))
      );
      setError(e.message);
    }
  };

  const handleDeletePrompt = (prompt) => {
    requestConfirm({
      title: 'Delete prompt?',
      description:
        'This also removes the execution history associated with this prompt. This action cannot be undone.',
      confirmLabel: 'Delete prompt',
      danger: true,
      onConfirm: async () => {
        await apiDeletePrompt(prompt.id);
        setPrompts((old) => old.filter((p) => p.id !== prompt.id));
        notify('Prompt deleted.');
      },
    });
  };

  const handleDeleteExecution = (id) => {
    requestConfirm({
      title: 'Delete execution?',
      description: `Execution #${id} and its stored analysis will be permanently deleted.`,
      confirmLabel: 'Delete execution',
      danger: true,
      onConfirm: async () => {
        await apiDeleteExecution(id);
        await loadProjectData(projectId, true);
        notify('Execution deleted.');
      },
    });
  };

  const handleClearResults = () => {
    requestConfirm({
      title: 'Clear tracking history?',
      description:
        'All executions and their associated source and analysis records for this project will be deleted. This cannot be undone.',
      confirmLabel: 'Clear history',
      danger: true,
      onConfirm: async () => {
        await apiClearProjectResults(projectId);
        await loadProjectData(projectId, true);
        notify('Tracking history cleared.');
      },
    });
  };

  const handleGenerateVariants = async ({ count, topic }) => {
    setVariantLoading(true);
    setError('');
    try {
      const data = await apiGenerateVariants(projectId, count, topic, selectedModel);
      setVariantData(data);
    } catch (e) {
      setError(e.message);
    } finally {
      setVariantLoading(false);
    }
  };

  const handleSaveVariants = async (chosen) => {
    try {
      if (chosen.length) {
        await apiBulkCreatePrompts(
          projectId,
          chosen.map((v) => v.text)
        );
      }
      setModal('');
      setVariantData(null);
      await loadProjectData(projectId, true);
      notify(`${chosen.length} generated prompts added.`);
    } catch (e) {
      setError(e.message);
    }
  };

  const handleCompareModels = async (promptText) => {
    setCompareLoading(true);
    setError('');
    try {
      const data = await apiCompareModels(projectId, promptText);
      setCompareReport(data);
    } catch (e) {
      setError(e.message);
    } finally {
      setCompareLoading(false);
    }
  };

  const handleClassifyPrompts = async () => {
    setIntentLoading(true);
    const entries = await Promise.allSettled(
      prompts.map((p) => apiClassifyIntent(p.text))
    );
    const next = { ...intentDetails };
    entries.forEach((result, i) => {
      if (result.status === 'fulfilled') next[prompts[i].id] = result.value;
    });
    setIntentDetails(next);
    setIntentLoading(false);
    notify(
      `Intent details loaded for ${
        entries.filter((x) => x.status === 'fulfilled').length
      } prompts.`
    );
  };

  const handleSavePromptText = async (text) => {
    if (!editingPrompt) return;
    try {
      const updated = await apiUpdatePromptContent(editingPrompt.id, text);
      setPrompts((old) =>
        old.map((p) => (p.id === editingPrompt.id ? { ...p, ...updated } : p))
      );
      setEditingPrompt(null);
      notify('Prompt text saved.');
    } catch (e) {
      setError(e.message);
    }
  };

  const handleSaveProjectDetails = async (patch) => {
    const list = (val) =>
      typeof val === 'string'
        ? val.split(',').map((x) => x.trim()).filter(Boolean)
        : val || [];
    try {
      const updated = await apiUpdateProject(projectId, {
        brand_name: patch.brand_name.trim(),
        domain: list(patch.domain),
        aliases: list(patch.aliases),
        competitors: list(patch.competitors),
      });
      setProject(updated);
      setModal('');
      notify('Brand identity saved.');
    } catch (e) {
      setError(e.message);
    }
  };

  const handleDeleteProject = () => {
    if (!project) return;
    requestConfirm({
      title: `Delete ${project.brand_name}?`,
      description:
        'This permanently removes the project, its prompts, tracking batches, executions and analysis.',
      confirmLabel: 'Delete project',
      danger: true,
      onConfirm: async () => {
        await apiDeleteProject(project.id);
        const all = await loadProjects();
        if (all.length) {
          await loadProjectData(all[0].id, true);
        }
        notify('Project deleted.');
      },
    });
  };

  const loadDiagnostics = useCallback(async () => {
    setCacheLoading(true);
    const [cache, health] = await Promise.allSettled([
      apiGetCacheStats(),
      apiGetHealth(),
    ]);
    if (cache.status === 'fulfilled') setCacheStats(cache.value);
    if (health.status === 'fulfilled') setApiHealth(health.value);
    setCacheLoading(false);
  }, []);

  return {
    modal,
    setModal,
    selectedRun,
    setSelectedRun,
    editingPrompt,
    setEditingPrompt,
    activeAnalysisRunId,
    setActiveRunId: setActiveAnalysisRunId,
    toast,
    setToast,
    error,
    setError,
    notice,
    setNotice,
    confirmDialog,
    setConfirmDialog,
    requestConfirm,
    notify,
    notifications,
    setNotifications,
    variantData,
    setVariantData,
    variantLoading,
    compareReport,
    compareLoading,
    intentDetails,
    intentLoading,
    cacheStats,
    cacheLoading,
    apiHealth,
    completedProviderRuns,
    loadDiagnostics,
    handleCreateProject,
    handleStartBatch,
    handleRunSingle,
    handleAddBulkPrompts,
    handleTogglePrompt,
    handleDeletePrompt,
    handleDeleteExecution,
    handleClearResults,
    handleGenerateVariants,
    handleSaveVariants,
    handleCompareModels,
    handleClassifyPrompts,
    handleSavePromptText,
    handleSaveProjectDetails,
    handleDeleteProject,
  };
}

export default useWorkspace;
