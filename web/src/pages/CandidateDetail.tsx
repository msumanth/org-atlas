import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  api,
  type ApproverFact,
  type CandidateData,
  type FactStanding,
  type OptionKey,
  type OptionNumbers,
  type Spec,
  type TaskFacts,
} from "../api";
import { useSession } from "../session";

const BLURB: Record<OptionKey, string> = {
  full: "AI does the task. A person sees only the failures.",
  assist: "AI proposes each result. A person approves in batches.",
  leave: "No change. Today's rework continues.",
};

const money = (n: number) => `$${n.toLocaleString("en-US")}`;
const percent = (n: number | null) => (n === null ? null : `${Math.round(n * 100)}%`);

export default function CandidateDetail() {
  const { taskId = "" } = useParams();
  const { me } = useSession();
  const [data, setData] = useState<CandidateData | null>(null);
  const [error, setError] = useState("");
  const [drafting, setDrafting] = useState(false);
  const [specError, setSpecError] = useState("");

  useEffect(() => {
    setData(null);
    api.candidate(taskId).then(setData).catch((e: Error) => setError(e.message));
  }, [taskId]);

  if (error) return <p className="notice" role="alert">{error}</p>;
  if (!data) return <p className="muted">Loading</p>;

  const draft = async () => {
    setDrafting(true);
    setSpecError("");
    try {
      const spec = await api.draftSpec(taskId);
      setData((current) => (current ? { ...current, spec } : current));
    } catch (e) {
      setSpecError((e as Error).message);
    } finally {
      setDrafting(false);
    }
  };

  const t = data.time;
  const said = t.stated !== null ? `People said about ${t.stated}.` : "Nobody has given an estimate.";
  const timePerRun =
    t.source === "log"
      ? `${t.minutes} minutes, measured from ${t.logged_runs} logged runs. ${said}`
      : t.source === "timed"
        ? `${t.minutes} minutes, from ${t.timed_samples} timings people took. ${said}`
        : t.source === "stated"
          ? `About ${t.minutes} minutes, by people's own estimate. Not measured.`
          : "Unknown";
  const recommended = data.recommendation.option;
  const rework = percent(data.rework_rate_record);
  const howOften = data.frequency === "frequency unknown" ? "" : ` ${data.frequency}`;
  const problem = [
    `${data.role ?? "Someone"} does this${howOften} in ${data.system ?? "an unknown system"}.`,
    data.hours_per_month !== null ? `It takes ${data.hours_per_month} hours a month.` : "How long it takes is not known yet.",
    rework ? `The system log shows rework in ${rework} of cases.` : "",
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <>
      <header className="page-head">
        <div>
          <span className="muted small">
            <Link to="/candidates">Automation candidates</Link> / {data.department}
          </span>
          <h1>{data.name}</h1>
          {data.also_called.length > 0 && <span className="muted small">Also called: {data.also_called.join(", ")}</span>}
        </div>
        <div className="row no-print">
          {me?.process.sample && <span className="chip chip-orange">Sample data</span>}
          <a className="button" href={`/api/candidates/${encodeURIComponent(data.id)}/report.md`} download>
            Download report
          </a>
        </div>
      </header>

      <section className="stack">
        <h2 className="step">1 problem</h2>
        <div className="panel pad">
          <p className="problem">{problem}</p>
          {data.time_conflicts.map((note) => (
            <p className="notice" key={note}>
              Check the time: {note}
            </p>
          ))}
          <dl className="facts">
            <Fact label="Who" value={data.role ?? "Unknown"} />
            <Fact label="How often" value={data.frequency} />
            <Fact label="Time per run" value={timePerRun} />
            <Fact label="Time today" value={data.hours_per_month !== null ? `${data.hours_per_month} hours a month` : "Unknown"} />
            <Fact label="Loaded rate used" value={data.hourly_rate !== null ? `${money(data.hourly_rate)} an hour` : "Unknown"} />
            <Fact label="Automation score" value={data.score !== null ? `${data.score} of 100` : "Needs answers"} />
            <Fact label="If it fails, it reaches" value={data.blast_radius.tasks.join(", ") || "Nothing downstream"} />
          </dl>
        </div>
      </section>

      <section className="stack">
        <h2 className="step">3 options</h2>
        <div className="options3">
          {(["full", "assist", "leave"] as OptionKey[]).map((key) => (
            <OptionCard key={key} option={data.options[key]} recommended={recommended === key} />
          ))}
        </div>
      </section>

      <section className="stack">
        <h2 className="step">1 recommendation</h2>
        <div className="recommend">
          <div className="recommend-main">
            <h3>{recommended ? data.options[recommended].label : "No recommendation yet"}</h3>
            <p>{data.recommendation.reason}</p>
          </div>
          <div className="recommend-checks">
            <span className="label">Checks before any decision</span>
            {data.checks.map((check) => (
              <div className="check" key={check.name}>
                <span>{check.name}</span>
                <span className={check.done ? "strong" : "strong pending"}>{check.status}</span>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section className="stack">
        <h2 className="step">What the task takes</h2>
        <TaskFactsTable facts={data.facts} />
      </section>

      <section className="stack">
        <h2 className="step">Automation outline</h2>
        <div className="panel pad">
          {data.spec ? (
            <SpecView spec={data.spec} />
          ) : (
            <p className="muted">
              No outline yet. A language model can draft one from the facts on this page, for an engineer to review.
            </p>
          )}
          {specError && (
            <p className="notice" role="alert">
              {specError}
            </p>
          )}
          <div className="row">
            <button type="button" disabled={drafting} onClick={draft}>
              {drafting ? "Drafting" : data.spec ? "Draft it again" : "Draft an outline"}
            </button>
          </div>
        </div>
      </section>
    </>
  );
}

const SPEC_SECTIONS: [keyof Spec, string][] = [
  ["inputs", "What it needs"],
  ["steps", "Steps"],
  ["human_review", "Where a person checks"],
  ["failure_handling", "When it goes wrong"],
  ["shadow_run_measures", "What to measure in a shadow run"],
  ["open_questions", "Open questions"],
];

function SpecView({ spec }: { spec: Spec }) {
  return (
    <>
      <p className="notice">
        Draft written by a language model ({spec.model}) on {new Date(spec.at).toLocaleDateString()}
        {spec.for_option ? `, for the option “${spec.for_option}”` : ""}. Nobody has reviewed it. Check every line
        against the facts above before relying on it.
      </p>
      {spec.purpose && <p className="problem">{spec.purpose}</p>}
      {spec.trigger && (
        <p>
          <span className="strong">Starts when: </span>
          {spec.trigger}
        </p>
      )}
      {SPEC_SECTIONS.map(([field, title]) => {
        const items = spec[field] as string[];
        return items.length ? (
          <div key={field}>
            <h3 className="spec-title">{title}</h3>
            <ul>
              {items.map((item, index) => (
                <li key={index}>{item}</li>
              ))}
            </ul>
          </div>
        ) : null;
      })}
    </>
  );
}

const STANDING: Record<FactStanding["status"], string> = {
  confirmed: "Agreed",
  one_side: "One person said so",
  disputed: "People disagree",
  record: "From records",
};

function limitWords(a: ApproverFact, currency: string): string {
  if (a.limit_status === "disputed") return "people in the role disagree about the limit";
  if (a.has_limit === false) return "any amount";
  if (a.up_to !== null) return `up to ${currency ? `${currency} ` : ""}${a.up_to.toLocaleString("en-US")}`;
  if (a.has_limit) return "there is a limit, amount not given yet";
  return "limit not asked yet";
}

function TaskFactsTable({ facts }: { facts: TaskFacts }) {
  const rows: { kind: string; what: string; standing: FactStanding; waiting?: string }[] = [
    ...facts.needs.map((t) => ({ kind: "Needs", what: withAliases(t.name, t.also_called), standing: t })),
    ...facts.produces.map((t) => ({ kind: "Produces", what: withAliases(t.name, t.also_called), standing: t })),
    ...(facts.sign_off?.approvers ?? []).map((a) => ({
      kind: "Signed off by",
      what: `${a.role}, ${a.above ? `above what ${a.above} may sign, ` : ""}${limitWords(a, facts.currency)}`,
      standing: a,
      waiting: "Named, waiting for the role to confirm",
    })),
    ...facts.waits_for.map((w) => ({ kind: "Waits for", what: `Sign-off on ${w.task}`, standing: w })),
    ...(facts.answers_for
      ? [{ kind: "Answers for it", what: facts.answers_for.role, standing: facts.answers_for, waiting: "Named, waiting for the role to confirm" }]
      : []),
  ];
  const nobodyNamed = facts.sign_off !== null && facts.sign_off.approvers.length === 0;
  return (
    <div className="panel">
      <p className="muted small pad-x">
        What the task needs before it can start, what it leaves behind, who signs it off and who answers for it. People
        say these on cards in their feed. Anything not listed has not been said yet.
      </p>
      {nobodyNamed && <p className="notice">This task has to be signed off, and nobody has said yet who does that.</p>}
      {rows.length === 0 ? (
        <p className="muted pad-x">Nothing has been said about this task yet.</p>
      ) : (
        <div className="scroll-x">
          <table>
            <thead>
              <tr>
                <th scope="col">Fact</th>
                <th scope="col">What</th>
                <th scope="col">How it stands</th>
                <th scope="col">Last said</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={`${row.kind}:${row.what}`}>
                  <td style={{ whiteSpace: "nowrap" }}>{row.kind}</td>
                  <td>{row.what}</td>
                  <td>{row.standing.status === "one_side" && row.waiting ? row.waiting : STANDING[row.standing.status]}</td>
                  <td>
                    {row.standing.at ? new Date(row.standing.at).toLocaleDateString() : "Before dates were kept"}
                    {row.standing.stale && <span className="chip chip-orange">Old, check it</span>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

const withAliases = (name: string, others: string[]) => (others.length ? `${name} (also called ${others.join(", ")})` : name);

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="muted small">{label}</dt>
      <dd className="strong">{value}</dd>
    </div>
  );
}

function OptionCard({ option, recommended }: { option: OptionNumbers; recommended: boolean }) {
  const na = option.key === "leave";
  const npv = option.npv["36"];
  return (
    <div className={`option${recommended ? " option-top" : ""}`}>
      <div className="option-head">
        <h3>{option.label}</h3>
        {recommended && <span className="flag badge">Recommended</span>}
      </div>
      <p className="muted small blurb">{BLURB[option.key]}</p>
      <Line label="Hours freed a month" value={na ? "0" : option.hours_freed === null ? "Unknown" : String(option.hours_freed)} />
      <Line label="Build cost" value={money(option.build_cost)} />
      <Line label="Run cost" value={`${money(option.run_cost)} a month`} />
      {option.key === "full" && (
        <Line label="Cost of its mistakes" value={option.error_cost === null ? "Not measured" : `${money(option.error_cost)} a month`} />
      )}
      <Line
        label="Payback"
        value={na ? "n/a" : option.hours_freed === null ? "Unknown" : option.payback_months ? `${option.payback_months} months` : "Does not pay back"}
      />
      <Line label="Value over 3 years" value={na ? "n/a" : npv === undefined ? "Unknown" : money(npv)} />
      <Line label="Risk score" value={`${option.risk.score}, ${option.risk.label}`} />
    </div>
  );
}

function Line({ label, value }: { label: string; value: string }) {
  return (
    <div className="line">
      <span>{label}</span>
      <span>{value}</span>
    </div>
  );
}
