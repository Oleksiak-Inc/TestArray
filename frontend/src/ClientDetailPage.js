import { useEffect, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { api } from './api/client';
import { VscAdd } from 'react-icons/vsc';

async function loadClientProjects(clientId) {
  const projects = [];
  let offset = 0;
  let page;
  do {
    page = await api.post('/projects/query', {
      queries: [{ client_id: clientId }],
      offset,
      limit: 500,
    });
    projects.push(...page);
    offset += page.length;
  } while (page.length === 500);
  return projects;
}

function ClientDetailPage() {
  const navigate = useNavigate();
  const { clientId } = useParams();
  const [client, setClient] = useState(null);
  const [projects, setProjects] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    let active = true;
    const parsedClientId = Number(clientId);

    if (!Number.isInteger(parsedClientId) || parsedClientId <= 0) {
      setError('The selected client is invalid.');
      setLoading(false);
      return () => {
        active = false;
      };
    }

    setLoading(true);
    setError('');
    Promise.all([
      api.post('/clients/query', {
        queries: [{ id: parsedClientId }],
        offset: 0,
        limit: 1,
      }),
      loadClientProjects(parsedClientId),
    ])
      .then(([clients, clientProjects]) => {
        if (!active) {
          return;
        }
        if (clients.length === 0) {
          setError('The selected client is unavailable.');
          return;
        }
        setClient(clients[0]);
        setProjects(clientProjects);
      })
      .catch((requestError) => {
        if (active) {
          setError(requestError.message || 'Unable to load the client and its projects.');
        }
      })
      .finally(() => {
        if (active) {
          setLoading(false);
        }
      });

    return () => {
      active = false;
    };
  }, [clientId, reloadKey]);

  return (
    <main className="project-form-page client-detail-page">
      <button
        className="project-form-back"
        type="button"
        onClick={() => navigate('/projects/clients')}
      >
        &lt; BACK TO CLIENTS
      </button>
      {loading && <p className="table-message">LOADING CLIENT...</p>}
      {error && (
        <div className="client-detail-error" role="alert">
          <p>{error}</p>
          <button
            className="technical-button technical-button-secondary"
            type="button"
            onClick={() => setReloadKey((key) => key + 1)}
          >
            RETRY
          </button>
        </div>
      )}
      {!loading && !error && client && (
        <>
          <header className="project-form-heading client-detail-heading">
            <p className="eyebrow">PROJECTS / CLIENT</p>
            <div className="client-detail-title-row">
              <div>
                <h2>{client.name}</h2>
                <p>{projects.length} project{projects.length === 1 ? '' : 's'}</p>
              </div>
              <div className="client-detail-actions">
                <button
                  className="technical-button technical-button-secondary"
                  type="button"
                  onClick={() => navigate(`/clients/${client.id}/edit`)}
                >
                  EDIT CLIENT
                </button>
                <button
                  className="technical-button"
                  type="button"
                  onClick={() => navigate(`/projects/new/${client.id}`)}
                >
                  <VscAdd aria-hidden="true" /> ADD PROJECT
                </button>
              </div>
            </div>
          </header>

          {projects.length === 0 ? (
            <p className="table-message">NO PROJECTS AVAILABLE</p>
          ) : (
            <div className="runs-table-wrap">
              <table className="runs-table client-projects-table">
                <thead>
                  <tr>
                    <th scope="col">PROJECT</th>
                  </tr>
                </thead>
                <tbody>
                  {projects.map((project) => (
                    <tr key={project.id}>
                      <td>
                        <Link
                          className="client-name-link"
                          to={`/projects/${project.id}`}
                        >
                          {project.name}
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </main>
  );
}

export default ClientDetailPage;
