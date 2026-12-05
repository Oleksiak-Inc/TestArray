import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { VscCheck, VscChevronLeft, VscChevronRight } from "react-icons/vsc";
import { api } from "./api/client";
import { authApi } from "./api/auth";

const PAGE_SIZE = 50;

function AdminUsersPage({ currentUser, onCurrentUserUpdate }) {
  const navigate = useNavigate();
  const { userId: userIdParam } = useParams();
  const hasUserIdParam = userIdParam !== undefined;
  const editingUserId = hasUserIdParam ? Number(userIdParam) : null;
  const permissions = useMemo(
    () => new Set(currentUser?.platform_permissions || []),
    [currentUser],
  );
  const canReadUsers = permissions.has("user.read");
  const canActivateUsers = permissions.has("user.activate");
  const canManageGroups =
    permissions.has("user_group.read") &&
    permissions.has("user_group_members.read") &&
    permissions.has("user_group_members.write");

  const [users, setUsers] = useState([]);
  const [offset, setOffset] = useState(0);
  const [hasNextPage, setHasNextPage] = useState(false);
  const [loadingUsers, setLoadingUsers] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [initialUsersLoadFailed, setInitialUsersLoadFailed] = useState(false);
  const [error, setError] = useState("");
  const [status, setStatus] = useState("");
  const [activatingUserId, setActivatingUserId] = useState(null);
  const activatedUserIds = useRef(new Set());

  const [targetUser, setTargetUser] = useState(null);
  const [groups, setGroups] = useState([]);
  const [selectedGroupIds, setSelectedGroupIds] = useState([]);
  const [initialGroupIds, setInitialGroupIds] = useState([]);
  const [availableSelection, setAvailableSelection] = useState([]);
  const [assignedSelection, setAssignedSelection] = useState([]);
  const [loadingWizard, setLoadingWizard] = useState(false);
  const [savingGroups, setSavingGroups] = useState(false);
  const [wizardError, setWizardError] = useState("");
  const [wizardStatus, setWizardStatus] = useState("");

  const loadUsers = useCallback(async (nextOffset, append) => {
    if (!append) {
      setLoadingUsers(true);
    } else {
      setLoadingMore(true);
    }
    setError("");
    try {
      const result = await api.post(
        "/users/query",
        { queries: [{}], offset: nextOffset, limit: PAGE_SIZE },
      );
      const currentPage = result.map((user) =>
        activatedUserIds.current.has(user.id) ? { ...user, active: true } : user,
      );
      setUsers((current) => (append ? [...current, ...currentPage] : currentPage));
      setOffset(nextOffset);
      setHasNextPage(result.length === PAGE_SIZE);
      if (nextOffset === 0) {
        setInitialUsersLoadFailed(false);
      }
    } catch (requestError) {
      setError(requestError.message || "Unable to load platform users.");
      if (nextOffset === 0) {
        setInitialUsersLoadFailed(true);
      }
    } finally {
      setLoadingUsers(false);
      setLoadingMore(false);
    }
  }, []);

  useEffect(() => {
    if (canReadUsers && !hasUserIdParam) {
      loadUsers(0, false);
    }
  }, [canReadUsers, hasUserIdParam, loadUsers]);

  const loadWizard = useCallback(async (userId) => {
    setLoadingWizard(true);
    setWizardError("");
    try {
      const [usersResult, groupsResult, memberships] = await Promise.all([
        api.post("/users/query", {
          queries: [{ id: userId }],
          offset: 0,
          limit: 1,
        }),
        api.post("/groups/query", { queries: [{}], offset: 0, limit: 500 }),
        api.post("/group-memberships/query", {
          queries: [{ user_id: [userId] }],
          offset: 0,
          limit: 500,
        }),
      ]);
      if (usersResult.length === 0) {
        throw new Error("The selected user was not found.");
      }
      setTargetUser(usersResult[0]);
      setGroups(groupsResult);
      const membershipGroupIds = memberships.map(
        (membership) => membership.group_id,
      );
      setSelectedGroupIds(membershipGroupIds);
      setInitialGroupIds(membershipGroupIds);
    } catch (requestError) {
      setWizardError(requestError.message || "Unable to load group assignments.");
    } finally {
      setLoadingWizard(false);
    }
  }, []);

  useEffect(() => {
    if (hasUserIdParam && canReadUsers && canManageGroups) {
      if (!Number.isInteger(editingUserId) || editingUserId <= 0) {
        setWizardError("The selected user is invalid.");
        return;
      }
      loadWizard(editingUserId);
    }
  }, [canManageGroups, canReadUsers, editingUserId, hasUserIdParam, loadWizard]);

  const selectedIds = new Set(selectedGroupIds);
  const availableGroups = groups.filter((group) => !selectedIds.has(group.id));
  const selectedGroups = groups.filter((group) => selectedIds.has(group.id));

  const addGroups = (ids) => {
    const idSet = new Set(ids.map(Number));
    setSelectedGroupIds((current) => [
      ...new Set([
        ...current,
        ...availableGroups.filter((group) => idSet.has(group.id)).map((group) => group.id),
      ]),
    ]);
    setAvailableSelection([]);
  };

  const removeGroups = (ids) => {
    const idSet = new Set(ids.map(Number));
    setSelectedGroupIds((current) => current.filter((id) => !idSet.has(id)));
    setAssignedSelection([]);
  };

  const saveGroups = async (event) => {
    event.preventDefault();
    if (!targetUser || savingGroups) {
      return;
    }
    const newlyGrantedSuper = selectedGroups.some(
      (group) => group.name === "super" && !initialGroupIds.includes(group.id),
    );
    const removingSuper = groups.some(
      (group) =>
        group.name === "super" &&
        initialGroupIds.includes(group.id) &&
        !selectedGroupIds.includes(group.id),
    );
    if (
      newlyGrantedSuper &&
      !window.confirm(
        "The super group grants every platform permission. Assign it to this user?",
      )
    ) {
      return;
    }
    if (
      removingSuper &&
      !window.confirm(
        "Remove the super group and all platform permissions it provides from this user?",
      )
    ) {
      return;
    }
    setSavingGroups(true);
    setWizardError("");
    setWizardStatus("");
    const submittedGroupIds = [...selectedGroupIds];
    try {
      await api.put("/group-memberships", {
        user_id: targetUser.id,
        group_ids: submittedGroupIds,
      });
      setInitialGroupIds(submittedGroupIds);
      setWizardStatus("Platform groups saved.");
      try {
        const refreshedUser = await authApi.current();
        onCurrentUserUpdate(refreshedUser);
      } catch (refreshError) {
        setWizardStatus(
          `Platform groups saved, but current permissions could not be refreshed: ${
            refreshError.message || "reload the page to retry"
          }`,
        );
      }
    } catch (requestError) {
      setWizardError(requestError.message || "Unable to save platform groups.");
    } finally {
      setSavingGroups(false);
    }
  };

  const activateUser = async (user) => {
    if (activatingUserId !== null) {
      return;
    }
    setActivatingUserId(user.id);
    setStatus("");
    setError("");
    try {
      await api.post("/admin/activate", { email: user.email });
      activatedUserIds.current.add(user.id);
      setUsers((current) =>
        current.map((item) =>
          item.id === user.id ? { ...item, active: true } : item,
        ),
      );
      setStatus(`${user.first_name} ${user.last_name} was activated.`);
    } catch (requestError) {
      setError(requestError.message || "Unable to activate the account.");
    } finally {
      setActivatingUserId(null);
    }
  };

  if (!canReadUsers) {
    return (
      <main className="project-form-page admin-page">
        <p className="table-message error-message" role="alert">
          You do not have permission to view platform users.
        </p>
      </main>
    );
  }

  if (hasUserIdParam) {
    if (!canManageGroups) {
      return (
        <main className="project-form-page admin-page">
          <p className="table-message error-message" role="alert">
            You do not have permission to manage platform groups.
          </p>
        </main>
      );
    }

    return (
      <main className="project-form-page admin-page">
        <button
          className="project-form-back"
          type="button"
          onClick={() => navigate("/admin/users")}
        >
          &lt; Back to users
        </button>
        <div className="project-form-heading">
          <p className="eyebrow">PLATFORM / ADMIN / USERS / GROUPS</p>
          <h2>{targetUser ? `${targetUser.first_name} ${targetUser.last_name}` : "GROUP ASSIGNMENT"}</h2>
          <p>{targetUser?.email || "Edit the selected user's platform groups."}</p>
        </div>

        {loadingWizard && <p className="table-message">LOADING GROUPS...</p>}
        {wizardError && (
          <p className="table-message error-message" role="alert">
            {wizardError}
          </p>
        )}
        {!loadingWizard && targetUser && (
          <form className="admin-groups-form" onSubmit={saveGroups}>
            <p className="admin-security-note">
              Platform groups grant global API permissions. They do not grant
              project membership. Group permissions are managed in code.
            </p>
            <div className="member-role-transfer">
              <div className="member-role-list">
                <select
                  multiple
                  size="10"
                  aria-label="Available platform groups"
                  value={availableSelection}
                  onChange={(event) =>
                    setAvailableSelection(
                      [...event.target.selectedOptions].map((option) => option.value),
                    )
                  }
                >
                  {availableGroups.map((group) => (
                    <option key={group.id} value={group.id}>
                      {group.name}
                    </option>
                  ))}
                </select>
                <span className="member-role-list-label">AVAILABLE GROUPS</span>
              </div>
              <div className="member-role-transfer-buttons" aria-label="Move groups">
                <button
                  type="button"
                  aria-label="Add selected groups"
                  onClick={() => addGroups(availableSelection)}
                  disabled={savingGroups || availableSelection.length === 0}
                >
                  &gt;
                </button>
                <button
                  type="button"
                  aria-label="Add all groups"
                  onClick={() => addGroups(availableGroups.map((group) => group.id))}
                  disabled={savingGroups || availableGroups.length === 0}
                >
                  &gt;&gt;
                </button>
                <button
                  type="button"
                  aria-label="Remove selected groups"
                  onClick={() => removeGroups(assignedSelection)}
                  disabled={savingGroups || assignedSelection.length === 0}
                >
                  &lt;
                </button>
                <button
                  type="button"
                  aria-label="Remove all groups"
                  onClick={() => removeGroups(selectedGroupIds)}
                  disabled={savingGroups || selectedGroupIds.length === 0}
                >
                  &lt;&lt;
                </button>
              </div>
              <div className="member-role-list">
                <select
                  multiple
                  size="10"
                  aria-label="Assigned platform groups"
                  value={assignedSelection}
                  onChange={(event) =>
                    setAssignedSelection(
                      [...event.target.selectedOptions].map((option) => option.value),
                    )
                  }
                >
                  {selectedGroups.map((group) => (
                    <option key={group.id} value={group.id}>
                      {group.name}
                    </option>
                  ))}
                </select>
                <span className="member-role-list-label">ASSIGNED GROUPS</span>
              </div>
            </div>

            <section className="admin-group-permissions" aria-label="Group permissions">
              <h3>GROUP PERMISSIONS</h3>
              {groups.map((group) => (
                <details key={group.id}>
                  <summary>
                    {group.name}
                    {group.name === "super" ? " — all platform permissions" : ""}
                  </summary>
                  {group.permissions.length === 0 ? (
                    <p>No platform permissions assigned.</p>
                  ) : (
                    <ul>
                      {group.permissions.map((permission) => (
                        <li key={permission.code}>
                          <code>{permission.code}</code> — {permission.description}
                        </li>
                      ))}
                    </ul>
                  )}
                </details>
              ))}
            </section>

            {wizardStatus && (
              <p className="table-message" role="status">{wizardStatus}</p>
            )}
            <div className="project-form-actions">
              <button
                className="technical-button technical-button-secondary"
                type="button"
                onClick={() => navigate("/admin/users")}
                disabled={savingGroups}
              >
                CANCEL
              </button>
              <button className="technical-button" type="submit" disabled={savingGroups}>
                {savingGroups ? "SAVING..." : "SAVE GROUPS"}
              </button>
            </div>
          </form>
        )}
      </main>
    );
  }

  return (
    <main className="project-form-page admin-page">
      <button
        className="project-form-back"
        type="button"
        onClick={() => navigate("/admin")}
      >
        &lt; Back to admin
      </button>
      <div className="project-form-heading">
        <p className="eyebrow">PLATFORM / ADMIN</p>
        <h2>USERS</h2>
        <p>Activate accounts and manage platform group membership.</p>
      </div>
      {error && <p className="table-message error-message" role="alert">{error}</p>}
      {status && <p className="table-message" role="status">{status}</p>}
      {loadingUsers ? (
        <p className="table-message">LOADING USERS...</p>
      ) : initialUsersLoadFailed && offset === 0 ? (
        <div className="admin-pagination">
          <span>Unable to load users.</span>
          <button
            className="technical-button technical-button-secondary"
            type="button"
            onClick={() => loadUsers(0, false)}
          >
            RETRY
          </button>
        </div>
      ) : users.length === 0 ? (
        offset === 0 ? (
          <p className="table-message">NO USERS FOUND</p>
        ) : (
          <div className="admin-pagination">
            <button
              className="technical-button technical-button-secondary"
              type="button"
              onClick={() => loadUsers(Math.max(0, offset - PAGE_SIZE), false)}
            >
              <VscChevronLeft aria-hidden="true" /> PREVIOUS
            </button>
            <span>No users on this page.</span>
            <span />
          </div>
        )
      ) : (
        <>
          <div className="runs-table-wrap">
            <table className="runs-table">
              <thead>
                <tr>
                  <th scope="col">NAME</th>
                  <th scope="col">EMAIL</th>
                  <th scope="col">STATUS</th>
                  <th scope="col">ACTIONS</th>
                </tr>
              </thead>
              <tbody>
                {users.map((user) => (
                  <tr key={user.id}>
                    <td>
                      {canManageGroups ? (
                        <button
                          className="admin-user-link"
                          type="button"
                          onClick={() => navigate(`/admin/users/${user.id}/groups`)}
                        >
                          {user.first_name} {user.last_name}
                        </button>
                      ) : (
                        `${user.first_name} ${user.last_name}`
                      )}
                    </td>
                    <td>{user.email}</td>
                    <td>{user.active ? "ACTIVE" : "INACTIVE"}</td>
                    <td className="admin-user-actions">
                      {canActivateUsers && !user.active && (
                        <button
                          className="admin-icon-button"
                          type="button"
                          aria-label={`Activate ${user.email}`}
                          title="Activate account"
                          disabled={activatingUserId === user.id}
                          onClick={() => activateUser(user)}
                        >
                          <VscCheck aria-hidden="true" />
                        </button>
                      )}
                      {canManageGroups && (
                        <button
                          className="technical-button technical-button-secondary"
                          type="button"
                          onClick={() => navigate(`/admin/users/${user.id}/groups`)}
                        >
                          GROUPS
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="admin-pagination">
            <button
              className="technical-button technical-button-secondary"
              type="button"
              disabled={offset === 0 || loadingMore || activatingUserId !== null}
              onClick={() => loadUsers(Math.max(0, offset - PAGE_SIZE), false)}
            >
              <VscChevronLeft aria-hidden="true" /> PREVIOUS
            </button>
            <span>Showing {offset + 1}–{offset + users.length}</span>
            <button
              className="technical-button technical-button-secondary"
              type="button"
              disabled={!hasNextPage || loadingMore || activatingUserId !== null}
              onClick={() => loadUsers(offset + PAGE_SIZE, false)}
            >
              NEXT <VscChevronRight aria-hidden="true" />
            </button>
          </div>
        </>
      )}
    </main>
  );
}

export default AdminUsersPage;
