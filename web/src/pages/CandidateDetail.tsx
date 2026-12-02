import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, type CandidateData, type OptionKey, type OptionNumbers } from "../api";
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

  useEffect(() => {
    setData(null);
    api.candidate(taskId).then(setData).catch((e: Error) => setError(e.message));
  }, [taskId]);

  if (error) return <p className="notice" role="alert">{error}</p>;
  if (!data) return <p className="muted">Loading</p>;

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
        {me?.process.sample && <span className="chip chip-orange">Sample data</span>}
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
    </>
  );
}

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
      <Line label="Hours freed a month" value={option.hours_freed === null ? "Unknown" : String(option.hours_freed)} />
      <Line label="Build cost" value={money(option.build_cost)} />
      <Line label="Run cost" value={`${money(option.run_cost)} a month`} />
      <Line label="Payback" value={na ? "n/a" : option.payback_months ? `${option.payback_months} months` : "Does not pay back"} />
      <Line label="Value over 3 years" value={na || npv === undefined ? "n/a" : money(npv)} />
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
