import './App.css';
import { useCallback, useEffect, useRef, useState } from 'react';
import {
  BrowserRouter as Router,
  Routes,
  Route,
  Navigate,
  Link,
  useLocation,
  useNavigate,
} from 'react-router-dom';
import Login from './Login';
import Register from './Register';
import Dashboard from './Dashboard';
import ClientsPage from './ClientsPage';
import ClientDetailPage from './ClientDetailPage';
import CreateClient from './CreateClient';
import CreateProject from './CreateProject';
import EditClient from './EditClient';
import ProjectMembersPage from './ProjectMembersPage';
import AdminPage from './AdminPage';
import AdminUsersPage from './AdminUsersPage';
import ProjectRunsPage from './ProjectRunsPage';
import RunExecutionsPage from './RunExecutionsPage';
import CreateRunPage from './CreateRunPage';
import TestCatalogPage from './TestCatalogPage';
import CreateTestSuitePage from './CreateTestSuitePage';
import TestSuiteWorkspacePage from './TestSuiteWorkspacePage';
import { authApi } from './api/auth';
import {
  api,
  isServerUnavailableError,
  setAuthSessionGeneration,
} from './api/client';
import { useClickOutside } from './useClickOutside';
import {
  VscAccount,
  VscChevronDown,
  VscChevronRight,
  VscEllipsis,
  VscEdit,
  VscFolder,
  VscHome,
  VscLayoutSidebarLeft,
  VscLayoutSidebarLeftOff,
  VscBeaker,
  VscShield,
  VscSignOut,
} from 'react-icons/vsc';

