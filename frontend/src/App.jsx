import { useCallback, useEffect, useState } from 'react';
import { AlertTriangle, Plus, X } from 'lucide-react';
import { ThemeProvider } from './context/ThemeContext';
import { AuthProvider, useAuth } from './context/AuthContext';
import { ProjectProvider, useProject } from './context/ProjectContext';
import { useWorkspace } from './hooks/useWorkspace';
import { Sidebar } from './components/layout/Sidebar';
import { TopBar } from './components/layout/TopBar';
import { BrandMark } from './components/common/brand';
import { Button, EmptyState, Spinner } from './components/common/ui';
import { ConfirmDialog } from './components/common/Modal';
import { CreateProjectModal } from './components/modals/CreateProjectModal';
import { AddPromptsModal, EditProjectModal, EditPromptModal } from './components/modals/SimpleModals';
import { GeneratePromptsModal } from './components/modals/GeneratePromptsModal';
import { RunCycleModal, RunDetailModal } from './components/modals/RunModals';
import { PublicLandingPage } from './pages/PublicLandingPage';
import { OverviewPage } from './pages/OverviewPage';
import { PromptsPage } from './pages/PromptsPage';
import { RunsPage } from './pages/RunsPage';
import { AnalysisPage } from './pages/AnalysisPage';
import { SourcesPage } from './pages/SourcesPage';
import { CompetitorsPage } from './pages/CompetitorsPage';
import { ModelLabPage } from './pages/ModelLabPage';
import { IntentPage } from './pages/IntentPage';
import { SettingsPage } from './pages/SettingsPage';
import { ProfilePage } from './pages/ProfilePage';
import { NotificationsPage } from './pages/NotificationsPage';
import { DiagnosticsPage } from './pages/DiagnosticsPage';
import { ObservabilityPage } from './pages/ObservabilityPage';
import { AUTH_PATHS, authViewFromPath, pageFromPath, pathForPage, pathForRun, runIdFromPath } from './constants/navigation';
import { PROVIDER_PRESETS, pickUsableModel, usesOwnKeys } from './constants/providers';
import { useAccountKeys } from './hooks/useAccountKeys';
import { apiGetConfig } from './services/api';

/** The server's optional features (email, saved keys, schedules); all off until known. */
function useServerConfig(signedIn) {
  const [config, setConfig] = useState({});
  useEffect(() => {
    let live = true;
    apiGetConfig()
      .then((c) => live && setConfig(c || {}))
      .catch(() => {});
    return () => {
      live = false;
    };
  }, [signedIn]);
  return config;
}

const PROJECTLESS_PAGES = ['profile', 'notifications', 'diagnostics', 'observability'];

function CycleBanner({ cycle, onView }) {
  const done = (cycle.completed_runs || 0) + (cycle.failed_runs || 0);
  const total = cycle.total_runs || 0;
  return (
    <div className="banner" role="status">
      <Spinner />
      <span>
        Tracking in progress: <strong className="num">{done} of {total}</strong> runs
        {cycle.failed_runs ? <span className="muted num"> ({cycle.failed_runs} failed)</span> : null}
      </span>
      <div className="meter banner-meter" aria-hidden>
        <span style={{ width: `${total ? (done / total) * 100 : 0}%` }} />
      </div>
      <button type="button" className="link" onClick={onView}>
        View runs
      </button>
    </div>
  );
}

