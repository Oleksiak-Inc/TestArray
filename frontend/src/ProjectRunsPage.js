import { useCallback, useEffect, useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import {
  VscDebugStart,
  VscDebugStop,
  VscAdd,
  VscEdit,
  VscEye,
} from "react-icons/vsc";
import { api } from "./api/client";

const PAGE_SIZE = 500;

function isActiveRun(run, now) {
  if (!run.started_at || run.done_at) {
    return false;
  }
  const startedAt = new Date(run.started_at).getTime();
  return Number.isFinite(startedAt) && startedAt <= now;
}

function ProjectRunsPage() {
  const navigate = useNavigate();
  const { projectId: projectIdParam } = useParams();
  const projectId = Number(projectIdParam);
  const [project, setProject] = useState(null);
  const [runs, setRuns] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [actionError, setActionError] = useState("");
  const [pendingRunIds, setPendingRunIds] = useState(() => new Set());
  const [now, setNow] = useState(Date.now());

  const loadRuns = useCallback(async () => {
    const allRuns = [];
    for (let offset = 0; ; offset += PAGE_SIZE) {
      const page = await api.post('/runs/query', {
        queries: [{ project_id: [projectId] }],
        offset,
        limit: PAGE_SIZE,
      });
      allRuns.push(...page);
      if (page.length < PAGE_SIZE) {
        return allRuns;
      }
    }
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
      api.post('/projects/query', {
        queries: [{ id: projectId }],
        offset: 0,
        limit: 1,
      }),
      loadRuns(),
    ])
      .then(([projects, projectRuns]) => {
        if (!active) {
          return;
        }
        if (projects.length === 0) {
          setError("The selected project is unavailable.");
          return;
        }
        setProject(projects[0]);
        setRuns(projectRuns);
        setNow(Date.now());
      })
      .catch((requestError) => {
        if (active) {
          setError(requestError.message || "Unable to load project runs.");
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
  }, [loadRuns, projectId]);

  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 60_000);
    return () => window.clearInterval(timer);
  }, []);

  const orderedRuns = useMemo(
    () =>
      [...runs].sort((left, right) => {
        const leftCreated = left.created_at
          ? new Date(left.created_at).getTime()
          : 0;
        const rightCreated = right.created_at
          ? new Date(right.created_at).getTime()
          : 0;
        if (leftCreated !== rightCreated) {
          return rightCreated - leftCreated;
        }
        return Number(isActiveRun(right, now)) - Number(isActiveRun(left, now));
      }),
    [now, runs],
  );

  const handleRunAction = async (run) => {
    if (pendingRunIds.has(run.id)) {
      return;
    }
    setPendingRunIds((current) => new Set(current).add(run.id));
    setActionError("");
    try {
      if (run.started_at) {
        const result = await api.post(`/runs/${run.id}/done`, {});
        if (!Array.isArray(result) || result.length === 0) {
          throw new Error("Run completion returned an invalid response.");
        }
        setRuns((currentRuns) =>
          currentRuns.map((currentRun) =>
            currentRun.id === run.id
              ? { ...currentRun, done_at: result[0].done_at }
              : currentRun,
          ),
        );
      } else {
        const result = await api.post(`/runs/${run.id}/start`, {});
        if (!Array.isArray(result) || result.length === 0) {
          throw new Error("Run start returned an invalid response.");
        }
        setRuns((currentRuns) =>
          currentRuns.map((currentRun) =>
            currentRun.id === run.id ? result[0] : currentRun,
          ),
        );
        setNow(Date.now());
      }
    } catch (requestError) {
      setActionError(requestError.message || "Unable to update run status.");
    } finally {
      setPendingRunIds((current) => {
        const next = new Set(current);
        next.delete(run.id);
        return next;
      });
    }
  };

  return (
    <main className="dashboard-container project-runs-page">
      <div className="dashboard-heading">
        <div>
          <p className="eyebrow">PROJECTS / RUNS</p>
          <h2>{project?.name || "PROJECT"}</h2>
          {project && <p className="project-runs-client">{project.client_name}</p>}
        </div>
        <button
          className="technical-button"
          type="button"
          onClick={() => navigate(`/projects/${projectId}/runs/new`)}
        >
          <VscAdd aria-hidden="true" /> CREATE
        </button>
      </div>

      <section className="active-runs-section" aria-labelledby="project-runs-title">
        <div className="section-heading">
          <div>
            <p className="eyebrow">PROJECT WORK</p>
            <h2 id="project-runs-title">RUNS</h2>
          </div>
          <span className="count-scope">
            {loading ? "LOADING" : `${orderedRuns.length} RUNS`}
          </span>
        </div>

        {loading && <p className="table-message">LOADING RUNS...</p>}
        {error && (
          <p className="table-message error-message" role="alert">
            UNABLE TO LOAD PROJECT RUNS: {error}
          </p>
        )}
        {actionError && (
          <p className="table-message error-message" role="alert">
            {actionError}
          </p>
        )}
        {!loading && !error && orderedRuns.length === 0 && (
          <p className="table-message">NO RUNS AVAILABLE FOR THIS PROJECT</p>
        )}
        {!loading && !error && orderedRuns.length > 0 && (
          <div className="runs-table-wrap">
            <table className="runs-table project-runs-table">
              <thead>
                <tr>
                  <th scope="col">STATUS</th>
                  <th scope="col">RUN</th>
                  <th scope="col">CREATED</th>
                  <th scope="col">STARTED</th>
                  <th scope="col">ACTIONS</th>
                </tr>
              </thead>
              <tbody>
                {orderedRuns.map((run) => {
                  const active = isActiveRun(run, now);
                  const started = Boolean(run.started_at);
                  const done = Boolean(run.done_at);
                  const status = done ? "done" : active ? "active" : "not-started";
                  return (
                    <tr key={run.id}>
                      <td>
                        <span
                          className={`run-status-indicator run-status-${status}`}
                          role="img"
                          aria-label={
                            done ? "Done" : active ? "Active" : "Not started"
                          }
                        />
                      </td>
                      <td>
                        <button
                          className="project-run-name-link"
                          type="button"
                          aria-label={`View run ${run.name}`}
                          title="View run"
                          onClick={() => navigate(`/runs/${run.id}`)}
                        >
                          <span>{run.name}</span>
                          <VscEye aria-hidden="true" />
                        </button>
                      </td>
                      <td>
                        {run.created_at
                          ? new Date(run.created_at).toLocaleString()
                          : "—"}
                      </td>
                      <td>
                        {run.started_at
                          ? new Date(run.started_at).toLocaleString()
                          : "—"}
                      </td>
                      <td>
                        <div className="project-run-actions">
                          {!done && (
                            <button
                              className="project-run-icon-button project-run-edit"
                              type="button"
                              aria-label={`Add test cases to run ${run.name}`}
                              title="Add test cases"
                              onClick={() =>
                                navigate(
                                  `/projects/${projectId}/runs/${run.id}/edit`,
                                )
                              }
                            >
                              <VscEdit aria-hidden="true" />
                            </button>
                          )}
                          {!done && !started && (
                            <button
                              className="project-run-icon-button project-run-start"
                              type="button"
                              aria-label={`Start run ${run.name}`}
                              title="Start run"
                              disabled={pendingRunIds.has(run.id)}
                              onClick={() => handleRunAction(run)}
                            >
                              <VscDebugStart aria-hidden="true" />
                            </button>
                          )}
                          {!done && started && (
                            <button
                              className="project-run-icon-button project-run-stop"
                              type="button"
                              aria-label={`Stop run ${run.name}`}
                              title="Stop run"
                              disabled={pendingRunIds.has(run.id)}
                              onClick={() => handleRunAction(run)}
                            >
                              <VscDebugStop aria-hidden="true" />
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </main>
  );
}

export default ProjectRunsPage;
