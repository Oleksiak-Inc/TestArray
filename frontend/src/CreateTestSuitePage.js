import { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from './api/client';

function CreateTestSuitePage() {
  const navigate = useNavigate();
  const formActive = useRef(true);
  const [name, setName] = useState('');
  const [projectId, setProjectId] = useState('');
  const [projects, setProjects] = useState([]);
  const [loadingProjects, setLoadingProjects] = useState(true);
  const [projectError, setProjectError] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    formActive.current = true;
    const loadProjects = async () => {
      const allProjects = [];
      try {
        for (let offset = 0; ; offset += 500) {
          const page = await api.post('/projects/query', {
            queries: [{}],
            offset,
            limit: 500,
          });
          allProjects.push(...page);
          if (page.length < 500) {
            break;
          }
        }
        if (active) {
          setProjects(allProjects);
        }
      } catch (requestError) {
        if (active) {
          setProjectError(requestError.message || 'Unable to load projects.');
        }
      } finally {
        if (active) {
          setLoadingProjects(false);
        }
      }
    };
    loadProjects();
    return () => {
      active = false;
      formActive.current = false;
    };
  }, []);

  const createSuite = async (event) => {
    event.preventDefault();
    if (!name.trim()) {
      setError('Enter a test suite name.');
      return;
    }

    setSaving(true);
    setError('');
    try {
      const response = await api.post('/test-suites', {
        name: name.trim(),
        project_id: projectId ? Number(projectId) : null,
      });
      if (!response[0]?.id) {
        throw new Error('The API did not return the created suite.');
      }
      if (formActive.current) {
        navigate('/test-catalog', {
          replace: true,
          state: { selectedSuiteId: response[0].id },
        });
      }
    } catch (requestError) {
      setError(requestError.message || 'Unable to create the test suite.');
      setSaving(false);
    }
  };

  return (
    <main className="catalog-page">
      <button
        className="project-form-back"
        type="button"
        disabled={saving}
        onClick={() => navigate('/test-catalog')}
      >
        &lt; BACK TO TEST CATALOG
      </button>
      <header className="catalog-page-heading">
        <p className="eyebrow">TEST CATALOG / CREATE</p>
        <div className="catalog-heading-row">
          <div>
            <h1>Create a test suite</h1>
            <p>The suite is saved immediately and can start empty.</p>
          </div>
        </div>
      </header>

      <form className="catalog-create-panel suite-create-form" onSubmit={createSuite}>
        <label className="wizard-field">
          Test suite name
          <input
            autoFocus
            maxLength={255}
            value={name}
            onChange={(event) => setName(event.target.value)}
          />
        </label>
        <label className="wizard-field">
          Project ownership
          <select
            disabled={loadingProjects}
            value={projectId}
            onChange={(event) => setProjectId(event.target.value)}
          >
            <option value="">Shared suite</option>
            {projects.map((project) => (
              <option key={project.id} value={project.id}>{project.name}</option>
            ))}
          </select>
        </label>
        {loadingProjects && <p className="catalog-message">Loading project options...</p>}
        {projectError && (
          <p className="project-form-status error-message" role="alert">
            {projectError} You can still create a shared suite.
          </p>
        )}
        {error && <p className="project-form-status error-message" role="alert">{error}</p>}
        <div className="project-form-actions">
          <button
            className="technical-button technical-button-secondary"
            type="button"
            disabled={saving}
            onClick={() => navigate('/test-catalog')}
          >
            CANCEL
          </button>
          <button className="technical-button" disabled={saving || !name.trim()} type="submit">
            {saving ? 'SAVING...' : 'SAVE SUITE'}
          </button>
        </div>
      </form>
    </main>
  );
}

export default CreateTestSuitePage;
