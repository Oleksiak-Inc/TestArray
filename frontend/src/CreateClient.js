import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "./api/client";
import ConfirmationDialog from "./ConfirmationDialog";

function CreateClient({ onProjectCreated }) {
  const navigate = useNavigate();
  const [clientName, setClientName] = useState("");
  const [projectName, setProjectName] = useState("");
  const [status, setStatus] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [customProjectNameEnabled, setCustomProjectNameEnabled] =
    useState(false);
  const [pendingCreation, setPendingCreation] = useState(null);

  const handleSubmit = (event) => {
    event.preventDefault();
    setStatus("");
    setPendingCreation({
      name: clientName.trim(),
      projectName: customProjectNameEnabled
        ? projectName.trim()
        : `${clientName.trim()} Workspace`,
    });
  };

  const confirmCreate = async () => {
    if (!pendingCreation) {
      return;
    }

    setIsSubmitting(true);

    try {
      const response = await api.post("/clients", {
        name: pendingCreation.name,
        project_name: pendingCreation.projectName,
      });

      if (!Array.isArray(response) || !response[0]?.project) {
        throw new Error(
          "Client creation did not return its initial project.",
        );
      }

      onProjectCreated(response[0].project);
      setPendingCreation(null);
      navigate(`/clients/${response[0].project.client_id}`, { replace: true });
    } catch (error) {
      setStatus(error.message || "Client creation failed. Please try again.");
      setPendingCreation(null);
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <main className="project-form-page">
      <div className="project-form-heading">
        <p className="eyebrow">PROJECTS / CLIENTS / NEW</p>
        <h2>ADD CLIENT</h2>
        <p>
          Creating a client also creates its first project in the same
          transaction.
        </p>
      </div>

      <form className="project-form" onSubmit={handleSubmit}>
        <label htmlFor="clientName">CLIENT NAME</label>
        <input
          id="clientName"
          name="clientName"
          type="text"
          autoComplete="off"
          maxLength={255}
          required
          value={clientName}
          onChange={(event) => setClientName(event.target.value)}
        />

        <label htmlFor="projectName">FIRST PROJECT NAME</label>
        <label className="project-name-custom-toggle">
          <input
            type="checkbox"
            checked={customProjectNameEnabled}
            onChange={(event) => {
              const enabled = event.target.checked;
              setCustomProjectNameEnabled(enabled);
              if (enabled && !projectName) {
                setProjectName(
                  clientName.trim() ? `${clientName.trim()} Workspace` : "",
                );
              }
            }}
          />
          Set a custom first project name
        </label>
        <input
          id="projectName"
          name="projectName"
          type="text"
          autoComplete="off"
          maxLength={255}
          placeholder={`${clientName.trim() || "[Client]"} Workspace`}
          value={
            customProjectNameEnabled
              ? projectName
              : `${clientName.trim() || "[Client]"} Workspace`
          }
          onChange={(event) => setProjectName(event.target.value)}
          disabled={!customProjectNameEnabled}
          required={customProjectNameEnabled}
        />

        <p className="project-form-status">
          A client must have at least one project. Use the default workspace
          name, or check the box to enter a custom name.
        </p>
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
            disabled={
              isSubmitting ||
              clientName.trim().length < 1 ||
              (customProjectNameEnabled && projectName.trim().length < 1)
            }
          >
            CREATE
          </button>
        </div>
      </form>
      {pendingCreation && (
        <ConfirmationDialog
          title="Create client and first project?"
          message={`Create client "${pendingCreation.name}" with first project "${pendingCreation.projectName}"?`}
          confirmLabel="CREATE"
          isSubmitting={isSubmitting}
          onCancel={() => setPendingCreation(null)}
          onConfirm={confirmCreate}
        />
      )}
    </main>
  );
}

export default CreateClient;