function Workspace({ serverConfig }) {
  const auth = useAuth();
  const proj = useProject();
  const ws = useWorkspace();
  const { profile } = auth;
  const { project, projectsStatus, projectLoading } = proj;

  const [page, setPage] = useState(() => pageFromPath(window.location.pathname));
  const [navOpen, setNavOpen] = useState(false);
  const [searches, setSearches] = useState({ prompts: '', runs: '', sources: '', competitors: '' });
  const accountKeys = useAccountKeys();
  const { byokKeys } = accountKeys;
  const setSearch = (key) => (value) => setSearches((s) => ({ ...s, [key]: value }));

  const go = useCallback(
    (id) => {
      setPage(id);
      setNavOpen(false);
      ws.setError('');
      const url = pathForPage(id);
      if (window.location.pathname !== url) window.history.pushState({ page: id }, '', url);
    },
    [ws.setError] // eslint-disable-line react-hooks/exhaustive-deps
  );

  useEffect(() => {
    const onPop = () => {
      setPage(pageFromPath(window.location.pathname));
      const runId = runIdFromPath(window.location.pathname);
      if (runId) ws.setActiveAnalysisRunId(runId);
    };
    window.addEventListener('popstate', onPop);
    // Normalise unknown or legacy paths (e.g. "/") to the page actually shown.
    const canonical = pathForPage(pageFromPath(window.location.pathname));
    if (window.location.pathname !== canonical && !runIdFromPath(window.location.pathname)) window.history.replaceState({}, '', canonical);
    return () => window.removeEventListener('popstate', onPop);
  }, []);

  // The run open on Analysis is in the address, so it can be reloaded or shared.
  useEffect(() => {
    if (page !== 'analysis' || !ws.activeAnalysisRunId) return;
    const url = pathForRun(ws.activeAnalysisRunId);
    if (window.location.pathname !== url) window.history.replaceState({ page }, '', url);
  }, [page, ws.activeAnalysisRunId]);

  useEffect(() => {
    if (page === 'diagnostics' && profile?.is_admin) ws.loadDiagnostics();
  }, [page, profile?.is_admin]); // eslint-disable-line react-hooks/exhaustive-deps

  const supportedModels = proj.models.supported_models || [];
  const ownKeyFor = (model) => {
    const preset = PROVIDER_PRESETS.find((p) => p.model === model);
    return Boolean(preset && byokKeys[preset.keyProvider]);
  };
  const cycleActive = Boolean(proj.activeCycle);
  const openRun = (r) => {
    ws.setSelectedRun(r);
    ws.setModal('run-detail');
  };

  let content;
  if (projectsStatus !== 'ready' || (projectLoading && !PROJECTLESS_PAGES.includes(page))) {
    content = (
      <div className="page-loading">
        <Spinner label="Loading project…" />
      </div>
    );
  } else if (!project && !PROJECTLESS_PAGES.includes(page)) {
    content = (
      <EmptyState
        icon={Plus}
        title="Create your first project"
        description="A project tracks one brand: its name, website and competitors."
        action={
          <Button icon={Plus} onClick={() => ws.setModal('create-project')}>
            New project
          </Button>
        }
      />
    );
  } else {
    const common = { project };
    switch (page) {
      case 'prompts':
        content = (
          <PromptsPage
            prompts={proj.prompts}
            engines={proj.projectConfig?.models || []}
            cycleActive={cycleActive}
            search={searches.prompts}
            setSearch={setSearch('prompts')}
            runningIds={ws.runningPromptIds}
            onAdd={() => ws.setModal('add-prompts')}
            onGenerate={() => ws.setModal('generate-prompts')}
            onToggle={ws.handleTogglePrompt}
            onRun={ws.handleRunSingle}
            onEdit={ws.setEditingPrompt}
            onDelete={ws.handleDeletePrompt}
          />
        );
        break;
      case 'runs':
        content = (
          <RunsPage
            projectId={project.id}
            runStats={proj.runStats}
            dataVersion={proj.dataVersion}
            search={searches.runs}
            setSearch={setSearch('runs')}
            cycleActive={cycleActive}
            onRun={() => ws.setModal('run-cycle')}
            onRetryFailed={ws.handleRetryFailed}
            onOpen={(r) => {
              ws.setActiveAnalysisRunId(r.id);
              go('analysis');
            }}
            onDelete={ws.handleDeleteExecution}
            onClear={ws.handleClearResults}
          />
        );
        break;
      case 'analysis':
        content = (
          <AnalysisPage
            {...common}
            dataVersion={proj.dataVersion}
            engines={Object.keys(proj.runStats?.by_model || {}).filter((m) => m !== 'unknown')}
            activeRunId={ws.activeAnalysisRunId}
            setActiveRunId={ws.setActiveAnalysisRunId}
            onOpenProject={(id) => {
              ws.keepRunOnSwitch.current = true;
              proj.selectProject(id);
            }}
          />
        );
        break;
      case 'sources':
        content = <SourcesPage {...common} citations={proj.citations} dataVersion={proj.dataVersion} search={searches.sources} setSearch={setSearch('sources')} />;
        break;
      case 'competitors':
        content = <CompetitorsPage {...common} summary={proj.summary} search={searches.competitors} setSearch={setSearch('competitors')} />;
        break;
      case 'intent':
        content = <IntentPage prompts={proj.prompts} classifications={ws.intentDetails} onClassify={ws.handleClassifyPrompts} loading={ws.intentLoading} />;
        break;
      case 'model-lab':
        content = (
          <ModelLabPage
            prompts={proj.prompts}
            report={ws.compareReport}
            loading={ws.compareLoading}
            onCompare={ws.handleCompareModels}
            hasOwnKeys={Boolean(profile?.is_admin || byokKeys.openrouter || byokKeys.gemini)}
            onNavigate={go}
          />
        );
        break;
      case 'settings':
        content = (
          <SettingsPage
            {...common}
            projectConfig={proj.projectConfig}
            supportedModels={supportedModels}
            byokKeys={byokKeys}
            trial={proj.trial}
            isAdmin={Boolean(profile?.is_admin)}
            serverConfig={serverConfig}
            onSaveConfig={async (config) => {
              await ws.handleSaveConfig(config);
            }}
            onEditProject={() => ws.setModal('edit-project')}
            onDeleteProject={ws.handleDeleteProject}
            onNavigate={go}
          />
        );
        break;
      case 'profile':
        content = (
          <ProfilePage
            profile={profile}
            trial={proj.trial}
            keys={accountKeys}
            emailEnabled={Boolean(serverConfig.email_enabled)}
            onSaveProfile={(data) => ws.runAction(() => auth.updateProfile(data), 'Profile saved.')}
            onChangePassword={(data) => ws.runAction(() => auth.changePassword(data), 'Password changed. Other devices were logged out.')}
          />
        );
        break;
      case 'notifications':
        content = (
          <NotificationsPage
            items={ws.notifications}
            onRead={ws.markNotificationRead}
            onReadAll={ws.markAllNotificationsRead}
            onDismiss={ws.dismissNotification}
          />
        );
        break;
      case 'diagnostics':
        content = (
          <DiagnosticsPage
            profile={profile}
            cacheStats={ws.cacheStats}
            apiHealth={ws.apiHealth}
            loading={ws.diagnosticsLoading}
            onRefresh={ws.loadDiagnostics}
            usage={ws.adminUsage}
          />
        );
        break;
      case 'observability':
        content = <ObservabilityPage profile={profile} />;
        break;
      default:
        content = (
          <OverviewPage
            {...common}
            summary={proj.summary}
            prompts={proj.prompts}
            runStats={proj.runStats}
            dataVersion={proj.dataVersion}
            citations={proj.citations}
            cycleActive={cycleActive}
            onRun={() => ws.setModal('run-cycle')}
            onNavigate={go}
            onOpenRun={openRun}
          />
        );
    }
  }

  const error = ws.error || proj.loadError;

  return (
    <div className="app">
      <a className="skip-link" href="#main">
        Skip to content
      </a>
      <Sidebar
        open={navOpen}
        onClose={() => setNavOpen(false)}
        project={project}
        projects={proj.projects}
        projectId={proj.projectId}
        onSelectProject={(id) => {
          proj.selectProject(id);
          if (PROJECTLESS_PAGES.includes(page)) go('overview');
        }}
        onCreateProject={() => ws.setModal('create-project')}
        page={page}
        onNavigate={go}
        cycleActive={cycleActive}
        trial={proj.trial}
        ownKeys={usesOwnKeys(byokKeys)}
        profile={profile}
        onSignOut={auth.logout}
      />
      {navOpen && <button type="button" className="scrim" aria-label="Close menu" onClick={() => setNavOpen(false)} />}

      <div className="main">
        <TopBar
          project={project}
          page={page}
          onNavigate={go}
          onRefresh={() => proj.loadProjectData(proj.projectId)}
          refreshing={proj.pageLoading}
          notifications={ws.notifications}
          onOpenNav={() => setNavOpen(true)}
          searchData={{
            prompts: proj.prompts,
            citations: proj.citations,
            competitors: proj.summary?.top_competitors || [],
          }}
          onSearch={(target, q) => {
            setSearches((s) => ({ ...s, [target]: q }));
            go(target);
          }}
        />
        <main id="main" className="content" tabIndex={-1}>
          {error && (
            <div className="alert alert-error" role="alert">
              <AlertTriangle size={16} aria-hidden />
              <span>{error}</span>
              <button
                type="button"
                className="icon-btn"
                aria-label="Dismiss"
                onClick={() => {
                  ws.setError('');
                  proj.setLoadError('');
                }}
              >
                <X size={14} aria-hidden />
              </button>
            </div>
          )}
          {proj.activeCycle && <CycleBanner cycle={proj.activeCycle} onView={() => go('runs')} />}
          {content}
        </main>
      </div>

      {ws.toast && (
        <div className="toast" role="status">
          {ws.toast}
        </div>
      )}
      {ws.confirmDialog && <ConfirmDialog config={ws.confirmDialog} onClose={() => ws.setConfirmDialog(null)} />}

      {ws.modal === 'create-project' && (
        <CreateProjectModal
          onClose={() => ws.setModal('')}
          onSubmit={ws.handleCreateProject}
          supportedModels={supportedModels}
          byokKeys={byokKeys}
          trial={proj.trial}
          isAdmin={Boolean(profile?.is_admin)}
          serverConfig={serverConfig}
        />
      )}
      {ws.modal === 'edit-project' && project && <EditProjectModal project={project} onClose={() => ws.setModal('')} onSave={ws.handleSaveProjectDetails} />}
      {ws.modal === 'add-prompts' && <AddPromptsModal onClose={() => ws.setModal('')} onAdd={ws.handleAddBulkPrompts} />}
      {ws.modal === 'generate-prompts' && (
        <GeneratePromptsModal
          variantData={ws.variantData}
          loading={ws.variantLoading}
          onGenerate={ws.handleGenerateVariants}
          onSave={ws.handleSaveVariants}
          hasOwnKey={ownKeyFor(pickUsableModel(proj.projectConfig.models, proj.trial, byokKeys))}
          trial={proj.trial}
          onClose={() => {
            ws.setModal('');
            ws.setVariantData(null);
          }}
        />
      )}
      {ws.modal === 'run-cycle' && (
        <RunCycleModal
          prompts={proj.prompts.filter((p) => p.active)}
          defaultModels={proj.projectConfig.models}
          supportedModels={supportedModels}
          byokKeys={byokKeys}
          trial={proj.trial}
          onStart={ws.handleStartCycle}
          onNavigate={(id) => {
            ws.setModal('');
            go(id);
          }}
          onClose={() => ws.setModal('')}
        />
      )}
      {ws.modal === 'run-detail' && ws.selectedRun && (
        <RunDetailModal
          run={ws.selectedRun}
          ownDomains={project?.domain || []}
          onClose={() => ws.setModal('')}
          onDelete={() => {
            ws.setModal('');
            ws.handleDeleteExecution(ws.selectedRun.id);
          }}
        />
      )}
      {ws.editingPrompt && <EditPromptModal prompt={ws.editingPrompt} onClose={() => ws.setEditingPrompt(null)} onSave={ws.handleSavePromptText} />}
    </div>
  );
}

