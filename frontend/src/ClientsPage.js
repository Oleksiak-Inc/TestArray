import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "./api/client";
import { VscAdd } from "react-icons/vsc";

function ClientsPage() {
  const navigate = useNavigate();
  const [clients, setClients] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;

    api
      .post("/clients/query", { queries: [{}], offset: 0, limit: 500 })
      .then((result) => {
        if (active) {
          setClients(result);
        }
      })
      .catch((requestError) => {
        if (active) {
          setError(requestError.message || "Unable to load clients.");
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
  }, []);

  return (
    <main className="project-form-page">
      <div className="project-form-heading">
        <p className="eyebrow">PROJECTS / CLIENTS</p>
        <div className="clients-page-heading">
          <div>
            <h2>SELECT A CLIENT</h2>
            <p>Choose an existing client to add a project.</p>
          </div>
          <button
            className="technical-button"
            type="button"
            onClick={() => navigate("/clients/new")}
          >
            <VscAdd aria-hidden="true" /> ADD CLIENT
          </button>
        </div>
      </div>

      {loading && <p className="table-message">LOADING CLIENTS...</p>}
      {error && (
        <p className="table-message error-message" role="alert">
          UNABLE TO LOAD CLIENTS: {error}
        </p>
      )}
      {!loading && !error && clients.length === 0 && (
        <p className="table-message">NO CLIENTS AVAILABLE</p>
      )}
      {!loading && !error && clients.length > 0 && (
        <div className="runs-table-wrap">
          <table className="runs-table clients-table">
            <thead>
              <tr>
                <th scope="col">CLIENT</th>
                <th scope="col">ACTION</th>
              </tr>
            </thead>
            <tbody>
              {clients.map((client) => (
                <tr key={client.id}>
                  <td>
                    <Link
                      className="client-name-link"
                      to={`/clients/${client.id}`}
                    >
                      {client.name}
                    </Link>
                  </td>
                  <td>
                    <button
                      className="technical-button client-add-project"
                      type="button"
                      aria-label={`Add project to ${client.name}`}
                      onClick={() => navigate(`/projects/new/${client.id}`)}
                    >
                      +
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </main>
  );
}

export default ClientsPage;
