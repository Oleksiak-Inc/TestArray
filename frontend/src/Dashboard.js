import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "./api/client";

function Dashboard() {
  const navigate = useNavigate();
  const [runs, setRuns] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    api
      .post("/runs/query", { queries: [{}], offset: 0, limit: 500 })
      .then(setRuns)
      .catch((requestError) => setError(requestError.message))
      .finally(() => setLoading(false));
  }, []);

  const activeRuns = runs
    .filter((run) => run.started_at !== null && run.done_at === null)
    .sort(
      (left, right) =>
        new Date(right.started_at).getTime() -
        new Date(left.started_at).getTime()
    );

  return (
    <main className="dashboard-container">
      <div className="dashboard-heading">
        <div>
          <p className="eyebrow">TEST EXECUTION / WORKSPACE</p>
          <h2>HOME</h2>
        </div>
      </div>

      <section
        className="dashboard-charts"
        aria-label="Dashboard chart placeholders"
      >
        <div className="chart-placeholder">
          <h3>RUN ACTIVITY</h3>
          <p>CHART AREA RESERVED</p>
        </div>
        <div className="chart-placeholder">
          <h3>EXECUTION OUTCOMES</h3>
          <p>CHART AREA RESERVED</p>
        </div>
        <div className="chart-placeholder">
          <h3>PROJECT SUMMARY</h3>
          <p>CHART AREA RESERVED</p>
        </div>
      </section>

      <section
        className="active-runs-section"
        aria-labelledby="active-runs-title"
      >
        <div className="section-heading">
          <div>
            <p className="eyebrow">CURRENT WORK</p>
            <h2 id="active-runs-title">ACTIVE RUNS</h2>
          </div>
          <div className="run-count-wrap">
            <span className="run-count">{loading ? "—" : activeRuns.length}</span>
            <span className="count-scope">LOADED PAGE</span>
          </div>
        </div>

        {loading && <p className="table-message">LOADING RUNS...</p>}
        {error && (
          <p className="table-message error-message" role="alert">
            UNABLE TO LOAD RUNS: {error}
          </p>
        )}
        {!loading && !error && activeRuns.length === 0 && (
          <p className="table-message">NO ACTIVE RUNS</p>
        )}
        {!loading && !error && activeRuns.length > 0 && (
          <div className="runs-table-wrap">
            <table className="runs-table">
              <thead>
                <tr>
                  <th scope="col">RUN</th>
                  <th scope="col">PROJECT ID</th>
                  <th scope="col">STATE</th>
                  <th scope="col">STARTED</th>
                  <th scope="col">ACTION</th>
                </tr>
              </thead>
              <tbody>
                {activeRuns.map((run) => (
                  <tr key={run.id}>
                    <td>{run.name}</td>
                    <td>{run.project_id}</td>
                    <td>IN PROGRESS</td>
                    <td>
                      {run.started_at
                        ? new Date(run.started_at).toLocaleString()
                        : "—"}
                    </td>
                    <td>
                      <button
                        className="technical-button"
                        type="button"
                        onClick={() => navigate(`/runs/${run.id}`)}
                      >
                        OPEN RUN
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </main>
  );
}

export default Dashboard;
