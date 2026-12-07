import { useEffect, useState, type FormEvent } from "react";
import { ApiError, api, type ImportFields, type ImportKind, type ImportResult } from "../api";
import { useSession } from "../session";

const KINDS: { kind: ImportKind; title: string; help: string; required: boolean }[] = [
  { kind: "org_chart", title: "Org chart", help: "One row per person: who they are, their role and department.", required: true },
  { kind: "event_log", title: "Event log", help: "One row per step someone did in a system, with a case id and a time. Tasks, volumes and the order of work come from this. If it also has a start time for each step, how long the step takes is measured from it.", required: false },
  { kind: "sop_tasks", title: "Procedures list", help: "Tasks no system logs, and the role that does each.", required: false },
  { kind: "loaded_cost", title: "Loaded cost", help: "Cost per hour for each role. Can also be typed in on the Assumptions page.", required: false },
];

// Other names real exports use for each field, to guess the mapping.
const ALSO_CALLED: Record<string, string[]> = {
  person_id: ["person id", "employee id", "emp id", "user id", "id", "email"],
  name: ["name", "full name", "employee name"],
  role: ["role", "job title", "title", "position"],
  department: ["department", "dept", "team", "function"],
  hourly_rate: ["hourly rate", "rate", "loaded rate", "cost per hour"],
  case_id: ["case id", "case", "ticket", "order id", "request id"],
  activity: ["activity", "step", "event", "action", "task"],
  user: ["user", "who", "performed by", "actor", "resource", "employee id"],
  timestamp: ["timestamp", "time", "when", "date", "datetime", "completed at", "end time", "finished at", "end"],
  started_at: ["started at", "start time", "start", "started", "opened at", "begin", "start timestamp"],
  system: ["system", "app", "application", "tool", "source"],
  task: ["task", "activity", "procedure", "step"],
  frequency: ["frequency", "how often"],
};

const tidy = (text: string) => text.toLowerCase().replace(/[_\-\s]+/g, " ").trim();

/** The column names on a CSV's first line. Handles quoted names. */
function headerOf(firstLine: string): string[] {
  const names: string[] = [];
  let current = "";
  let quoted = false;
  for (const ch of firstLine.replace(/^﻿/, "")) {
    if (ch === '"') quoted = !quoted;
    else if (ch === "," && !quoted) {
      names.push(current.trim());
      current = "";
    } else current += ch;
  }
  names.push(current.trim());
  return names.filter(Boolean);
}

function guess(field: string, columns: string[]): string {
  const wanted = [field.replace(/_/g, " "), ...(ALSO_CALLED[field] ?? [])];
  return columns.find((c) => wanted.includes(tidy(c))) ?? "";
}

type Chosen = { file: File; columns: string[]; mapping: Record<string, string> };

