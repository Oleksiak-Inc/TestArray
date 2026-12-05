import { useNavigate } from "react-router-dom";
import { VscAccount } from "react-icons/vsc";

function AdminPage({ currentUser }) {
  const navigate = useNavigate();
  const permissions = new Set(currentUser?.platform_permissions || []);

  return (
    <main className="project-form-page admin-page">
      <div className="project-form-heading">
        <p className="eyebrow">PLATFORM / ADMIN</p>
        <h2>ADMINISTRATION</h2>
        <p>Manage platform accounts and access.</p>
      </div>
      {permissions.has("user.read") ? (
        <button
          className="technical-button admin-feature-button"
          type="button"
          onClick={() => navigate("/admin/users")}
        >
          <VscAccount aria-hidden="true" />
          USERS
        </button>
      ) : (
        <p className="table-message error-message" role="alert">
          You do not have permission to view platform users.
        </p>
      )}
    </main>
  );
}

export default AdminPage;
