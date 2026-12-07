import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "./api/client";

const PAGE_SIZE = 500;

function formatDuration(seconds) {
  if (seconds === null || seconds === undefined || !Number.isFinite(seconds)) {
    return "UNAVAILABLE";
  }
  if (seconds < 60) {
    return `${Math.round(seconds)} SEC`;
  }
  if (seconds < 3600) {
    return `${(seconds / 60).toFixed(1)} MIN`;
  }
  return `${(seconds / 3600).toFixed(1)} H`;
}

function timingIsPartial(aggregate) {
  return aggregate?.timing_coverage?.coverage_state !== "complete";
}

function CompletionBar({ done, total, label }) {
  const percentage = total > 0 ? Math.round((done / total) * 100) : 0;
  return (
    <div
      className="analytics-completion"
      role="img"
      aria-label={`${label}: ${done} of ${total} executions complete`}
    >
      <div className="analytics-completion-track">
        <span style={{ width: `${percentage}%` }} />
      </div>
      <span className="analytics-completion-label">
        {done}/{total}
      </span>
    </div>
  );
}

function AnalyticsBar({ value, max, label, detail, partial = false }) {
  const width = max > 0 && value !== null ? Math.max(0, (value / max) * 100) : 0;
  return (
    <div className="analytics-bar-row">
      <div className="analytics-bar-copy">
        <span>{label}</span>
        <strong>{formatDuration(value)}</strong>
      </div>
      <div
        className="analytics-bar-track"
        role="img"
        aria-label={`${label}: ${formatDuration(value)}${partial ? ", partial history" : ""}`}
        title={detail}
      >
        {value !== null && (
          <span
            className={partial ? "is-partial" : ""}
            style={{ width: `${width}%` }}
          />
        )}
      </div>
      {partial && <small className="analytics-partial-note">PARTIAL HISTORY</small>}
    </div>
  );
}

