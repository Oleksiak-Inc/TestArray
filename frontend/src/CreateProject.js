import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api } from "./api/client";
import ConfirmationDialog from "./ConfirmationDialog";

function CreateProject({ onProjectCreated }) {
  const navigate = useNavigate();
  const { clientId } = useParams();
  const [client, setClient] = useState(null);
  const [projectName, setProjectName] = useState("");
  const [loadingClient, setLoadingClient] = useState(true);
  const [clientError, setClientError] = useState("");
  const [status, setStatus] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [pendingProjectName, setPendingProjectName] = useState(null);

  useEffect(() => {
    let active = true;
    const parsedClientId = Number(clientId);

    if (!Number.isInteger(parsedClientId) || parsedClientId <= 0) {
      setClientError("The selected client is invalid.");
      setLoadingClient(false);
      return () => {
        active = false;
      };
    }

    api
      .post("/clients/query", {
        queries: [{ id: parsedClientId }],
        offset: 0,
        limit: 1,
      })
      .then((result) => {
        if (active) {
          if (result.length === 0) {
            setClientError("The selected client is unavailable.");
          } else {
            setClient(result[0]);
          }
        }
      })
      .catch((error) => {
        if (active) {
          setClientError(error.message || "Unable to load the selected client.");
        }
      })
      .finally(() => {
        if (active) {
          setLoadingClient(false);
        }
      });

    return () => {
      active = false;
    };
  }, [clientId]);

  const handleSubmit = (event) => {
    event.preventDefault();
    setStatus("");
    setPendingProjectName(projectName.trim());
  };

  const confirmCreate = async () => {
    if (!client || !pendingProjectName) {
      return;
    }

    setIsSubmitting(true);

    try {
      const response = await api.post("/projects", {
        name: pendingProjectName,
        client_id: client.id,
      });

      if (!Array.isArray(response) || response.length === 0) {
        throw new Error("Project creation did not return the created project.");
      }

      onProjectCreated(response[0]);
      setPendingProjectName(null);
      navigate("/dashboard", { replace: true });
    } catch (error) {
      setStatus(error.message || "Project creation failed. Please try again.");
      setPendingProjectName(null);
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <main className="project-form-page">
      <button
        className="project-form-back"
        type="button"
        onClick={() => navigate("/projects/clients")}
      >
        &lt; Back
      </button>
      <div className="project-form-heading">
        <p className="eyebrow">PROJECTS / NEW</p>
        <h2>ADD PROJECT</h2>
        <p>
          {loadingClient
            ? "Loading selected client..."
            : client
              ? `New project for ${client.name}.`
              : "Select an available client to continue."}
        </p>
      </div>

      {clientError && (
        <p className="table-message error-message" role="alert">
          {clientError}
        </p>
      )}
      {!loadingClient && client && (
        <form className="project-form" onSubmit={handleSubmit}>
          <label htmlFor="projectName">PROJECT NAME</label>
          <input
            id="projectName"
            name="projectName"
            type="text"
            autoComplete="off"
            maxLength={255}
            required
            value={projectName}
            onChange={(event) => setProjectName(event.target.value)}
          />

          {status && (
            <p className="project-form-status error-message" role="alert">
              {status}
            </p>
          )}

          <div className="project-form-actions">
            <button
              className="technical-button technical-button-secondary"
              type="button"
              onClick={() => navigate("/projects/clients")}
            >
              CANCEL
            </button>
            <button
              className="technical-button"
              type="submit"
              disabled={isSubmitting || projectName.trim().length < 1}
            >
              CREATE
            </button>
          </div>
        </form>
      )}
      {loadingClient && <p className="table-message">LOADING CLIENT...</p>}
      {pendingProjectName && client && (
        <ConfirmationDialog
          title="Create project?"
          message={`Create project "${pendingProjectName}" for client "${client.name}"?`}
          confirmLabel="CREATE"
          isSubmitting={isSubmitting}
          onCancel={() => setPendingProjectName(null)}
          onConfirm={confirmCreate}
        />
      )}
    </main>
  );
}

export default CreateProject;
