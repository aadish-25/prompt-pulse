import { useState, useEffect, useRef } from 'react';
import { AlertTriangle, ArrowRight, CheckCircle2, Loader2, Plus } from 'lucide-react';
import { ThemeProvider } from './context/ThemeContext';
import { AuthProvider, useAuth } from './context/AuthContext';
import { ProjectProvider, useProject } from './context/ProjectContext';
import { useWorkspace } from './hooks/useWorkspace';
import { AppShell } from './components/layout/AppShell';
import { Sidebar } from './components/layout/Sidebar';
import { TopBar } from './components/layout/TopBar';
import { BrandMark } from './components/common/BrandMark';
import { Button } from './components/common/Button';
import { ConfirmDialog } from './components/common/ConfirmDialog';
import { CreateProjectModal } from './components/modals/CreateProjectModal';
import { EditProjectModal } from './components/modals/EditProjectModal';
import { BulkPromptsModal } from './components/modals/BulkPromptsModal';
import { GeneratePromptsModal } from './components/modals/GeneratePromptsModal';
import { RunBatchModal } from './components/modals/RunBatchModal';
import { RunDetailModal } from './components/modals/RunDetailModal';
import { PromptEditorModal } from './components/modals/PromptEditorModal';
import { PublicLandingPage } from './pages/PublicLandingPage';
import { OverviewPage } from './pages/OverviewPage';
import { PromptsPage } from './pages/PromptsPage';
import { RunsPage } from './pages/RunsPage';
import { AnalysisPage } from './pages/AnalysisPage';
import { SourcesPage } from './pages/SourcesPage';
import { CompetitorsPage } from './pages/CompetitorsPage';
import { ModelLabPage } from './pages/ModelLabPage';
import { SettingsPage } from './pages/SettingsPage';
import { ProfilePage } from './pages/ProfilePage';
import { NotificationsPage } from './pages/NotificationsPage';
import { DiagnosticsPage } from './pages/DiagnosticsPage';
import { IntentPage } from './pages/IntentPage';
import { api, setProviderKeys } from './services/api';