function Root() {
  const auth = useAuth();
  const [view, setView] = useState(() => authViewFromPath(window.location.pathname));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const serverConfig = useServerConfig(auth.isAuthenticated);

  const navigate = useCallback((next) => {
    setView(next);
    setError('');
    const url = AUTH_PATHS[next] || '/';
    if (window.location.pathname !== url) window.history.pushState({ authView: next }, '', url);
  }, []);

  useEffect(() => {
    const onPop = () => setView(authViewFromPath(window.location.pathname));
    window.addEventListener('popstate', onPop);
    return () => window.removeEventListener('popstate', onPop);
  }, []);

  const submit = (fn) => async (arg) => {
    setBusy(true);
    setError('');
    try {
      await fn(arg);
      window.history.replaceState({}, '', '/dashboard');
    } catch (e) {
      setError(e.message || 'Something went wrong.');
    } finally {
      setBusy(false);
    }
  };

  if (auth.loading) {
    return (
      <div className="boot" aria-busy="true">
        <BrandMark size="lg" />
      </div>
    );
  }
  if (!auth.isAuthenticated) {
    return (
      <PublicLandingPage
        view={view}
        setView={navigate}
        loading={busy}
        error={error || auth.error}
        onSignIn={submit(({ username, password }) => auth.login(username, password))}
        onRegister={submit(auth.register)}
        onReset={submit(({ token, password }) => auth.resetPassword(token, password))}
        resetEnabled={Boolean(serverConfig.password_reset_enabled)}
      />
    );
  }
  return <Workspace serverConfig={serverConfig} />;
}

export default function App() {
  return (
    <ThemeProvider>
      <AuthProvider>
        <ProjectProvider>
          <Root />
        </ProjectProvider>
      </AuthProvider>
    </ThemeProvider>
  );
}
