import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api } from "./api/client";

function EditClient({ onClientUpdated }) {
  const navigate = useNavigate();
  const { clientId } = useParams();
  const [client, setClient] = useState(null);
  const [name, setName] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);

  useEffect(() => {
    let active = true;
    const parsedClientId = Number(clientId);

    if (!Number.isInteger(parsedClientId) || parsedClientId <= 0) {
      setError("The selected client is invalid.");
      setLoading(false);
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
            setError("The selected client is unavailable.");
          } else {
            setClient(result[0]);
            setName(result[0].name);
          }
        }
      })
      .catch((requestError) => {
        if (active) {
          setError(requestError.message || "Unable to load the selected client.");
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
  }, [clientId]);

  const handleSubmit = async (event) => {
    event.preventDefault();
    if (!client || name.trim().length === 0) {
      return;
    }

    setError("");
    setIsSubmitting(true);

    try {
      const response = await api.put(`/clients/${client.id}`, {
        id: client.id,
        name: name.trim(),
      });
      if (!Array.isArray(response) || response.length === 0) {
        throw new Error("Client update did not return the updated client.");
      }

      onClientUpdated(response[0]);
      navigate("/dashboard", { replace: true });
    } catch (requestError) {
      setError(requestError.message || "Client update failed. Please try again.");
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <main className="project-form-page">
      <button
        className="project-form-back"
        type="button"
        onClick={() => navigate("/dashboard")}
      >
        &lt; Back
      </button>
      <div className="project-form-heading">
        <p className="eyebrow">CLIENTS / EDIT</p>
        <h2>EDIT CLIENT</h2>
        <p>{client ? `Update ${client.name}.` : "Edit client details."}</p>
      </div>

      {loading && <p className="table-message">LOADING CLIENT...</p>}
      {error && (
        <p className="table-message error-message" role="alert">
          {error}
        </p>
      )}
      {!loading && client && (
        <form className="project-form" onSubmit={handleSubmit}>
          <label htmlFor="clientName">CLIENT NAME</label>
          <input
            id="clientName"
            name="clientName"
            type="text"
            autoComplete="off"
            maxLength={255}
            required
            value={name}
            onChange={(event) => setName(event.target.value)}
          />
          <div className="project-form-actions">
            <button
              className="technical-button technical-button-secondary"
              type="button"
              onClick={() => navigate("/dashboard")}
            >
              CANCEL
            </button>
            <button
              className="technical-button"
              type="submit"
              disabled={isSubmitting || name.trim().length === 0}
            >
              {isSubmitting ? "SAVING..." : "SAVE"}
            </button>
          </div>
        </form>
      )}
    </main>
  );
}

export default EditClient;