function AuthenticatedShell({
  children,
  currentUser,
  profileError,
  profileLoading,
  onProfileRetry,
  createdProject,
  updatedClient,
  onLogout,
}) {
  const navigate = useNavigate();
  const [menuOpen, setMenuOpen] = useState(true);
  const [projectsOpen, setProjectsOpen] = useState(false);
  const [projectsActionsOpen, setProjectsActionsOpen] = useState(false);
  const [projects, setProjects] = useState([]);
  const [projectsLoading, setProjectsLoading] = useState(true);
  const [projectsError, setProjectsError] = useState('');
  const [accountMenuOpen, setAccountMenuOpen] = useState(false);
  const [headerVisible, setHeaderVisible] = useState(true);
  const lastScrollY = useRef(0);
  const projectsRef = useRef(projects);
  const projectChangesRef = useRef(new Map());
  const projectChangeVersionRef = useRef(0);
  const projectsActionsRef = useRef(null);
  const projectMenuItemRef = useRef(null);
  const accountAreaRef = useRef(null);
  const logoutMenuItemRef = useRef(null);
  const closeProjectsActions = useCallback(() => setProjectsActionsOpen(false), []);
  const closeAccountMenu = useCallback(() => setAccountMenuOpen(false), []);

  projectsRef.current = projects;
  useClickOutside(projectsActionsRef, projectsActionsOpen, closeProjectsActions);
  useClickOutside(accountAreaRef, accountMenuOpen, closeAccountMenu);

  useEffect(() => {
    if (projectsActionsOpen) {
      projectMenuItemRef.current?.focus();
    }
  }, [projectsActionsOpen]);

  useEffect(() => {
    if (accountMenuOpen) {
      logoutMenuItemRef.current?.focus();
    }
  }, [accountMenuOpen]);

  const userLabel = currentUser
    ? `${currentUser.first_name} ${currentUser.last_name}`
    : 'CURRENT USER';
  const initials = currentUser
    ? `${currentUser.first_name?.[0] || ''}${currentUser.last_name?.[0] || ''}`.toUpperCase()
    : 'U';
  const platformPermissions = new Set(currentUser?.platform_permissions || []);
  const showAdminNavigation = [
    'user.read',
    'user.activate',
    'user_group.read',
    'user_group_members.read',
    'user_group_members.write',
  ].some((permission) => platformPermissions.has(permission));

  const renderMenuIcon = (isOpen) => {
    const Icon = isOpen ? VscLayoutSidebarLeftOff : VscLayoutSidebarLeft;
    return <Icon className="sidebar-toggle-icon" aria-hidden="true" />;
  };

  useEffect(() => {
    let active = true;
    const requestVersion = projectChangeVersionRef.current;

    api
      .post('/projects/query', { queries: [{}], offset: 0, limit: 500 })
      .then((result) => {
        if (active) {
          const refreshedProjects = [...result];
          for (const [projectId, change] of projectChangesRef.current) {
            if (change.version <= requestVersion) {
              continue;
            }
            const existingIndex = refreshedProjects.findIndex(
              (project) => project.id === projectId,
            );
            if (existingIndex >= 0) {
              refreshedProjects[existingIndex] = {
                ...refreshedProjects[existingIndex],
                ...change.project,
              };
            } else if (change.includeIfMissing) {
              refreshedProjects.push(change.project);
            }
          }
          setProjects(refreshedProjects);
          setProjectsError('');
        }
      })
      .catch((error) => {
        if (active) {
          setProjectsError(error.message || 'Unable to load projects.');
        }
      })
      .finally(() => {
        if (active) {
          setProjectsLoading(false);
        }
      });

    return () => {
      active = false;
    };
  }, [createdProject]);

  useEffect(() => {
    if (createdProject) {
      const version = ++projectChangeVersionRef.current;
      projectChangesRef.current.set(createdProject.id, {
        version,
        project: createdProject,
        includeIfMissing: true,
      });
      setProjects((currentProjects) => [
        ...currentProjects.filter(
          (project) => project.id !== createdProject.id,
        ),
        createdProject,
      ]);
    }
  }, [createdProject]);

  useEffect(() => {
    if (updatedClient) {
      for (const project of projectsRef.current) {
        if (project.client_id === updatedClient.id) {
          const version = ++projectChangeVersionRef.current;
          projectChangesRef.current.set(project.id, {
            version,
            project: { ...project, client_name: updatedClient.name },
            includeIfMissing: false,
          });
        }
      }
      setProjects((currentProjects) =>
        currentProjects.map((project) =>
          project.client_id === updatedClient.id
            ? { ...project, client_name: updatedClient.name }
            : project,
        ),
      );
    }
  }, [updatedClient]);

  useEffect(() => {
    const handleScroll = () => {
      const currentScrollY = window.scrollY;
      const maxScrollY =
        document.documentElement.scrollHeight - window.innerHeight;
      const hideThreshold = Math.max(1, maxScrollY * 0.05);

      if (
        currentScrollY < lastScrollY.current ||
        currentScrollY <= hideThreshold
      ) {
        setHeaderVisible(true);
      } else {
        setHeaderVisible(false);
      }

      lastScrollY.current = currentScrollY;
    };

    window.addEventListener('scroll', handleScroll, { passive: true });
    return () => window.removeEventListener('scroll', handleScroll);
  }, []);

  const toggleMenu = () => {
    if (menuOpen) {
      setAccountMenuOpen(false);
    }
    setMenuOpen(!menuOpen);
  };

  const handleLogout = async () => {
    let logoutError;
    try {
      await authApi.logout();
    } catch (error) {
      logoutError = error.message || 'The server could not confirm logout.';
    }

    setAccountMenuOpen(false);
    onLogout();
    navigate('/login', {
      replace: true,
      state: logoutError ? { logoutError } : undefined,
    });
  };

  return (
    <div
      className={`authenticated-shell${headerVisible ? '' : ' app-header-hidden'}`}
    >
      <header className={`App-header${headerVisible ? '' : ' App-header-hidden'}`}>
        <button
          className="sidebar-toggle"
          type="button"
          aria-label={menuOpen ? 'Hide navigation menu' : 'Show navigation menu'}
          aria-expanded={menuOpen}
          aria-controls="left-navigation-pane"
          onClick={toggleMenu}
        >
          {renderMenuIcon(menuOpen)}
        </button>
        <Link className="App-title" to="/" aria-label="TestArray home">
          TestArray
        </Link>
      </header>

      <aside
        className={`left-pane${menuOpen ? ' left-pane-open' : ''}${headerVisible ? '' : ' left-pane-header-hidden'}`}
        id="left-navigation-pane"
        aria-label="Main navigation"
        aria-hidden={!menuOpen}
      >
        <nav className="navigation-tree">
          <Link
            className="tree-item tree-link"
            to="/dashboard"
            onClick={() => setMenuOpen(false)}
            tabIndex={menuOpen ? 0 : -1}
          >
            <VscHome className="tree-marker" aria-hidden="true" />
            <span>HOME</span>
          </Link>

          <div className="projects-navigation-row">
            <button
              className="tree-item projects-tree-toggle"
              type="button"
              aria-expanded={projectsOpen}
              tabIndex={menuOpen ? 0 : -1}
              onClick={() => setProjectsOpen((isOpen) => !isOpen)}
            >
              {projectsOpen ? (
                <VscChevronDown className="tree-caret" aria-hidden="true" />
              ) : (
                <VscChevronRight className="tree-caret" aria-hidden="true" />
              )}
              <span>PROJECTS</span>
            </button>
            <div className="projects-actions" ref={projectsActionsRef}>
              <button
                className="projects-actions-trigger"
                type="button"
                aria-label="Project options"
                aria-haspopup="menu"
                aria-expanded={projectsActionsOpen}
                tabIndex={menuOpen ? 0 : -1}
                onClick={() => setProjectsActionsOpen((isOpen) => !isOpen)}
              >
                <VscEllipsis aria-hidden="true" />
              </button>
              {projectsActionsOpen && (
                <div
                  className="projects-actions-menu"
                  role="menu"
                  aria-label="Project options"
                >
                  <button
                    ref={projectMenuItemRef}
                    type="button"
                    role="menuitem"
                    tabIndex={menuOpen ? 0 : -1}
                    onClick={() => {
                      setProjectsActionsOpen(false);
                      setMenuOpen(false);
                      navigate('/projects/clients');
                    }}
                  >
                    VIEW CLIENTS
                  </button>
                </div>
              )}
            </div>
          </div>
          {projectsOpen && (
            <div className="client-groups">
              {projectsLoading && (
                <p className="projects-message">Loading projects...</p>
              )}
              {projectsError && (
                <p className="projects-message projects-error" role="alert">
                  Unable to load projects: {projectsError}
                </p>
              )}
              {!projectsLoading && !projectsError && projects.length === 0 && (
                <p className="projects-message">No projects available</p>
              )}
              {!projectsLoading &&
                !projectsError &&
                Object.values(
                  projects.reduce((groups, project) => {
                    if (!groups[project.client_id]) {
                      groups[project.client_id] = {
                        id: project.client_id,
                        name: project.client_name,
                        projects: [],
                      };
                    }
                    groups[project.client_id].projects.push(project);
                    return groups;
                  }, {}),
                ).map((clientGroup) => (
                  <section
                    className="client-group"
                    aria-label={`${clientGroup.name} projects`}
                    key={clientGroup.id}
                  >
                    <div className="client-group-heading">
                      <button
                        className="client-group-name"
                        type="button"
                        tabIndex={menuOpen ? 0 : -1}
                        onClick={() => {
                          setMenuOpen(false);
                          navigate(`/clients/${clientGroup.id}`);
                        }}
                      >
                        {clientGroup.name}
                      </button>
                      <button
                        className="client-edit-button"
                        type="button"
                        aria-label={`Edit ${clientGroup.name}`}
                        title={`Edit ${clientGroup.name}`}
                        tabIndex={menuOpen ? 0 : -1}
                        onClick={() => {
                          setMenuOpen(false);
                          navigate(`/clients/${clientGroup.id}/edit`);
                        }}
                      >
                        <VscEdit aria-hidden="true" />
                      </button>
                    </div>
                    {clientGroup.projects.map((project) => (
                      <div className="project-entry-row" key={project.id}>
                        <button
                          className="tree-item tree-child project-entry"
                          type="button"
                          tabIndex={menuOpen ? 0 : -1}
                          onClick={() => {
                            setMenuOpen(false);
                            navigate(`/projects/${project.id}`);
                          }}
                        >
                          <VscFolder className="tree-marker" aria-hidden="true" />
                          <span>{project.name}</span>
                        </button>
                        <button
                          className="project-members-button"
                          type="button"
                          aria-label={`Manage members for ${project.name}`}
                          title={`Manage members for ${project.name}`}
                          tabIndex={menuOpen ? 0 : -1}
                          onClick={() => {
                            setMenuOpen(false);
                            navigate(`/projects/${project.id}/members`);
                          }}
                        >
                          <VscAccount aria-hidden="true" />
                        </button>
                      </div>
                    ))}
                  </section>
                ))}
            </div>
          )}

          <button
            className="tree-item"
            type="button"
            tabIndex={menuOpen ? 0 : -1}
            onClick={() => {
              setMenuOpen(false);
              navigate('/test-catalog');
            }}
          >
            <VscBeaker className="tree-marker" aria-hidden="true" />
            <span>TEST CATALOG</span>
          </button>
          {showAdminNavigation && (
            <button
              className="tree-item"
              type="button"
              tabIndex={menuOpen ? 0 : -1}
              onClick={() => {
                setMenuOpen(false);
                navigate('/admin');
              }}
            >
              <VscShield className="tree-marker" aria-hidden="true" />
              <span>ADMIN</span>
            </button>
          )}
        </nav>

        <div className="account-area" ref={accountAreaRef}>
          <div className="pane-divider" />
          {accountMenuOpen && (
            <div className="account-dropdown" role="menu" aria-label="User menu">
              <div className="account-dropdown-profile">
                <span>{userLabel}</span>
                {currentUser?.email && (
                  <small>{currentUser.email}</small>
                )}
              </div>
              <div className="pane-divider dropdown-divider" />
              <button
                ref={logoutMenuItemRef}
                className="logout-menu-item"
                type="button"
                role="menuitem"
                tabIndex={menuOpen ? 0 : -1}
                onClick={handleLogout}
              >
                <VscSignOut aria-hidden="true" />
                <span>LOG OUT</span>
              </button>
            </div>
          )}
          <button
            className="account-trigger"
            type="button"
            aria-expanded={accountMenuOpen}
            aria-haspopup="menu"
            tabIndex={menuOpen ? 0 : -1}
            onClick={() => setAccountMenuOpen((isOpen) => !isOpen)}
          >
            <span className="user-avatar" aria-hidden="true">{initials}</span>
            <span className="account-name">{userLabel}</span>
            {accountMenuOpen ? (
              <VscChevronDown className="account-caret" aria-hidden="true" />
            ) : (
              <VscChevronRight className="account-caret account-caret-up" aria-hidden="true" />
            )}
          </button>
        </div>
      </aside>

      <div className={`app-content${menuOpen ? ' app-content-shifted' : ''}`}>
        {profileError && (
          <div className="projects-message projects-error" role="alert">
            Unable to load your profile: {profileError}{' '}
            <button type="button" onClick={onProfileRetry}>
              Retry
            </button>
          </div>
        )}
        {!currentUser && profileLoading && <p>Loading your profile...</p>}
        {children}
      </div>
    </div>
  );
}