function Dashboard() {
  const navigate = useNavigate();
  const [projects, setProjects] = useState([]);
  const [selectedProjectId, setSelectedProjectId] = useState("");
  const [runs, setRuns] = useState([]);
  const [completedFrom, setCompletedFrom] = useState("");
  const [completedTo, setCompletedTo] = useState("");
  const [projectsLoading, setProjectsLoading] = useState(true);
  const [aggregatesLoading, setAggregatesLoading] = useState(false);
  const [error, setError] = useState("");
  const [aggregateError, setAggregateError] = useState("");

  useEffect(() => {
    let active = true;
    const loadProjects = async () => {
      try {
        const allProjects = [];
        for (let offset = 0; ; offset += PAGE_SIZE) {
          const page = await api.post("/projects/query", {
            queries: [{}],
            offset,
            limit: PAGE_SIZE,
          });
          allProjects.push(...page);
          if (page.length < PAGE_SIZE) {
            break;
          }
        }
        if (active) {
          const orderedProjects = allProjects.sort((left, right) =>
            left.name.localeCompare(right.name, undefined, {
              sensitivity: "base",
            }),
          );
          setProjects(orderedProjects);
          setSelectedProjectId(
            orderedProjects.length > 0 ? String(orderedProjects[0].id) : "",
          );
        }
      } catch (requestError) {
        if (active) {
          setError(requestError.message || "Unable to load projects.");
        }
      } finally {
        if (active) {
          setProjectsLoading(false);
        }
      }
    };

    loadProjects();
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!selectedProjectId) {
      setRuns([]);
      return undefined;
    }

    if (completedFrom && completedTo && completedFrom > completedTo) {
      setAggregateError("Start date must not be after end date.");
      setRuns([]);
      setAggregatesLoading(false);
      return undefined;
    }

    let active = true;
    setAggregatesLoading(true);
    setAggregateError("");
    api
      .post(`/analytics/projects/${selectedProjectId}/runs/users/query`, {
        completed_from: completedFrom || null,
        completed_to: completedTo || null,
      })
      .then((response) => {
        if (!Array.isArray(response)) {
          throw new Error("Project analytics returned an invalid response.");
        }
        if (active) {
          setRuns(response);
        }
      })
      .catch((requestError) => {
        if (active) {
          setAggregateError(
            requestError.message || "Unable to load project analytics.",
          );
          setRuns([]);
        }
      })
      .finally(() => {
        if (active) {
          setAggregatesLoading(false);
        }
      });

    return () => {
      active = false;
    };
  }, [selectedProjectId, completedFrom, completedTo]);

  const selectedProject = projects.find(
    (project) => String(project.id) === selectedProjectId,
  );
  const summary = useMemo(() => {
    const totalExecutions = runs.reduce(
      (total, run) => total + run.all_execution_count,
      0,
    );
    const doneExecutions = runs.reduce(
      (total, run) => total + run.done_execution_count,
      0,
    );
    const totalEffort = runs.reduce(
      (total, run) =>
        total +
        (Number.isFinite(run.total_effort_seconds)
          ? run.total_effort_seconds
          : 0),
      0,
    );
    return {
      totalExecutions,
      doneExecutions,
      totalEffort,
      partialTiming: runs.some(timingIsPartial),
    };
  }, [runs]);

  const effortByRun = useMemo(
    () =>
      [...runs].sort(
        (left, right) =>
          (right.total_effort_seconds || 0) -
          (left.total_effort_seconds || 0),
      ),
    [runs],
  );
  const maxRunEffort = Math.max(
    0,
    ...effortByRun.map((run) => run.total_effort_seconds || 0),
  );
  const effortByUser = useMemo(() => {
    const users = new Map();
    runs.forEach((run) => {
      run.users.forEach((user) => {
        const current = users.get(user.user_id) || {
          id: user.user_id,
          name: user.user_name,
          seconds: 0,
          partial: false,
        };
        current.seconds += Number.isFinite(user.total_effort_seconds)
          ? user.total_effort_seconds
          : 0;
        current.partial = current.partial || timingIsPartial(user);
        users.set(user.user_id, current);
      });
    });
    return [...users.values()].sort((left, right) => right.seconds - left.seconds);
  }, [runs]);
  const maxUserEffort = Math.max(
    0,
    ...effortByUser.map((user) => user.seconds),
  );
  const hasCompletedRange = Boolean(completedFrom || completedTo);
  const selectedWindowLabel =
    completedFrom && completedTo
      ? `${completedFrom} TO ${completedTo}`
      : completedFrom
        ? `FROM ${completedFrom}`
        : completedTo
          ? `THROUGH ${completedTo}`
          : "ALL RUNS · ALL TIME";

  return (
    <main className="dashboard-container analytics-dashboard">
      <header className="analytics-dashboard-heading">
        <div>
          <p className="eyebrow">TEST EXECUTION / ANALYTICS</p>
          <h1>EXECUTION OVERVIEW</h1>
          <p>Run progress and recorded execution effort for one project.</p>
        </div>
        <div className="analytics-dashboard-selectors">
          <label className="analytics-project-select">
            <span>PROJECT</span>
            <select
              value={selectedProjectId}
              onChange={(event) => setSelectedProjectId(event.target.value)}
              disabled={projectsLoading || projects.length === 0}
            >
              {projects.length === 0 && <option value="">NO PROJECTS</option>}
              {projects.map((project) => (
                <option key={project.id} value={project.id}>
                  {project.name}
                </option>
              ))}
            </select>
          </label>
          <fieldset className="analytics-date-selector">
            <legend>COMPLETION DATE RANGE</legend>
            <label>
              <span>FROM</span>
              <input
                type="date"
                value={completedFrom}
                max={completedTo || undefined}
                onChange={(event) => setCompletedFrom(event.target.value)}
              />
            </label>
            <label>
              <span>TO</span>
              <input
                type="date"
                value={completedTo}
                min={completedFrom || undefined}
                onChange={(event) => setCompletedTo(event.target.value)}
              />
            </label>
            <button
              type="button"
              onClick={() => {
                setCompletedFrom("");
                setCompletedTo("");
              }}
              disabled={!completedFrom && !completedTo}
            >
              ALL TIME
            </button>
          </fieldset>
        </div>
      </header>

      {projectsLoading && <p className="table-message">LOADING PROJECTS...</p>}
      {error && (
        <p className="table-message error-message" role="alert">
          UNABLE TO LOAD PROJECTS: {error}
        </p>
      )}
      {!projectsLoading && !error && projects.length === 0 && (
        <p className="table-message">NO READABLE PROJECTS</p>
      )}

      {selectedProject && (
        <>
          <div className="analytics-project-context">
            <span>PROJECT</span>
            <strong>{selectedProject.name}</strong>
            <span>
              {hasCompletedRange
                ? `COMPLETIONS ${selectedWindowLabel}`
                : selectedWindowLabel}
            </span>
          </div>
          {aggregateError && (
            <p className="table-message error-message" role="alert">
              UNABLE TO LOAD ANALYTICS: {aggregateError}
            </p>
          )}
          {aggregatesLoading && (
            <p className="table-message">LOADING EXECUTION AGGREGATES...</p>
          )}
          {!aggregatesLoading && !aggregateError && (
            <>
              <section className="analytics-kpis" aria-label="Project totals">
                <article className="analytics-kpi">
                  <span>RUNS</span>
                  <strong>{runs.length}</strong>
                  <small>IN THIS PROJECT</small>
                </article>
                <article className="analytics-kpi">
                  <span>
                    {hasCompletedRange ? "COMPLETED IN RANGE" : "EXECUTIONS DONE"}
                  </span>
                  <strong>
                    {summary.doneExecutions}
                    <small> / {summary.totalExecutions}</small>
                  </strong>
                  <div className="analytics-kpi-progress">
                    <CompletionBar
                      done={summary.doneExecutions}
                      total={summary.totalExecutions}
                      label="Project completion"
                    />
                  </div>
                </article>
                <article className="analytics-kpi">
                  <span>RECORDED EFFORT</span>
                  <strong>{formatDuration(summary.totalEffort)}</strong>
                  <small>
                    EXECUTION-HOURS
                    {summary.partialTiming ? " · PARTIAL HISTORY" : ""}
                  </small>
                </article>
              </section>

              {runs.length === 0 ? (
                <p className="table-message">NO RUNS IN THIS PROJECT</p>
              ) : (
                <div className="analytics-dashboard-grid">
                  <section className="analytics-panel">
                    <header>
                      <div>
                        <p className="eyebrow">COMPLETION</p>
                        <h2>RUN PROGRESS</h2>
                      </div>
                      <span>
                        {runs.length} RUNS
                        {hasCompletedRange ? " · COMPLETIONS IN RANGE" : ""}
                      </span>
                    </header>
                    <div className="analytics-run-progress-list">
                      {runs.map((run) => (
                        <button
                          className="analytics-run-progress"
                          type="button"
                          key={run.run_id}
                          onClick={() => navigate(`/runs/${run.run_id}`)}
                        >
                          <span className="analytics-run-progress-name">
                            {run.run_name}
                          </span>
                          <CompletionBar
                            done={run.done_execution_count}
                            total={run.all_execution_count}
                            label={run.run_name}
                          />
                        </button>
                      ))}
                    </div>
                  </section>

                  <section className="analytics-panel">
                    <header>
                      <div>
                        <p className="eyebrow">EFFORT BY RUN</p>
                        <h2>RECORDED EXECUTION TIME</h2>
                      </div>
                      <span>OVERLAP COUNTS PER EXECUTION</span>
                    </header>
                    <div className="analytics-bars">
                      {effortByRun.map((run) => (
                        <AnalyticsBar
                          key={run.run_id}
                          label={run.run_name}
                          value={run.total_effort_seconds}
                          max={maxRunEffort}
                          partial={timingIsPartial(run)}
                          detail={`Run span: ${formatDuration(run.run_span_seconds)}. Coverage: ${run.timing_coverage.usable_execution_count} of ${run.timing_coverage.execution_count} executions.`}
                        />
                      ))}
                    </div>
                  </section>

                  <section className="analytics-panel analytics-panel-wide">
                    <header>
                      <div>
                        <p className="eyebrow">EFFORT BY ASSIGNEE</p>
                        <h2>WORKLOAD</h2>
                      </div>
                      <span>SUM OF EXECUTION INTERVALS</span>
                    </header>
                    {effortByUser.length === 0 ? (
                      <p className="analytics-empty">
                        NO ASSIGNED EXECUTION WORK RECORDED
                      </p>
                    ) : (
                      <div className="analytics-bars analytics-user-bars">
                        {effortByUser.map((user) => (
                          <AnalyticsBar
                            key={user.id}
                            label={user.name}
                            value={user.seconds}
                            max={maxUserEffort}
                            partial={user.partial}
                            detail="Effort is summed across this assignee's runs; concurrent execution intervals count independently."
                          />
                        ))}
                      </div>
                    )}
                  </section>
                </div>
              )}
            </>
          )}
        </>
      )}
    </main>
  );
}

export default Dashboard;
