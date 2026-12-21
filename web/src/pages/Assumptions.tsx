import { useEffect, useState, type ReactNode } from "react";
import { api, type Assumptions, type AssumptionsData } from "../api";

type OptionKey = "full" | "assist";
const OPTION_NAMES: Record<OptionKey, string> = { full: "Fully automate", assist: "AI-assist with review" };

export default function AssumptionsPage() {
  const [data, setData] = useState<AssumptionsData | null>(null);
  const [form, setForm] = useState<Assumptions | null>(null);
  const [rates, setRates] = useState<Record<string, string>>({});
  const [signer, setSigner] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const show = (d: AssumptionsData) => {
    setData(d);
    setForm(structuredClone(d.assumptions));
    setRates(Object.fromEntries(d.roles.map((r) => [r.id, r.hourly_rate === null ? "" : String(r.hourly_rate)])));
  };

  useEffect(() => {
    api.assumptions().then(show).catch((e: Error) => setError(e.message));
  }, []);

  if (!data || !form) return error ? <p className="notice" role="alert">{error}</p> : <p className="muted">Loading</p>;

  const setOption = (key: OptionKey, field: keyof Assumptions["options"]["full"], value: number) =>
    setForm({ ...form, options: { ...form.options, [key]: { ...form.options[key], [field]: value } } });
  const setTop = (field: Exclude<keyof Assumptions, "options" | "currency">, value: number) => setForm({ ...form, [field]: value });

  const save = async () => {
    setError("");
    setMessage("");
    try {
      const cleanRates = Object.fromEntries(
        Object.entries(rates).map(([id, text]) => [id, text.trim() === "" ? null : Number(text)]),
      );
      if (Object.values(cleanRates).some((n) => n !== null && Number.isNaN(n))) throw new Error("Rates must be numbers.");
      show(await api.saveAssumptions(form, cleanRates));
      setMessage("Saved. Any earlier sign-off has been cleared, because the numbers changed.");
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const signOff = async () => {
    setError("");
    try {
      show(await api.signoff(signer));
      setSigner("");
      setMessage("Sign-off recorded.");
    } catch (e) {
      setError((e as Error).message);
    }
  };

  return (
    <>
      <header className="page-head">
        <div>
          <span className="muted small">Set up</span>
          <h1>Assumptions</h1>
          <p className="muted lede">
            Every payback and risk figure rests on these. They start as placeholders; nothing has been measured in a
            shadow run.
          </p>
        </div>
      </header>

      {error && <p className="notice" role="alert">{error}</p>}

      <section className="panel pad">
        <h2>What each option costs and frees</h2>
        <div className="form-grid cols-4">
          <span />
          <span className="label">Share of hours freed (%)</span>
          <span className="label">Build cost, one time</span>
          <span className="label">Run cost, per month</span>
          {(["full", "assist"] as OptionKey[]).map((key) => (
            <Row key={key} label={OPTION_NAMES[key]}>
              <Num label={`${OPTION_NAMES[key]}: share freed`} value={Math.round(form.options[key].share_freed * 100)} onChange={(n) => setOption(key, "share_freed", n / 100)} />
              <Num label={`${OPTION_NAMES[key]}: build cost`} value={form.options[key].build_cost} onChange={(n) => setOption(key, "build_cost", n)} />
              <Num label={`${OPTION_NAMES[key]}: run cost`} value={form.options[key].run_cost} onChange={(n) => setOption(key, "run_cost", n)} />
            </Row>
          ))}
        </div>
      </section>

      <section className="panel pad">
        <h2>Rules for the recommendation</h2>
        <div className="form-grid cols-2">
          <Field label="Yearly discount rate (%)" hint="Used for the value-over-time figure.">
            <Num label="Discount rate" value={Math.round(form.annual_discount_rate * 100)} onChange={(n) => setTop("annual_discount_rate", n / 100)} />
          </Field>
          <Field label="Leave as is below this score" hint="Automation score, 0 to 100.">
            <Num label="Leave-as-is score" value={form.score_leave_below} onChange={(n) => setTop("score_leave_below", n)} />
          </Field>
          <Field label="Consider full automation from this score" hint="Also needs mistakes to be easy to spot.">
            <Num label="Full-automation score" value={form.score_full_from} onChange={(n) => setTop("score_full_from", n)} />
          </Field>
          <Field label="Full automation only under this risk score" hint="Severity × occurrence × detection.">
            <Num label="Risk limit" value={form.risk_full_below} onChange={(n) => setTop("risk_full_below", n)} />
          </Field>
          <Field label="Cards per person per day" hint="The target shown in the feed.">
            <Num label="Daily target" value={form.daily_target} onChange={(n) => setTop("daily_target", n)} />
          </Field>
          <Field label="Working hours in a month" hint="One full-time person. The time people give is checked against it.">
            <Num label="Working hours in a month" value={form.working_hours_per_month} onChange={(n) => setTop("working_hours_per_month", n)} />
          </Field>
          <Field label="A fact is old after this many days" hint="Counted from when it was last said or agreed. Old facts are flagged, not asked again.">
            <Num label="Days until a fact is old" value={form.stale_after_days} onChange={(n) => setTop("stale_after_days", n)} />
          </Field>
          <Field label="Currency label" hint="Shown beside sign-off limits, for example EUR. The same currency as the rates below.">
            <input
              type="text"
              maxLength={8}
              aria-label="Currency label"
              value={form.currency}
              onChange={(e) => setForm({ ...form, currency: e.target.value })}
            />
          </Field>
        </div>
      </section>

      <section className="panel pad">
        <h2>Loaded cost per hour, by role</h2>
        <p className="muted small">Salary plus benefits and overhead. A role with no rate gets no payback figure.</p>
        <div className="form-grid cols-2">
          {data.roles.map((role) => (
            <Field key={role.id} label={role.name} hint={`${role.people} ${role.people === 1 ? "person" : "people"}`}>
              <input
                type="number"
                min={0}
                step="any"
                aria-label={`Hourly rate for ${role.name}`}
                value={rates[role.id] ?? ""}
                onChange={(e) => setRates({ ...rates, [role.id]: e.target.value })}
              />
            </Field>
          ))}
        </div>
      </section>

      <div className="row">
        <button type="button" className="primary" onClick={save}>
          Save assumptions
        </button>
        <button type="button" onClick={() => setForm(structuredClone(data.defaults))}>
          Fill in the placeholder defaults
        </button>
        {message && <span className="muted small" role="status">{message}</span>}
      </div>

      <section className="panel pad">
        <h2>Finance sign-off</h2>
        {data.signoff ? (
          <p>
            Signed off by <span className="strong">{data.signoff.name}</span> on{" "}
            {new Date(data.signoff.at).toLocaleDateString()}. Saving any change above clears this.
          </p>
        ) : (
          <p className="muted">Not signed off. Each recommendation shows this check as waiting until it is.</p>
        )}
        <div className="row">
          <label className="field inline">
            <span>Name of the person signing off</span>
            <input value={signer} onChange={(e) => setSigner(e.target.value)} />
          </label>
          <button type="button" disabled={!signer.trim()} onClick={signOff}>
            Record sign-off
          </button>
        </div>
      </section>
    </>
  );
}

function Num({ label, value, onChange }: { label: string; value: number; onChange: (n: number) => void }) {
  return (
    <input
      type="number"
      min={0}
      step="any"
      aria-label={label}
      value={Number.isFinite(value) ? value : ""}
      onChange={(e) => onChange(e.target.value === "" ? NaN : Number(e.target.value))}
    />
  );
}

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <>
      <span className="strong">{label}</span>
      {children}
    </>
  );
}

function Field({ label, hint, children }: { label: string; hint: string; children: ReactNode }) {
  return (
    <div className="field">
      <span>{label}</span>
      {children}
      <span className="muted small">{hint}</span>
    </div>
  );
}
