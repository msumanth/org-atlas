import { useEffect, useState } from "react";
import { api, type GuideStep } from "../api";
import { useSession } from "../session";

const NOTE: Record<string, string> = { one_side: " (one side says so)" };

export default function Guide() {
  const { me } = useSession();
  const [steps, setSteps] = useState<GuideStep[] | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api.guide().then((d) => setSteps(d.steps)).catch((e: Error) => setError(e.message));
  }, []);

  if (error) return <p className="notice" role="alert">{error}</p>;
  if (!steps) return <p className="muted">Loading</p>;

  return (
    <>
      <header className="page-head">
        <div>
          <span className="muted small">How the work is done</span>
          <h1>{me?.process.name}</h1>
          <p className="muted lede">
            Each step in the order the work flows, built from system records and from what the people who do the work
            said. This is the page someone outside the team follows for a walkthrough.
          </p>
        </div>
        <div className="row no-print">
          {me?.process.sample && <span className="chip chip-orange">Sample data</span>}
          <button type="button" onClick={() => window.print()}>
            Print
          </button>
          <a className="button" href="/api/guide.md" download>
            Download
          </a>
        </div>
      </header>

      {steps.map((step, index) => (
        <section className="guide-step" key={step.id}>
          <h2>
            {index + 1}. {step.name}
          </h2>
          {step.also_called.length > 0 && <span className="muted small">Also called: {step.also_called.join(", ")}</span>}
          <dl>
            <dt>Who</dt>
            <dd>
              {step.roles.join(" and ") || "Nobody recorded"} ({step.department})
              {step.only_one_person && <span className="warn"> Only one person can do this.</span>}
            </dd>
            <dt>Where</dt>
            <dd>{step.system ?? "Not recorded"}</dd>
            <dt>How often</dt>
            <dd>
              {step.frequency}
              {step.minutes_per_run ? `, about ${step.minutes_per_run} minutes each time` : ""}
            </dd>
            {step.comes_from.length > 0 && (
              <>
                <dt>Starts when it arrives from</dt>
                <dd>{step.comes_from.map((c) => c.task + (NOTE[c.status] ?? "")).join(", ")}</dd>
              </>
            )}
            <dt>Then</dt>
            <dd>
              {step.goes_to.length > 0
                ? "It goes to " + step.goes_to.map((c) => c.task + (NOTE[c.status] ?? "")).join(", ")
                : step.ends_here
                  ? "The work ends here"
                  : "Nobody has said where it goes next"}
            </dd>
            {(step.sign_off_required || step.needs_judgment) && (
              <>
                <dt>Note</dt>
                <dd>
                  {[step.sign_off_required && "A named person has to sign this off", step.needs_judgment && "It usually needs a judgment call"]
                    .filter(Boolean)
                    .join(". ")}
                </dd>
              </>
            )}
            {step.goes_wrong.length > 0 && (
              <>
                <dt>When it has gone wrong</dt>
                <dd>{step.goes_wrong.join(", ")}</dd>
              </>
            )}
          </dl>
        </section>
      ))}
    </>
  );
}
