import { Fragment, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, type EdgeStatus, type ProcessMapData } from "../api";
import { useSession } from "../session";

const STATUS_LABEL: Record<EdgeStatus, string> = {
  record: "From records",
  confirmed: "Confirmed",
  one_side: "One side only",
  disputed: "Disputed",
};

export default function ProcessMap() {
  const { me } = useSession();
  const [data, setData] = useState<ProcessMapData | null>(null);
  const [error, setError] = useState("");

  const load = () => api.processMap().then(setData).catch((e: Error) => setError(e.message));
  useEffect(() => {
    void load();
  }, []);

  const separate = async (a: string, b: string) => {
    try {
      await api.separateNames(a, b);
      await load();
    } catch (e) {
      setError((e as Error).message);
    }
  };

  if (error) return <p className="notice" role="alert">{error}</p>;
  if (!data) return <p className="muted">Loading</p>;

  const { stats } = data;
  const shown = data.handoffs.filter((h) => h.cross_team || h.status === "one_side" || h.status === "disputed");

  return (
    <>
      <header className="page-head">
        <div>
          <span className="muted small">Process map</span>
          <h1>{me?.process.name}</h1>
        </div>
        {me?.process.sample && <span className="chip chip-orange">Sample data</span>}
      </header>

      <div className="tiles">
        <Tile label="Tasks mapped" value={stats.tasks_mapped} />
        <Tile label="Cross-team handoffs settled" value={`${stats.cross_team_settled} of ${stats.cross_team_handoffs}`} />
        <Tile label="Disputed" value={stats.disputed} warn={stats.disputed > 0} />
        <Tile label="People answering" value={`${stats.people_answering} of ${stats.people_total}`} />
      </div>

      <section className="lanes" aria-label="Tasks by department">
        {data.lanes.map((lane) => (
          <div className="lane" key={lane.department}>
            <h2>{lane.department}</h2>
            {lane.tasks.map((task, index) => (
              <Fragment key={task.id}>
                {index > 0 && task.follows_previous && <span className="lane-gap" aria-hidden="true" />}
                <div className={`task${task.top_candidate ? " task-top" : ""}`}>
                  <span className="task-name">{task.name}</span>
                  <span className="muted small">
                    {[task.role, task.system, task.frequency].filter(Boolean).join(", ")}
                  </span>
                  {task.also_called.length > 0 && (
                    <span className="muted small">Also called: {task.also_called.join(", ")}</span>
                  )}
                  {task.added_by_person && <span className="flag status-confirmed">Added by a person</span>}
                  {task.outside_system && <span className="flag flag-dashed">Outside any system</span>}
                  {task.single_person && <span className="flag flag-orange">Only one person can do this</span>}
                  {task.top_candidate && (
                    <Link className="small strong" to={`/candidates/${encodeURIComponent(task.id)}`}>
                      Top automation candidate
                    </Link>
                  )}
                </div>
              </Fragment>
            ))}
          </div>
        ))}
      </section>

      <section className="panel">
        <h2>Handoffs between teams, and any still open</h2>
        <div className="scroll-x">
          <table>
            <thead>
              <tr>
                <th scope="col">From</th>
                <th scope="col">To</th>
                <th scope="col">How we know</th>
                <th scope="col">Status</th>
              </tr>
            </thead>
            <tbody>
              {shown.map((h) => (
                <tr key={`${h.from}>${h.to}`}>
                  <td>
                    {h.from}
                    <br />
                    <span className="muted small">{h.from_department}</span>
                  </td>
                  <td>
                    {h.to}
                    <br />
                    <span className="muted small">{h.to_department}</span>
                  </td>
                  <td>{h.how_we_know}</td>
                  <td>
                    <span className={`flag status-${h.status}`}>{STATUS_LABEL[h.status]}</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {data.same_names.length > 0 && (
        <section className="panel">
          <h2>Names that look like the same work</h2>
          <p className="muted small pad-x">
            If people merged two names that are really different jobs, separate them. Nothing was deleted by the merge,
            so both come back with their own answers, and nobody is asked about the pair again.
          </p>
          <div className="scroll-x">
            <table>
              <thead>
                <tr>
                  <th scope="col">One name</th>
                  <th scope="col">The other</th>
                  <th scope="col">What people said</th>
                  <th scope="col">
                    <span className="sr-only">Action</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {data.same_names.map((m) => (
                  <tr key={`${m.a}=${m.b}`}>
                    <td>{m.a}</td>
                    <td>{m.b}</td>
                    <td>{m.status}</td>
                    <td>
                      {m.merged && (
                        <button type="button" onClick={() => void separate(m.a_id, m.b_id)}>
                          Separate
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {data.same_things.length > 0 && (
        <section className="panel">
          <h2>Names that look like the same thing</h2>
          <p className="muted small pad-x">
            If people merged two names that are really different things, separate them. Nothing was deleted by the
            merge, so both come back with their own answers, and nobody is asked about the pair again.
          </p>
          <div className="scroll-x">
            <table>
              <thead>
                <tr>
                  <th scope="col">One name</th>
                  <th scope="col">The other</th>
                  <th scope="col">What people said</th>
                  <th scope="col">
                    <span className="sr-only">Action</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {data.same_things.map((m) => (
                  <tr key={`${m.a}=${m.b}`}>
                    <td>{m.a}</td>
                    <td>{m.b}</td>
                    <td>{m.status}</td>
                    <td>
                      {m.merged && (
                        <button type="button" onClick={() => void separate(m.a_id, m.b_id)}>
                          Separate
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </>
  );
}

function Tile({ label, value, warn = false }: { label: string; value: string | number; warn?: boolean }) {
  return (
    <div className="tile">
      <span className="muted small">{label}</span>
      <span className={`tile-value${warn ? " warn" : ""}`}>{value}</span>
    </div>
  );
}