function AppContent() {
  const { isAuthenticated, loading, profile, error: authError, setError: setAuthError, authMessage, login, demoLogin, register, resetPassword, logout, updateProfile, changePassword } = useAuth();
  const { project, projects, projectId, setProjectId, models, selectedModel, selectedModels, setSelectedModels, projectConfig, setProjectConfig, prompts, summary, citations, results, quota, activeBatch, pageLoading, loadProjectData, saveProjectConfig } = useProject();
  const ws = useWorkspace();

  const [page, setPage] = useState(() => {
    const path = window.location.pathname.replace(/^\//, '').replace(/\/$/, '');
    return path && path !== 'dashboard' ? path : 'overview';
  });
  const [authView, setAuthView] = useState(() => ({ '/login': 'login', '/register': 'register', '/forgot-password': 'reset' }[window.location.pathname] || 'landing'));
  const [mobileNav, setMobileNav] = useState(false);
  const [projectMenuOpen, setProjectMenuOpen] = useState(false);
  const projectMenuRef = useRef(null);

  const [loginForm, setLoginForm] = useState({ username: '', password: '' });
  const [loginLoading, setLoginLoading] = useState(false);
  const [registerForm, setRegisterForm] = useState({ username: '', email: '', password: '' });
  const [resetEmail, setResetEmail] = useState('');
  const [profileEdit, setProfileEdit] = useState({ username: '', email: '' });
  const [passwordChange, setPasswordChange] = useState({ current_password: '', new_password: '' });
  const [providerKeys, setKeys] = useState({ openrouter: '', groq: '', deepseek: '', tavily: '' });

  const [promptSearch, setPromptSearch] = useState('');
  const [runFilter, setRunFilter] = useState('all');
  const [runSearchQuery, setRunSearchQuery] = useState('');
  const [sourceSearch, setSourceSearch] = useState('');
  const [competitorSearchQuery, setCompetitorSearchQuery] = useState('');
  const [comparePrompt, setComparePrompt] = useState('');

  useEffect(() => {
    if (profile) {
      setProfileEdit({ username: profile.username || '', email: profile.email || '', avatar_url: profile.avatar_url || null });
    }
  }, [profile]);

  useEffect(() => {
    if (page === 'diagnostics' && profile?.is_admin) ws.loadDiagnostics();
  }, [page, profile?.is_admin]);

  const go = (id) => {
    setPage(id);
    setMobileNav(false);
    setProjectMenuOpen(false);
    ws.setError('');
    const url = id === 'overview' ? '/dashboard' : `/${id}`;
    if (window.location.pathname !== url) window.history.pushState({ page: id }, '', url);
  };

  const navigateAuth = (view) => {
    setAuthView(view);
    const url = ({ landing: '/', login: '/login', register: '/register', reset: '/forgot-password' })[view] || '/';
    if (window.location.pathname !== url) window.history.pushState({ authView: view }, '', url);
  };

  const handleSignIn = async (e) => {
    e.preventDefault();
    setLoginLoading(true);
    try {
      await login(loginForm.username, loginForm.password);
      go('overview');
      ws.notify(`Signed in as ${loginForm.username}.`);
    } catch (err) { ws.setError(err.message); }
    finally { setLoginLoading(false); }
  };

  const handleDemo = async () => {
    setLoginLoading(true);
    try {
      await demoLogin();
      go('overview');
      ws.notify('Demo workspace ready.');
    } catch (err) { ws.setError(err.message); }
    finally { setLoginLoading(false); }
  };

  const handleRegister = async () => {
    setLoginLoading(true);
    try {
      await register(registerForm);
      go('overview');
      ws.notify('Account created and signed in.');
    } catch (err) { ws.setError(err.message); }
    finally { setLoginLoading(false); }
  };

  const handleReset = async () => {
    setLoginLoading(true);
    try {
      await resetPassword(resetEmail);
      ws.setNotice('Password reset instructions have been sent to your email.');
    } catch (err) { ws.setError(err.message); }
    finally { setLoginLoading(false); }
  };

  if (loading) return <div className="boot-screen"><BrandMark /><div className="boot-line" /><p>Preparing your workspace</p></div>;
  if (!isAuthenticated) return <PublicLandingPage view={authView} setView={navigateAuth} loginForm={loginForm} setLoginForm={setLoginForm} registerForm={registerForm} setRegisterForm={setRegisterForm} resetEmail={resetEmail} setResetEmail={setResetEmail} onSignIn={handleSignIn} onDemo={handleDemo} onRegister={handleRegister} onReset={handleReset} loading={loginLoading} error={ws.error || authError} message={authMessage} />;

  return (
    <AppShell
      mobileNav={mobileNav}
      onCloseMobileNav={() => setMobileNav(false)}
      sidebar={<Sidebar mobileNav={mobileNav} setMobileNav={setMobileNav} project={project} projects={projects} projectId={projectId} setProjectId={setProjectId} page={page} onNavigate={go} activeBatch={activeBatch} quota={quota} profile={profile} onSignOut={logout} onOpenCreateProject={() => ws.setModal('create-project')} projectMenuOpen={projectMenuOpen} setProjectMenuOpen={setProjectMenuOpen} projectMenuRef={projectMenuRef} />}
      topbar={<TopBar project={project} page={page} onNavigate={go} onRefresh={() => loadProjectData(projectId, false)} profile={profile} onSignOut={logout} notifications={ws.notifications} onOpenMobileNav={() => setMobileNav(true)} onSearchSelect={(q) => { setPromptSearch(q); go('prompts'); }} />}
    >
      {!project && page !== 'profile' && <div className="workspace-empty"><div className="workspace-empty-mark"><BrandMark /></div><span className="eyebrow">YOUR WORKSPACE IS READY</span><h1>Start with your first brand.</h1><p>Create a project to define your brand identity and track AI visibility.</p><div className="workspace-empty-actions"><Button icon={Plus} onClick={() => ws.setModal('create-project')}>Create a project</Button></div></div>}
      {ws.error && <div className="alert alert-error"><AlertTriangle size={16} /><span>{ws.error}</span><button onClick={() => ws.setError('')}>×</button></div>}
      {ws.notice && <div className="alert alert-info"><CheckCircle2 size={16} /><span>{ws.notice}</span><button onClick={() => ws.setNotice('')}>×</button></div>}
      {activeBatch && <div className="batch-banner"><span className="batch-spinner"><Loader2 size={16} /></span><div><strong>{activeBatch.is_multi ? `Cycle ${activeBatch.id}` : `Batch #${activeBatch.id}`} is {activeBatch.status}</strong><small>{(activeBatch.completed_runs || 0)} of {activeBatch.total_runs || 0} completed</small></div><button onClick={() => go('runs')}>View runs <ArrowRight size={14} /></button></div>}

      {project && page === 'overview' && <OverviewPage project={project} summary={summary} prompts={prompts} results={results} citations={citations} onRun={() => ws.setModal('run-batch')} onNavigate={go} onOpenRun={(r) => { ws.setSelectedRun(r); ws.setModal('run-detail'); }} loading={pageLoading} />}
      {project && page === 'prompts' && <PromptsPage prompts={prompts} allCount={prompts.length} activeCount={prompts.filter(p => p.active).length} search={promptSearch} setSearch={setPromptSearch} onBulk={() => ws.setModal('bulk-prompts')} onGenerate={() => ws.setModal('generate-prompts')} onToggle={ws.handleTogglePrompt} onRun={ws.handleRunSingle} onDelete={ws.handleDeletePrompt} onEdit={ws.setEditingPrompt} loading={pageLoading} />}
      {project && page === 'analysis' && <AnalysisPage results={results} prompts={prompts} project={project} activeRunId={ws.activeAnalysisRunId} setActiveRunId={ws.setActiveRunId} />}
      {project && page === 'runs' && <RunsPage results={results} filter={runFilter} setFilter={setRunFilter} search={runSearchQuery} setSearch={setRunSearchQuery} onRun={() => ws.setModal('run-batch')} onOpen={(r) => { ws.setActiveRunId(r.id); go('analysis'); }} onDelete={ws.handleDeleteExecution} onClear={ws.handleClearResults} loading={pageLoading} />}
      {project && page === 'sources' && <SourcesPage citations={citations.filter(c => c.domain?.toLowerCase().includes(sourceSearch.toLowerCase()))} allCitations={citations} project={project} search={sourceSearch} setSearch={setSourceSearch} results={results} loading={pageLoading} />}
      {project && page === 'competitors' && <CompetitorsPage summary={summary} results={results} project={project} search={competitorSearchQuery} setSearch={setCompetitorSearchQuery} loading={pageLoading} />}
      {project && page === 'model-lab' && <ModelLabPage prompts={prompts} comparePrompt={comparePrompt} setComparePrompt={setComparePrompt} report={ws.compareReport} loading={ws.compareLoading} onCompare={() => ws.handleCompareModels(comparePrompt)} />}
      {project && page === 'intent' && <IntentPage prompts={prompts} classifications={ws.intentDetails} onClassify={ws.handleClassifyPrompts} loading={ws.intentLoading} />}
      {project && page === 'diagnostics' && <DiagnosticsPage cacheStats={ws.cacheStats} cacheLoading={ws.cacheLoading} onRefresh={ws.loadDiagnostics} keys={providerKeys} apiHealth={ws.apiHealth} profile={profile} />}
      {project && page === 'notifications' && <NotificationsPage items={ws.notifications} onRead={(id) => api(`/notifications/${id}/read`, { method: 'PATCH' }).then(() => ws.setNotifications(old => old.map(n => n.id === id ? { ...n, read: true } : n))).catch(() => {})} onReadAll={() => api('/notifications/bulk-read', { method: 'PATCH' }).then(() => ws.setNotifications(old => old.map(n => ({ ...n, read: true })))).catch(() => {})} onDismiss={(id) => api(`/notifications/${id}`, { method: 'DELETE' }).then(() => ws.setNotifications(old => old.filter(n => n.id !== id))).catch(() => {})} onSavePreferences={(p) => api('/notification-preferences', { method: 'PUT', body: JSON.stringify(p) })} />}
      {page === 'profile' && (
        <ProfilePage
          profile={profile}
          profileEdit={profileEdit}
          setProfileEdit={setProfileEdit}
          passwordChange={passwordChange}
          setPasswordChange={setPasswordChange}
          keys={providerKeys}
          setKeys={setKeys}
          onSave={async () => {
            try {
              ws.setError('');
              await updateProfile(profileEdit);
              ws.notify('Profile updated.');
            } catch (err) {
              ws.setError(err.message || 'Action failed');
            }
          }}
          onChangePassword={async () => {
            try {
              ws.setError('');
              await changePassword(passwordChange);
              ws.notify('Password changed.');
              setPasswordChange({ current_password: '', new_password: '' });
            } catch (err) {
              ws.setError(err.message || 'Action failed');
            }
          }}
          onSaveKeys={() => {
            setProviderKeys(providerKeys);
            ws.notify('Provider keys updated.');
          }}
        />
      )}
      {project && page === 'settings' && <SettingsPage project={project} canViewDiagnostics={profile?.is_admin} projectConfig={projectConfig} setProjectConfig={setProjectConfig} onSaveProjectConfig={async () => { await saveProjectConfig(); ws.notify('Settings saved.'); }} onDeleteProject={ws.handleDeleteProject} onEditProject={() => ws.setModal('edit-project')} onNavigate={go} />}

      {ws.confirmDialog && <ConfirmDialog config={ws.confirmDialog} onClose={() => ws.setConfirmDialog(null)} onConfirm={async () => { const a = ws.confirmDialog.onConfirm; ws.setConfirmDialog(null); if (a) await a(); }} />}
      {ws.toast && <div className="toast"><CheckCircle2 size={16} />{ws.toast}</div>}

      {ws.modal === 'create-project' && <CreateProjectModal onClose={() => ws.setModal('')} onSubmit={ws.handleCreateProject} />}
      {ws.modal === 'edit-project' && <EditProjectModal project={project} onClose={() => ws.setModal('')} onSave={ws.handleSaveProjectDetails} />}
      {ws.modal === 'bulk-prompts' && <BulkPromptsModal onClose={() => ws.setModal('')} onAdd={ws.handleAddBulkPrompts} />}
      {ws.modal === 'generate-prompts' && <GeneratePromptsModal selectedModel={selectedModel} variantData={ws.variantData} loading={ws.variantLoading} onGenerate={ws.handleGenerateVariants} onSave={ws.handleSaveVariants} onReset={() => ws.setVariantData(null)} onClose={() => ws.setModal('')} />}
      {ws.modal === 'run-batch' && <RunBatchModal activePromptsCount={prompts.filter(p => p.active).length} selectedModels={selectedModels} setSelectedModels={setSelectedModels} models={models} selectedModel={selectedModel} quota={quota} activeBatch={activeBatch} onStart={ws.handleStartBatch} onNavigate={go} onClose={() => ws.setModal('')} />}
      {ws.modal === 'run-detail' && ws.selectedRun && <RunDetailModal run={ws.selectedRun} ownDomains={project?.domain || []} onClose={() => ws.setModal('')} onDelete={() => { ws.setModal(''); ws.handleDeleteExecution(ws.selectedRun.id); }} />}
      {ws.editingPrompt && <PromptEditorModal prompt={ws.editingPrompt} onClose={() => ws.setEditingPrompt(null)} onSave={ws.handleSavePromptText} />}
    </AppShell>
  );
}

export default function App() {
  return (
    <ThemeProvider>
      <AuthProvider>
        <ProjectProvider>
          <AppContent />
        </ProjectProvider>
      </AuthProvider>
    </ThemeProvider>
  );
}
