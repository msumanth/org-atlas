import { useCallback, useEffect, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { api, type ValidationData } from "../api";
import { useSession } from "../session";

const day = (iso: string) => new Date(iso).toLocaleDateString();
const pct = (n: number | null) => (n === null ? "n/a" : `${Math.round(n * 100)}%`);

export default function ValidationPage() {
  const { me } = useSession();
  const [data, setData] = useState<ValidationData | null>(null);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [walk, setWalk] = useState({ walker: "", case: "", notes: "", stuck: [] as string[] });
  const [shadow, setShadow] = useState({ task: "", cases: "", differences: "", cost: "", period: "", notes: "" });

  const load = useCallback(
    () =>
      api
        .validation()
        .then((d) => {
          setData(d);
          setShadow((current) => (current.task ? current : { ...current, task: d.tasks[0]?.id ?? "" }));
        })
        .catch((e: Error) => setError(e.message)),
    [],
  );
  useEffect(() => {
    void load();
  }, [load]);

  if (!data) return error ? <p className="notice" role="alert">{error}</p> : <p className="muted">Loading</p>;

  const save = async (work: () => Promise<unknown>, done: string) => {
    setError("");
    setMessage("");
    try {
      await work();
      await load();
      setMessage(done);
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const saveWalk = () =>
    save(async () => {
      await api.recordWalkthrough(walk);
      setWalk({ walker: "", case: "", notes: "", stuck: [] });
    }, "Walkthrough recorded.");

  const saveShadow = () =>
    save(async () => {
      await api.recordShadowRun(shadow.task, {
        cases: Number(shadow.cases),
        differences: Number(shadow.differences),
        cost_per_error: shadow.cost.trim() === "" ? null : Number(shadow.cost),
        period: shadow.period,
        notes: shadow.notes,
      });
      setShadow({ ...shadow, cases: "", differences: "", cost: "", period: "", notes: "" });
    }, "Shadow run recorded.");

  const toggleStuck = (id: string) =>
    setWalk((w) => ({ ...w, stuck: w.stuck.includes(id) ? w.stuck.filter((s) => s !== id) : [...w.stuck, id] }));

  const { handoffs: h, reconciliation: r } = data;

  return (
    <>
      <header className="page-head">
        <div>
          <span className="muted small">{me?.process.name}</span>
          <h1>Checks</h1>
          <p className="muted lede">
            Five things that have to hold before the map and the recommendations can be relied on. Two are worked out
            from the answers; three have to be done by people and recorded here.
          </p>
        </div>
        <div className="row no-print">
          {me?.process.sample && <span className="chip chip-orange">Sample data</span>}
          <a className="button" href="/api/report.md" download>
            Download report
          </a>
        </div>
      </header>

      {error && <p className="notice" role="alert">{error}</p>}
      {message && <p className="muted" role="status">{message}</p>}

      <Check number={1} title="Both sides agree on every handoff" done={h.done}>
        <p>
          {h.from_records} handoffs come from the system log. People reported {h.reported} more: {h.confirmed} confirmed
          by the other side, {h.disputed} disputed, {h.waiting} waiting. Disagreement rate: {pct(h.disagreement_rate)}.
        </p>
        {h.open.length > 0 && (
          <ul>
            {h.open.map((o) => (
              <li key={`${o.from}>${o.to}`}>
                {o.from} to {o.to}: {o.status === "disputed" ? "the two sides disagree" : "waiting on the other side"}
              </li>
            ))}
          </ul>
        )}
      </Check>

      <Check number={2} title="What people say matches the system log" done={data.answers_vs_log_done}>
        <h3>Volume</h3>
        {r.has_log ? (
          <>
            <p>
              Each person is asked roughly how often they do a logged task, and the answer is held against their own
              logged volume. {r.answers === 0 ? "Nobody has answered yet." : `${r.matching} of ${r.answers} answers match (${pct(r.match_rate)}); ${r.off} are well off.`}
            </p>
            <div className="scroll-x">
              <table className="wide">
                <thead>
                  <tr>
                    <th scope="col">Task</th>
                    <th scope="col">Logged runs a month</th>
                    <th scope="col">Answered</th>
                    <th scope="col">Match</th>
                    <th scope="col">A bracket out</th>
                    <th scope="col">Well off</th>
                    <th scope="col">Rework in log</th>
                    <th scope="col">People recalling a failure</th>
                  </tr>
                </thead>
                <tbody>
                  {r.tasks.map((t) => (
                    <tr key={t.task_id}>
                      <td>{t.task}</td>
                      <td>{t.logged_runs_per_month}</td>
                      <td>
                        {t.people_answered} of {t.people_in_log}
                      </td>
                      <td>{t.exact}</td>
                      <td>{t.close}</td>
                      <td className={t.off ? "warn strong" : ""}>{t.off}</td>
                      <td>{pct(t.rework_in_log)}</td>
                      <td>{pct(t.people_recalling_a_failure)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        ) : (
          <p className="muted">No event log was imported, so there is no logged volume to check answers against.</p>
        )}

        <h3>Time</h3>
        <p>
          The time people give is held against measured time wherever a task has any: start and finish times in the
          log, or timings people took with the timer in their feed. Measured for {data.time.measured} of {data.time.of}{" "}
          tasks{data.time.measured ? `; ${data.time.off} answers are well off it` : ""}. Where time is measured, the hours
          and payback figures use it in place of what people said.
        </p>
        {data.time.tasks.length > 0 && (
          <div className="scroll-x">
            <table className="wide">
              <thead>
                <tr>
                  <th scope="col">Task</th>
                  <th scope="col">Measured minutes</th>
                  <th scope="col">From</th>
                  <th scope="col">People said</th>
                  <th scope="col">Match</th>
                  <th scope="col">A bracket out</th>
                  <th scope="col">Well off</th>
                </tr>
              </thead>
              <tbody>
                {data.time.tasks.map((t) => (
                  <tr key={t.task_id}>
                    <td>{t.task}</td>
                    <td>{t.measured_minutes}</td>
                    <td>{t.basis}</td>
                    <td>{t.stated_minutes ?? <span className="muted">Nobody yet</span>}</td>
                    <td>{t.exact}</td>
                    <td>{t.close}</td>
                    <td className={t.off ? "warn strong" : ""}>{t.off}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {data.time.measured < data.time.of && (
          <p className="muted small">
            The other {data.time.of - data.time.measured} tasks rest on what people said alone. Their time is unchecked
            until the log carries start times for them or people time them in the feed.
          </p>
        )}

        <h3>Workload</h3>
        <p>
          Each person's own time, at their own logged volume, against a working month of {data.workload.limit} hours.
          Only logged tasks count, so a low share proves nothing. A share over 100% means the times given cannot all be
          right. {data.workload.people.length === 0 ? "Nobody with logged work has given a time yet." : `${data.workload.over} of ${data.workload.people.length} people are over.`}
        </p>
        {data.workload.people.length > 0 && (
          <div className="scroll-x">
            <table className="wide">
              <thead>
                <tr>
                  <th scope="col">Person</th>
                  <th scope="col">Role</th>
                  <th scope="col">Logged tasks answered</th>
                  <th scope="col">Hours a month by their own times</th>
                  <th scope="col">Share of a working month</th>
                </tr>
              </thead>
              <tbody>
                {data.workload.people.map((p) => (
                  <tr key={p.person}>
                    <td>{p.person}</td>
                    <td>{p.role}</td>
                    <td>
                      {p.logged_tasks - p.unanswered} of {p.logged_tasks}
                    </td>
                    <td>{p.stated_hours}</td>
                    <td className={p.over ? "warn strong" : ""}>{pct(p.share)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Check>

      <Check number={3} title="Someone outside the team can follow one real case" done={data.walkthrough_done}>
        <p>
          Give someone from another department the <Link to="/guide">process guide</Link> and one real case. They follow
          it from start to finish using only the guide. Record where they got stuck.
        </p>
        <div className="form-grid cols-2">
          <label className="field">
            <span>Who did it</span>
            <input value={walk.walker} onChange={(e) => setWalk({ ...walk, walker: e.target.value })} placeholder="Name and department" />
          </label>
          <label className="field">
            <span>Which case they followed</span>
            <input value={walk.case} onChange={(e) => setWalk({ ...walk, case: e.target.value })} placeholder="A reference from the system" />
          </label>
        </div>
        <fieldset className="field">
          <legend>Steps where they got stuck (leave all clear if none)</legend>
          <div className="pick-list">
            {data.tasks.map((t) => (
              <label className="check-row" key={t.id}>
                <input type="checkbox" checked={walk.stuck.includes(t.id)} onChange={() => toggleStuck(t.id)} />
                {t.name}
              </label>
            ))}
          </div>
        </fieldset>
        <label className="field">
          <span>What they could not work out</span>
          <textarea rows={2} value={walk.notes} onChange={(e) => setWalk({ ...walk, notes: e.target.value })} />
        </label>
        <div className="row">
          <button type="button" className="primary" disabled={!walk.walker.trim() || !walk.case.trim()} onClick={saveWalk}>
            Record walkthrough
          </button>
        </div>
        {data.walkthroughs.length > 0 && (
          <ul>
            {data.walkthroughs.map((w) => (
              <li key={w.at}>
                {day(w.at)}: {w.walker} followed {w.case}.{" "}
                {w.stuck_names.length ? `Stuck at: ${w.stuck_names.join(", ")}.` : "No step missed."} {w.notes}
              </li>
            ))}
          </ul>
        )}
      </Check>

      <Check number={4} title="The automation was run beside the person and its error rate measured" done={data.shadow_runs.some((s) => s.enough)}>
        <p>
          For a task recommended for automation: run the automation on real cases while the person carries on as
          normal, and count how often its result differed. At least {data.min_shadow_cases} cases. Giving a cost per
          mistake lets the full-automation option be charged for them.
        </p>
        <div className="form-grid cols-2">
          <label className="field">
            <span>Task</span>
            <select value={shadow.task} onChange={(e) => setShadow({ ...shadow, task: e.target.value })}>
              {data.tasks.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.name}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            <span>When</span>
            <input value={shadow.period} onChange={(e) => setShadow({ ...shadow, period: e.target.value })} placeholder="For example: first two weeks of March" />
          </label>
          <label className="field">
            <span>Cases run</span>
            <input type="number" min={1} value={shadow.cases} onChange={(e) => setShadow({ ...shadow, cases: e.target.value })} />
          </label>
          <label className="field">
            <span>Cases where the result differed</span>
            <input type="number" min={0} value={shadow.differences} onChange={(e) => setShadow({ ...shadow, differences: e.target.value })} />
          </label>
          <label className="field">
            <span>Cost of one mistake (optional)</span>
            <input type="number" min={0} step="any" value={shadow.cost} onChange={(e) => setShadow({ ...shadow, cost: e.target.value })} />
          </label>
          <label className="field">
            <span>Notes</span>
            <input value={shadow.notes} onChange={(e) => setShadow({ ...shadow, notes: e.target.value })} />
          </label>
        </div>
        <div className="row">
          <button type="button" className="primary" disabled={!shadow.task || shadow.cases === "" || shadow.differences === ""} onClick={saveShadow}>
            Record shadow run
          </button>
        </div>
        {data.shadow_runs.length > 0 && (
          <div className="scroll-x">
            <table className="wide">
              <thead>
                <tr>
                  <th scope="col">Task</th>
                  <th scope="col">When</th>
                  <th scope="col">Cases</th>
                  <th scope="col">Differed</th>
                  <th scope="col">Error rate</th>
                  <th scope="col">Enough cases</th>
                </tr>
              </thead>
              <tbody>
                {data.shadow_runs.map((s) => (
                  <tr key={s.task_id}>
                    <td>{s.task}</td>
                    <td>{s.period || day(s.at)}</td>
                    <td>{s.cases}</td>
                    <td>{s.differences}</td>
                    <td>{(s.error_rate * 100).toFixed(1)}%</td>
                    <td>{s.enough ? "Yes" : `No, needs ${data.min_shadow_cases}`}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Check>

      <Check number={5} title="Finance has signed off the cost assumptions" done={Boolean(data.signoff)}>
        <p>
          {data.signoff ? `Signed off by ${data.signoff.name} on ${day(data.signoff.at)}.` : "Not signed off yet."} This is
          recorded on the <Link to="/assumptions">Assumptions</Link> page, and is cleared whenever a number there changes.
        </p>
      </Check>
    </>
  );
}

function Check({ number, title, done, children }: { number: number; title: string; done: boolean; children: ReactNode }) {
  return (
    <section className="panel pad">
      <h2 className="check-head">
        {number}. {title}
        <span className={`flag ${done ? "done-yes" : "done-no"}`}>{done ? "Holds" : "Not yet"}</span>
      </h2>
      {children}
    </section>
  );
}
