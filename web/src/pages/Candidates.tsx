import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, type CandidatesData, type TaskAnalysis } from "../api";
import { useSession } from "../session";

const SAVING = {
  none: { style: "flag-plain", text: () => "Nothing freed" },
  counted: { style: "status-confirmed", text: (people: number) => `Counted: ${people} people hold this role` },
  not_counted: { style: "flag-solid", text: () => "No backup owner: no saving counted" },
};

export default function Candidates() {
  const { me } = useSession();
  const [data, setData] = useState<CandidatesData | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api.candidates().then(setData).catch((e: Error) => setError(e.message));
  }, []);

  if (error) return <p className="notice" role="alert">{error}</p>;
  if (!data) return <p className="muted">Loading</p>;

  return (
    <>
      <header className="page-head">
        <div>
          <span className="muted small">{me?.process.name}</span>
          <h1>Automation candidates</h1>
          <p className="muted lede">
            Scored per task, not per person. Hours freed only become a saving when the work left over has an owner.
          </p>
        </div>
        <div className="row no-print">
          {me?.process.sample && <span className="chip chip-orange">Sample data</span>}
          <a className="button" href="/api/report.md" download>
            Download report
          </a>
        </div>
      </header>

      <div className="tiles">
        <div className="tile">
          <span className="muted small">Tasks worth automating</span>
          <span className="tile-value">
            {data.summary.tasks_worth_automating} of {data.summary.tasks_total}
          </span>
        </div>
        <div className="tile">
          <span className="muted small">Hours freed per month</span>
          <span className="tile-value">{data.summary.hours_freed}</span>
        </div>
        <div className="tile">
          <span className="muted small">Roles with leftover work unowned</span>
          <span className={`tile-value${data.summary.roles_unowned ? " warn" : ""}`}>{data.summary.roles_unowned}</span>
        </div>
      </div>

      <section className="panel">
        <div className="scroll-x">
          <table className="wide">
            <thead>
              <tr>
                <th scope="col">Task</th>
                <th scope="col">Automation score</th>
                <th scope="col">Hours a month</th>
                <th scope="col">Recommended</th>
                <th scope="col">Payback</th>
                <th scope="col">Risk</th>
                <th scope="col">Blast radius</th>
              </tr>
            </thead>
            <tbody>
              {data.tasks.map((task) => (
                <Row key={task.id} task={task} />
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="stack">
        <h2>By role: what is left after automation</h2>
        <div className="tiles roles">
          {data.roles.map((role) => (
            <div className="tile" key={role.role}>
              <span className="strong">{role.role}</span>
              <span>
                {role.hours_freed} of {role.hours_total} hours a month freed
              </span>
              <span className="muted small">
                {role.left_over.length || role.reviewed.length
                  ? `Left over: ${[...role.left_over, ...role.reviewed.map((n) => `reviewing ${n}`)].join("; ")}.`
                  : "Nothing left over."}
              </span>
              <span className={`flag ${SAVING[role.saving].style}`}>{SAVING[role.saving].text(role.people)}</span>
            </div>
          ))}
        </div>
      </section>
    </>
  );
}

function Row({ task }: { task: TaskAnalysis }) {
  const option = task.recommendation.option;
  const chosen = option ? task.options[option] : null;
  return (
    <tr>
      <td>
        <Link className="strong" to={`/candidates/${encodeURIComponent(task.id)}`}>
          {task.name}
        </Link>
        <br />
        <span className="muted small">{task.role}</span>
      </td>
      <td>
        {task.score === null ? (
          <span className="muted">Needs answers</span>
        ) : (
          <>
            <span className="bar">
              <i style={{ width: `${task.score}%` }} />
            </span>
            {task.score}
          </>
        )}
      </td>
      <td>{task.hours_per_month ?? <span className="muted">Unknown</span>}</td>
      <td>{chosen ? chosen.label : <span className="muted">Needs answers</span>}</td>
      <td>{chosen?.payback_months ? `${chosen.payback_months} months` : "n/a"}</td>
      <td>{chosen ? <span className={`flag risk-${chosen.risk.label}`}>{chosen.risk.label}</span> : "n/a"}</td>
      <td>{task.blast_radius.label}</td>
    </tr>
  );
}