export default function ImportPage() {
  const { me, refresh } = useSession();
  const [fields, setFields] = useState<ImportFields | null>(null);
  const [chosen, setChosen] = useState<Partial<Record<ImportKind, Chosen>>>({});
  const [name, setName] = useState("");
  const [dayFirst, setDayFirst] = useState(false);
  const [agreed, setAgreed] = useState(false);
  const [mode, setMode] = useState<"update" | "replace">("update");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<ImportResult | null>(null);
  const [errors, setErrors] = useState<string[]>([]);

  useEffect(() => {
    api.importFields().then(setFields).catch((e: Error) => setErrors([e.message]));
  }, []);

  if (!fields) return errors.length ? <p className="notice" role="alert">{errors[0]}</p> : <p className="muted">Loading</p>;

  const pick = async (kind: ImportKind, file: File | undefined) => {
    setResult(null);
    if (!file) {
      setChosen(({ [kind]: _removed, ...rest }) => rest);
      return;
    }
    const firstLine = (await file.slice(0, 65536).text()).split(/\r?\n/)[0] ?? "";
    const columns = headerOf(firstLine);
    const mapping = Object.fromEntries(fields[kind].map((f) => [f.field, guess(f.field, columns)]));
    setChosen((all) => ({ ...all, [kind]: { file, columns, mapping } }));
  };

  const remap = (kind: ImportKind, field: string, column: string) =>
    setChosen((all) => {
      const current = all[kind];
      return current ? { ...all, [kind]: { ...current, mapping: { ...current.mapping, [field]: column } } } : all;
    });

  const unmapped = KINDS.flatMap(({ kind, title }) =>
    chosen[kind] ? fields[kind].filter((f) => f.required && !chosen[kind]!.mapping[f.field]).map((f) => `${title}: ${f.field.replace(/_/g, " ")}`) : [],
  );
  const ready =
    Boolean(chosen.org_chart) && name.trim() !== "" && (mode === "update" || agreed) && unmapped.length === 0 && !busy;

  const finish = async (run: () => Promise<ImportResult>) => {
    setBusy(true);
    setErrors([]);
    setResult(null);
    try {
      setResult(await run());
      setAgreed(false);
      await refresh();
    } catch (e) {
      setErrors(e instanceof ApiError && e.errors.length ? e.errors : [(e as Error).message]);
    } finally {
      setBusy(false);
    }
  };

  const submit = (event: FormEvent) => {
    event.preventDefault();
    const form = new FormData();
    form.set("process_name", name);
    form.set("dayfirst", String(dayFirst));
    form.set("mode", mode);
    const mapping: Record<string, Record<string, string>> = {};
    for (const { kind } of KINDS) {
      const c = chosen[kind];
      if (!c) continue;
      form.set(kind, c.file);
      mapping[kind] = c.mapping;
    }
    form.set("mapping", JSON.stringify(mapping));
    void finish(() => api.importRecords(form));
  };

  return (
    <form className="stack-lg" onSubmit={submit}>
      <header className="page-head">
        <div>
          <span className="muted small">Set up</span>
          <h1>Import records</h1>
          <p className="muted lede">
            Load a real process from CSV exports. For each file, say which of its columns holds each thing. Nothing is
            changed unless every file reads cleanly.
          </p>
        </div>
      </header>

      <section className="panel pad">
        <label className="field">
          <span>Name of the process</span>
          <input value={name} onChange={(e) => setName(e.target.value)} placeholder="For example: Hire to onboard" />
        </label>
      </section>

      {KINDS.map(({ kind, title, help, required }) => {
        const c = chosen[kind];
        return (
          <section className="panel pad" key={kind}>
            <h2>
              {title} {required ? <span className="chip chip-blue">Required</span> : <span className="chip">Optional</span>}
            </h2>
            <p className="muted small">{help}</p>
            <input type="file" accept=".csv,text/csv" aria-label={`${title} file`} onChange={(e) => void pick(kind, e.target.files?.[0])} />
            {c && (
              <div className="form-grid cols-2">
                {fields[kind].map((f) => (
                  <label className="field" key={f.field}>
                    <span>
                      {f.field.replace(/_/g, " ")}
                      {f.required ? "" : " (optional)"}
                    </span>
                    <select value={c.mapping[f.field]} onChange={(e) => remap(kind, f.field, e.target.value)}>
                      <option value="">{f.required ? "Choose a column" : "Not in this file"}</option>
                      {c.columns.map((col) => (
                        <option key={col} value={col}>
                          {col}
                        </option>
                      ))}
                    </select>
                  </label>
                ))}
              </div>
            )}
            {kind === "event_log" && c && (
              <label className="check-row">
                <input type="checkbox" checked={dayFirst} onChange={(e) => setDayFirst(e.target.checked)} />
                Dates are written day first (31/12/2026)
              </label>
            )}
          </section>
        );
      })}

      <section className="panel pad">
        <h2>What to do with what is there</h2>
        <fieldset className="choices">
          <legend className="sr-only">Update or start again</legend>
          <label className="choice">
            <input type="radio" name="mode" checked={mode === "update"} onChange={() => setMode("update")} />
            <span>
              <span className="strong">Update {me?.process.name}</span>
              <span className="muted small">
                For a newer export of the same process. Volumes, roles and new tasks are refreshed. Every answer,
                personal link and task people added is kept. People and tasks missing from the new files are kept too,
                and listed so you can check them.
              </span>
            </span>
          </label>
          <label className="choice">
            <input type="radio" name="mode" checked={mode === "replace"} onChange={() => setMode("replace")} />
            <span>
              <span className="strong">Start again</span>
              <span className="muted small">
                For a different process. Deletes the current graph and every answer and personal link collected for it.
                This cannot be undone.
              </span>
            </span>
          </label>
        </fieldset>
        <label className="check-row">
          <input type="checkbox" checked={agreed} onChange={(e) => setAgreed(e.target.checked)} />
          I understand that starting again, or loading the sample, deletes the current graph, answers and links
        </label>
        {unmapped.length > 0 && <p className="muted small">Still to choose: {unmapped.join("; ")}.</p>}
        <div className="row">
          <button type="submit" className="primary" disabled={!ready}>
            {busy ? "Importing" : mode === "update" ? "Import and update" : "Import and start again"}
          </button>
          <button type="button" disabled={!agreed || busy} onClick={() => void finish(api.loadSample)}>
            Load the invented sample instead
          </button>
        </div>
      </section>

      {errors.length > 0 && (
        <section className="notice" role="alert">
          <p className="strong">Nothing was changed. Fix these and try again:</p>
          <ul>
            {errors.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
        </section>
      )}

      {result && (
        <section className="panel pad" role="status">
          <h2>Imported</h2>
          <p>
            {result.summary.people} people, {result.summary.roles} roles, {result.summary.tasks} tasks,{" "}
            {result.summary.systems} systems, and {result.summary.handoffs_from_records} handoffs found in the log.
          </p>
          {result.summary.tasks_with_logged_time > 0 && (
            <p>
              The log has start and finish times for {result.summary.tasks_with_logged_time} tasks, so their time is
              measured rather than asked.
            </p>
          )}
          {result.summary.answers_kept !== undefined && (
            <p>
              Updated in place: {result.summary.new_tasks} new tasks, {result.summary.new_people} new people, and all{" "}
              {result.summary.answers_kept} answers kept.
            </p>
          )}
          {result.warnings.length > 0 && (
            <>
              <p className="strong">Worth checking:</p>
              <ul>
                {result.warnings.map((line) => (
                  <li key={line}>{line}</li>
                ))}
              </ul>
            </>
          )}
          <p className="muted small">Next: write the notice and create links on the People and links page.</p>
        </section>
      )}
    </form>
  );
}