function SignedOutRedirect() {
  const location = useLocation();
  const from = `${location.pathname}${location.search}${location.hash}`;

  return (
    <Navigate
      to="/login"
      replace
      state={{ from }}
    />
  );
}

function RegistrationSuccess() {
  const navigate = useNavigate();

  return (
    <div className="credentials-container">
      <p>Registration successful, please wait for admin to approve your account</p>
      <button type="button" onClick={() => navigate('/login')}>
        Go to login
      </button>
    </div>
  );
}

function App() {
  const [authStatus, setAuthStatus] = useState('checking');
  const [currentUser, setCurrentUser] = useState(null);
  const [profileError, setProfileError] = useState('');
  const [profileLoading, setProfileLoading] = useState(false);
  const [retryingServer, setRetryingServer] = useState(false);
  const [createdProject, setCreatedProject] = useState(null);
  const [updatedClient, setUpdatedClient] = useState(null);
  const authStatusRef = useRef(authStatus);
  const sessionGenerationRef = useRef(0);
  const profileRequestIdRef = useRef(0);

  authStatusRef.current = authStatus;

  const updateAuthStatus = useCallback((nextStatus) => {
    authStatusRef.current = nextStatus;
    setAuthStatus(nextStatus);
  }, []);

  const refreshCurrentUser = useCallback(async ({
      generation = sessionGenerationRef.current,
      authCheck = false,
    } = {}) => {
      const requestId = ++profileRequestIdRef.current;
      setProfileLoading(true);
      setProfileError('');
      try {
        const user = await authApi.current();
        if (
          generation !== sessionGenerationRef.current ||
          requestId !== profileRequestIdRef.current
        ) {
          return;
        }
        setCurrentUser(user?.id ? user : null);
        if (authCheck) {
          updateAuthStatus(user?.id ? 'authenticated' : 'unauthenticated');
        }
      } catch (error) {
        if (
          generation !== sessionGenerationRef.current ||
          requestId !== profileRequestIdRef.current
        ) {
          return;
        }
        setProfileError(error.message || 'Unable to load your profile.');
        if (authCheck) {
          setCurrentUser(null);
          updateAuthStatus(
            isServerUnavailableError(error) ? 'unavailable' : 'unauthenticated',
          );
        }
      } finally {
        if (
          generation === sessionGenerationRef.current &&
          requestId === profileRequestIdRef.current
        ) {
          setProfileLoading(false);
        }
      }
    }, [updateAuthStatus]);

  useEffect(() => {
    const handleSessionExpired = (event) => {
      if (
        event.detail?.sessionGeneration !== sessionGenerationRef.current
      ) {
        return;
      }
      sessionGenerationRef.current += 1;
      setAuthSessionGeneration(sessionGenerationRef.current);
      profileRequestIdRef.current += 1;
      setProfileError('');
      setProfileLoading(false);
      setCurrentUser(null);
      updateAuthStatus('unauthenticated');
    };
    const handleServerUnavailable = () => {
      if (authStatusRef.current !== 'authenticated') {
        updateAuthStatus('unavailable');
      }
    };
    window.addEventListener('auth:session-expired', handleSessionExpired);
    window.addEventListener('api:server-unavailable', handleServerUnavailable);
    return () => {
      window.removeEventListener('auth:session-expired', handleSessionExpired);
      window.removeEventListener(
        'api:server-unavailable',
        handleServerUnavailable,
      );
    };
  }, [updateAuthStatus]);

  useEffect(() => {
    sessionGenerationRef.current += 1;
    setAuthSessionGeneration(sessionGenerationRef.current);
    refreshCurrentUser({ generation: sessionGenerationRef.current, authCheck: true });
  }, [refreshCurrentUser]);

  const retryServerConnection = async () => {
    setRetryingServer(true);
    try {
      await refreshCurrentUser({ authCheck: true });
    } finally {
      setRetryingServer(false);
    }
  };

  const handleLoginSuccess = () => {
    sessionGenerationRef.current += 1;
    setAuthSessionGeneration(sessionGenerationRef.current);
    profileRequestIdRef.current += 1;
    setCreatedProject(null);
    setCurrentUser(null);
    setProfileError('');
    updateAuthStatus('authenticated');
    refreshCurrentUser({ generation: sessionGenerationRef.current });
  };

  return (
    <Router>
      <div className="App">
        {authStatus === 'unavailable' ? (
          <>
            <header className="App-header">
              <Link className="App-title" to="/" aria-label="TestArray home">
                TestArray
              </Link>
            </header>
            <main className="server-unavailable-page" role="alert">
              <h1>Server unavailable</h1>
              <p>
                The application server is not available at the moment. Please
                try again later.
              </p>
              <button
                className="technical-button"
                type="button"
                disabled={retryingServer}
                onClick={retryServerConnection}
              >
                {retryingServer ? 'CHECKING SERVER...' : 'TRY AGAIN'}
              </button>
            </main>
          </>
        ) : authStatus === 'checking' ? (
          <>
            <header className="App-header">
              <Link className="App-title" to="/" aria-label="TestArray home">
                TestArray
              </Link>
            </header>
            <div>Checking session...</div>
          </>
        ) : authStatus === 'authenticated' ? (
            <AuthenticatedShell
              currentUser={currentUser}
              profileError={profileError}
              profileLoading={profileLoading}
              onProfileRetry={() =>
                refreshCurrentUser({ generation: sessionGenerationRef.current })
              }
              createdProject={createdProject}
              updatedClient={updatedClient}
              onLogout={() => {
                sessionGenerationRef.current += 1;
                setAuthSessionGeneration(sessionGenerationRef.current);
                profileRequestIdRef.current += 1;
                setProfileError('');
                setProfileLoading(false);
                setCreatedProject(null);
                setCurrentUser(null);
                updateAuthStatus('unauthenticated');
              }}
            >
              <Routes>
                <Route
                  path="/admin"
                  element={<AdminPage currentUser={currentUser} />}
                />
                <Route
                  path="/admin/users"
                  element={
                    <AdminUsersPage
                      currentUser={currentUser}
                      onCurrentUserUpdate={setCurrentUser}
                    />
                  }
                />
                <Route
                  path="/admin/users/:userId/groups"
                  element={
                    <AdminUsersPage
                      currentUser={currentUser}
                      onCurrentUserUpdate={setCurrentUser}
                    />
                  }
                />
                <Route path="/dashboard" element={<Dashboard />} />
                <Route path="/test-catalog" element={<TestCatalogPage />} />
                <Route
                  path="/test-catalog/create"
                  element={<CreateTestSuitePage />}
                />
                <Route
                  path="/test-catalog/suites/:suiteId"
                  element={<TestSuiteWorkspacePage />}
                />
                <Route path="/projects/clients" element={<ClientsPage />} />
                <Route
                  path="/projects"
                  element={<Navigate to="/projects/clients" replace />}
                />
                <Route
                  path="/clients/:clientId"
                  element={<ClientDetailPage />}
                />
                <Route
                  path="/projects/:projectId/runs/new"
                  element={<CreateRunPage />}
                />
                <Route
                  path="/projects/:projectId/runs/:runId/edit"
                  element={<CreateRunPage />}
                />
                <Route
                  path="/runs/:runId"
                  element={<RunExecutionsPage currentUser={currentUser} />}
                />
                <Route
                  path="/projects/:projectId"
                  element={<ProjectRunsPage />}
                />
                <Route
                  path="/projects/:projectId/members"
                  element={<ProjectMembersPage />}
                />
                <Route
                  path="/projects/new/:clientId"
                  element={
                    <CreateProject
                      onProjectCreated={setCreatedProject}
                    />
                  }
                />
                <Route
                  path="/clients/new"
                  element={
                    <CreateClient onProjectCreated={setCreatedProject} />
                  }
                />
                <Route
                  path="/clients/:clientId/edit"
                  element={
                    <EditClient onClientUpdated={setUpdatedClient} />
                  }
                />
                <Route path="/" element={<Navigate to="/dashboard" replace />} />
                <Route path="*" element={<Navigate to="/dashboard" replace />} />
              </Routes>
            </AuthenticatedShell>
        ) : (
          <>
            <header className="App-header">
              <Link className="App-title" to="/" aria-label="TestArray home">
                TestArray
              </Link>
            </header>
            <Routes>
              <Route
                path="/login"
                element={
                  <Login
                    onLoginSuccess={handleLoginSuccess}
                  />
                }
              />
              <Route path="/register" element={<Register />} />
              <Route
                path="/registration-success"
                element={<RegistrationSuccess />}
              />
              <Route path="/dashboard" element={<SignedOutRedirect />} />
              <Route path="/" element={<SignedOutRedirect />} />
              <Route path="*" element={<SignedOutRedirect />} />
            </Routes>
          </>
        )}
      </div>
    </Router>
  );
}

export default App;
