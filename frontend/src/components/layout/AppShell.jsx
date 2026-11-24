export function AppShell({ sidebar, topbar, children, mobileNav, onCloseMobileNav }) {
  return (
    <div className="app-shell">
      {sidebar}
      <div className="main-column">
        {topbar}
        <main className="content-area">
          {children}
        </main>
      </div>
      {mobileNav && (
        <button
          type="button"
          className="mobile-scrim"
          onClick={onCloseMobileNav}
          aria-label="Close navigation"
        />
      )}
    </div>
  );
}

export default AppShell;
