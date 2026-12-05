import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api } from "./api/client";
import { useClickOutside } from "./useClickOutside";
import { VscAdd } from "react-icons/vsc";

const PAGE_SIZE = 50;

function uniqueRoles(roles) {
  return [...new Map(roles.map((role) => [role.id, role])).values()];
}

function ProjectMembersPage() {
  const navigate = useNavigate();
  const { projectId: projectIdParam } = useParams();
  const projectId = Number(projectIdParam);
  const [project, setProject] = useState(null);
  const [members, setMembers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [status, setStatus] = useState("");

  const [mode, setMode] = useState("");
  const [selectedUser, setSelectedUser] = useState(null);
  const [emailInput, setEmailInput] = useState("");
  const [userMatches, setUserMatches] = useState([]);
  const [userOffset, setUserOffset] = useState(0);
  const [hasMoreUsers, setHasMoreUsers] = useState(false);
  const [searchingUsers, setSearchingUsers] = useState(false);
  const [loadingMoreUsers, setLoadingMoreUsers] = useState(false);
  const [usersError, setUsersError] = useState("");

  const [roleChoices, setRoleChoices] = useState([]);
  const [selectedRoles, setSelectedRoles] = useState([]);
  const [rolesOffset, setRolesOffset] = useState(0);
  const [hasMoreRoles, setHasMoreRoles] = useState(false);
  const [loadingRoles, setLoadingRoles] = useState(false);
  const [rolesError, setRolesError] = useState("");
  const [availableRoleSelection, setAvailableRoleSelection] = useState([]);
  const [selectedRoleSelection, setSelectedRoleSelection] = useState([]);
  const [saving, setSaving] = useState(false);
  const searchRequestId = useRef(0);
  const userPickerRef = useRef(null);
  const closeUserSuggestions = useCallback(() => setUserMatches([]), []);
  useClickOutside(userPickerRef, userMatches.length > 0, closeUserSuggestions);

  const loadMembers = useCallback(async () => {
    const result = await api.post("/project-memberships/query", {
      queries: [{ project_id: [projectId] }],
      offset: 0,
      limit: 500,
    });
    setMembers(result);
  }, [projectId]);

  useEffect(() => {
    let active = true;

    if (!Number.isInteger(projectId) || projectId <= 0) {
      setError("The selected project is invalid.");
      setLoading(false);
      return () => {
        active = false;
      };
    }

    Promise.all([
      api.post("/projects/query", {
        queries: [{ id: projectId }],
        offset: 0,
        limit: 1,
      }),
      api.post("/project-memberships/query", {
        queries: [{ project_id: [projectId] }],
        offset: 0,
        limit: 500,
      }),
    ])
      .then(([projects, projectMembers]) => {
        if (!active) {
          return;
        }
        if (projects.length === 0) {
          setError("The selected project is unavailable.");
          return;
        }
        setProject(projects[0]);
        setMembers(projectMembers);
      })
      .catch((requestError) => {
        if (active) {
          setError(requestError.message || "Unable to load project members.");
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
  }, [projectId]);

  const groupedMembers = useMemo(() => {
    const byUser = new Map();
    for (const member of members) {
      let grouped = byUser.get(member.user_id);
      if (!grouped) {
        grouped = {
          user_id: member.user_id,
          first_name: member.user_first_name,
          last_name: member.user_last_name,
          email: member.user_email,
          roles: [],
        };
        byUser.set(member.user_id, grouped);
      }
      grouped.roles.push({ id: member.role_id, name: member.role_name });
    }
    return [...byUser.values()].map((member) => ({
      ...member,
      roles: uniqueRoles(member.roles),
    }));
  }, [members]);

  const assignedUserIds = useMemo(
    () => new Set(groupedMembers.map((member) => member.user_id)),
    [groupedMembers],
  );

  useEffect(() => {
    setLoadingMoreUsers(false);
    searchRequestId.current += 1;
    setUserOffset(0);
    if (mode !== "add" || selectedUser || !emailInput.trim()) {
      setUserMatches([]);
      setHasMoreUsers(false);
      setUsersError("");
      return undefined;
    }

    const requestId = ++searchRequestId.current;
    const timer = window.setTimeout(async () => {
      setSearchingUsers(true);
      setUsersError("");
      try {
        const result = await api.get(
          `/users/search?email_prefix=${encodeURIComponent(
            emailInput.trim(),
          )}&offset=0&limit=${PAGE_SIZE}`,
        );
        if (requestId === searchRequestId.current) {
          setUserMatches(result.filter((user) => !assignedUserIds.has(user.id)));
          setUserOffset(result.length);
          setHasMoreUsers(result.length === PAGE_SIZE);
        }
      } catch (requestError) {
        if (requestId === searchRequestId.current) {
          setUsersError(requestError.message || "Unable to search users.");
        }
      } finally {
        if (requestId === searchRequestId.current) {
          setSearchingUsers(false);
        }
      }
    }, 250);

    return () => {
      window.clearTimeout(timer);
      if (searchRequestId.current === requestId) {
        searchRequestId.current += 1;
      }
    };
  }, [assignedUserIds, emailInput, mode, selectedUser]);

  const loadMoreUsers = async () => {
    if (loadingMoreUsers || !hasMoreUsers) {
      return;
    }
    const requestId = ++searchRequestId.current;
    setLoadingMoreUsers(true);
    setUsersError("");
    try {
      const result = await api.get(
        `/users/search?email_prefix=${encodeURIComponent(
          emailInput.trim(),
        )}&offset=${userOffset}&limit=${PAGE_SIZE}`,
      );
      if (requestId === searchRequestId.current) {
        setUserMatches((current) => [
          ...current,
          ...result.filter((user) => !assignedUserIds.has(user.id)),
        ]);
        setUserOffset((current) => current + result.length);
        setHasMoreUsers(result.length === PAGE_SIZE);
      }
    } catch (requestError) {
      if (requestId === searchRequestId.current) {
        setUsersError(requestError.message || "Unable to load more users.");
      }
    } finally {
      if (requestId === searchRequestId.current) {
        setLoadingMoreUsers(false);
      }
    }
  };

  const loadRolePage = async (offset, append) => {
    setLoadingRoles(true);
    setRolesError("");
    try {
      const result = await api.post("/project-roles/query", {
        queries: [{}],
        offset,
        limit: PAGE_SIZE,
      });
      setRoleChoices((current) =>
        uniqueRoles(append ? [...current, ...result] : result),
      );
      setRolesOffset(offset + result.length);
      setHasMoreRoles(result.length === PAGE_SIZE);
    } catch (requestError) {
      setRolesError(requestError.message || "Unable to load project roles.");
    } finally {
      setLoadingRoles(false);
    }
  };

  const openAddMember = async () => {
    if (saving) {
      return;
    }
    setMode("add");
    setSelectedUser(null);
    setEmailInput("");
    setUserMatches([]);
    setUsersError("");
    setSelectedRoles([]);
    setRoleChoices([]);
    setRolesOffset(0);
    setHasMoreRoles(false);
    setAvailableRoleSelection([]);
    setSelectedRoleSelection([]);
    setStatus("");
    await loadRolePage(0, false);
  };

  const openEditRoles = async (member) => {
    if (saving) {
      return;
    }
    setMode("edit");
    setSelectedUser({
      id: member.user_id,
      first_name: member.first_name,
      last_name: member.last_name,
      email: member.email,
    });
    setEmailInput("");
    setUserMatches([]);
    setUsersError("");
    setSelectedRoles(member.roles);
    setRoleChoices(member.roles);
    setRolesOffset(0);
    setHasMoreRoles(false);
    setAvailableRoleSelection([]);
    setSelectedRoleSelection([]);
    setStatus("");
    await loadRolePage(0, false);
  };

  const closeEditor = (force = false) => {
    if (saving && !force) {
      return;
    }
    setMode("");
    setSelectedUser(null);
    setEmailInput("");
    setUserMatches([]);
    setSelectedRoles([]);
    setRoleChoices([]);
    setRolesError("");
    setUsersError("");
    setAvailableRoleSelection([]);
    setSelectedRoleSelection([]);
  };

  const allKnownRoles = uniqueRoles([...roleChoices, ...selectedRoles]);
  const selectedRoleIds = new Set(selectedRoles.map((role) => role.id));
  const availableRoles = allKnownRoles.filter(
    (role) => !selectedRoleIds.has(role.id),
  );

  const addSelectedRoles = (roleIds) => {
    const ids = new Set(roleIds.map(Number));
    setSelectedRoles((current) =>
      uniqueRoles([
        ...current,
        ...availableRoles.filter((role) => ids.has(role.id)),
      ]),
    );
    setAvailableRoleSelection([]);
  };

  const removeSelectedRoles = (roleIds) => {
    const ids = new Set(roleIds.map(Number));
    setSelectedRoles((current) => current.filter((role) => !ids.has(role.id)));
    setSelectedRoleSelection([]);
  };

  const handleSave = async (event) => {
    event.preventDefault();
    if (!selectedUser || saving) {
      return;
    }
    setSaving(true);
    setStatus("");

    try {
      if (mode === "add") {
        const result = await api.post(
          "/project-memberships",
          selectedRoles.map((role) => ({
            project_id: projectId,
            user_id: selectedUser.id,
            role_id: role.id,
          })),
        );
        if (!Array.isArray(result)) {
          throw new Error("Member assignment returned an invalid response.");
        }
      } else {
        const result = await api.put("/project-memberships/roles", {
          project_id: projectId,
          user_id: selectedUser.id,
          role_ids: selectedRoles.map((role) => role.id),
        });
        if (!Array.isArray(result)) {
          throw new Error("Role update returned an invalid response.");
        }
      }

      const successMessage =
        mode === "add" ? "Project member added." : "Member roles saved.";
      closeEditor(true);
      try {
        await loadMembers();
        setStatus(successMessage);
      } catch (requestError) {
        setStatus(
          `${successMessage} The roster could not be refreshed: ${requestError.message}`,
        );
      }
    } catch (requestError) {
      setStatus(requestError.message || "Unable to save project member roles.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <main className="project-form-page project-members-page">
      <button
        className="project-form-back"
        type="button"
        onClick={() => navigate("/dashboard")}
      >
        &lt; Back
      </button>
      <div className="project-form-heading">
        <p className="eyebrow">PROJECTS / MEMBERS</p>
        <h2>{project ? project.name : "PROJECT MEMBERS"}</h2>
        <p>
          {project
            ? `Manage members for ${project.client_name}.`
            : "View and add project members."}
        </p>
      </div>

      {loading && <p className="table-message">LOADING PROJECT MEMBERS...</p>}
      {error && (
        <p className="table-message error-message" role="alert">
          {error}
        </p>
      )}
      {!loading && !error && project && (
        <>
          <div className="project-members-toolbar">
            <h3>MEMBERS</h3>
            <button
              className="technical-button"
              type="button"
              onClick={openAddMember}
              disabled={saving}
            >
              <VscAdd aria-hidden="true" /> ADD MEMBER
            </button>
          </div>

          {mode && (
            <form className="project-form member-add-form" onSubmit={handleSave}>
              <label htmlFor={selectedUser ? "memberSelectedUser" : "memberEmail"}>
                USER
              </label>
              {selectedUser ? (
                mode === "edit" ? (
                  <input
                    id="memberSelectedUser"
                    type="text"
                    value={`${selectedUser.first_name} ${selectedUser.last_name}`}
                    disabled
                    aria-label="Selected project member"
                  />
                ) : (
                  <div className="member-user-selected">
                    <span>
                      {selectedUser.first_name} {selectedUser.last_name}
                      <small>{selectedUser.email}</small>
                    </span>
                    <button
                      className="member-clear-user"
                      type="button"
                      disabled={saving}
                      onClick={() => {
                        setSelectedUser(null);
                        setEmailInput("");
                      }}
                    >
                      CHANGE
                    </button>
                  </div>
                )
              ) : (
                <>
                  <div className="member-user-picker" ref={userPickerRef}>
                    <input
                      id="memberEmail"
                      type="text"
                      role="combobox"
                      aria-label="Search users by email"
                      aria-autocomplete="list"
                      aria-controls="member-user-matches"
                      aria-expanded={Boolean(userMatches.length)}
                      autoComplete="off"
                      value={emailInput}
                      onChange={(event) => setEmailInput(event.target.value)}
                      disabled={saving}
                      placeholder="Type an email prefix"
                    />
                    {searchingUsers && (
                      <p className="project-form-status">Searching accounts...</p>
                    )}
                    <div
                      id="member-user-matches"
                      className="member-user-suggestions"
                      role="listbox"
                      hidden={userMatches.length === 0 && !hasMoreUsers}
                    >
                      {userMatches.map((user) => (
                        <button
                          key={user.id}
                          type="button"
                          role="option"
                          aria-selected="false"
                          disabled={saving}
                          onClick={() => {
                            setSelectedUser(user);
                            setEmailInput("");
                            setUserMatches([]);
                          }}
                        >
                          <span>{user.email}</span>
                          <small>
                            {user.first_name} {user.last_name}
                          </small>
                        </button>
                      ))}
                      {hasMoreUsers && (
                        <button
                          className="member-load-more"
                          type="button"
                          onClick={loadMoreUsers}
                          disabled={saving || loadingMoreUsers}
                        >
                          {loadingMoreUsers ? "LOADING..." : "LOAD MORE"}
                        </button>
                      )}
                    </div>
                    {usersError && (
                      <p className="project-form-status error-message" role="alert">
                        {usersError}
                      </p>
                    )}
                    {!searchingUsers &&
                      emailInput.trim() &&
                      userMatches.length === 0 &&
                      !hasMoreUsers &&
                      !usersError && (
                        <p className="project-form-status">No matching users.</p>
                      )}
                  </div>
                </>
              )}

              <label>AVAILABLE ROLES</label>
              <div className="member-role-transfer">
                <div className="member-role-list">
                  <select
                    multiple
                    size="8"
                    aria-label="Available roles"
                    value={availableRoleSelection}
                    onChange={(event) =>
                      setAvailableRoleSelection(
                        [...event.target.selectedOptions].map(
                          (option) => option.value,
                        ),
                      )
                    }
                    disabled={saving || loadingRoles}
                  >
                    {availableRoles.map((role) => (
                      <option key={role.id} value={role.id}>
                        {role.name}
                      </option>
                    ))}
                  </select>
                  {hasMoreRoles && (
                    <button
                      className="member-load-more"
                      type="button"
                      onClick={() => loadRolePage(rolesOffset, true)}
                      disabled={saving || loadingRoles}
                    >
                      {loadingRoles ? "LOADING..." : "LOAD MORE"}
                    </button>
                  )}
                </div>
                <div className="member-role-transfer-buttons" aria-label="Move roles">
                  <button
                    type="button"
                    aria-label="Add selected roles"
                    onClick={() => addSelectedRoles(availableRoleSelection)}
                    disabled={saving || availableRoleSelection.length === 0}
                  >
                    &gt;
                  </button>
                  <button
                    type="button"
                    aria-label="Add all roles"
                    onClick={() =>
                      addSelectedRoles(availableRoles.map((role) => role.id))
                    }
                    disabled={saving || availableRoles.length === 0}
                  >
                    &gt;&gt;
                  </button>
                  <button
                    type="button"
                    aria-label="Remove selected roles"
                    onClick={() => removeSelectedRoles(selectedRoleSelection)}
                    disabled={saving || selectedRoleSelection.length === 0}
                  >
                    &lt;
                  </button>
                  <button
                    type="button"
                    aria-label="Remove all roles"
                    onClick={() =>
                      removeSelectedRoles(selectedRoles.map((role) => role.id))
                    }
                    disabled={saving || selectedRoles.length === 0}
                  >
                    &lt;&lt;
                  </button>
                </div>
                <div className="member-role-list">
                  <select
                    multiple
                    size="8"
                    aria-label="Selected roles"
                    value={selectedRoleSelection}
                    onChange={(event) =>
                      setSelectedRoleSelection(
                        [...event.target.selectedOptions].map(
                          (option) => option.value,
                        ),
                      )
                    }
                    disabled={saving}
                  >
                    {selectedRoles.map((role) => (
                      <option key={role.id} value={role.id}>
                        {role.name}
                      </option>
                    ))}
                  </select>
                  <span className="member-role-list-label">SELECTED ROLES</span>
                </div>
              </div>
              {loadingRoles && (
                <p className="project-form-status">Loading project roles...</p>
              )}
              {rolesError && (
                <div className="project-form-status error-message" role="alert">
                  <span>{rolesError}</span>
                  <button
                    className="member-inline-retry"
                    type="button"
                    onClick={() =>
                      loadRolePage(rolesOffset, rolesOffset > 0)
                    }
                    disabled={saving || loadingRoles}
                  >
                    RETRY
                  </button>
                </div>
              )}

              <div className="project-form-actions">
                <button
                  className="technical-button technical-button-secondary"
                  type="button"
                  onClick={closeEditor}
                  disabled={saving}
                >
                  CANCEL
                </button>
                <button
                  className="technical-button"
                  type="submit"
                  disabled={
                    saving ||
                    !selectedUser ||
                    loadingRoles ||
                    Boolean(rolesError) ||
                    (mode === "add" && selectedRoles.length === 0)
                  }
                >
                  {saving
                    ? "SAVING..."
                    : mode === "add"
                      ? "ADD MEMBER"
                      : "SAVE"}
                </button>
              </div>
            </form>
          )}

          {status && (
            <p className="table-message" role="status">
              {status}
            </p>
          )}
          {groupedMembers.length === 0 ? (
            <p className="table-message">NO MEMBERS FOUND</p>
          ) : (
            <div className="runs-table-wrap">
              <table className="runs-table">
                <thead>
                  <tr>
                    <th scope="col">NAME</th>
                    <th scope="col">EMAIL</th>
                    <th scope="col">ROLES</th>
                  </tr>
                </thead>
                <tbody>
                  {groupedMembers.map((member) => (
                    <tr key={member.user_id}>
                      <td>
                        {member.first_name} {member.last_name}
                      </td>
                      <td>{member.email}</td>
                      <td>
                        <div className="member-role-cell">
                          <span>
                            {member.roles.map((role) => role.name).join(", ")}
                          </span>
                          <button
                            className="member-add-role"
                            type="button"
                            aria-label={`Add or edit roles for ${member.first_name} ${member.last_name}`}
                            title="Add or edit roles"
                            onClick={() => openEditRoles(member)}
                            disabled={saving}
                          >
                            +
                          </button>
                        </div>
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

export default ProjectMembersPage;
