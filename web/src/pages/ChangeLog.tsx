import { useEffect, useState } from "react";
import { api, type AuditRow } from "../api";

const words = (key: string) => key.replace(/_/g, " ");

function show(value: unknown): string {
  if (value === null || value === undefined) return "none";
  if (Array.isArray(value)) return value.map(show).join(", ");
  if (typeof value === "object") {
    return Object.entries(value as Record<string, unknown>)
      .map(([k, v]) => `${words(k)}: ${Array.isArray(v) && v.length === 2 ? `${show(v[0])} to ${show(v[1])}` : show(v)}`)
      .join("; ");
  }
  return String(value);
}

export default function ChangeLog() {
  const [rows, setRows] = useState<AuditRow[] | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api
      .audit()
      .then((d) => setRows(d.entries))
      .catch((e: Error) => setError(e.message));
  }, []);

  if (error) return <p className="notice" role="alert">{error}</p>;
  if (!rows) return <p className="muted">Loading</p>;

  return (
    <>
      <header className="page-head">
        <div>
          <span className="muted small">Oversight</span>
          <h1>Change log</h1>
          <p className="muted lede">
            Everything administrators have changed, newest first. It records who and what, never a token or a
            personal link. Answers people give in the feed are not listed here; they are in the map.
          </p>
        </div>
      </header>

      <section className="panel">
        {rows.length === 0 ? (
          <p className="muted pad-x">Nothing yet.</p>
        ) : (
          <div className="scroll-x">
            <table className="wide">
              <thead>
                <tr>
                  <th scope="col">When</th>
                  <th scope="col">Who</th>
                  <th scope="col">What</th>
                  <th scope="col">Details</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r, i) => (
                  <tr key={`${r.at}-${i}`}>
                    <td className="nowrap">{new Date(r.at).toLocaleString()}</td>
                    <td className="strong">{r.actor}</td>
                    <td>{r.action.charAt(0).toUpperCase() + r.action.slice(1)}</td>
                    <td>
                      <ul className="detail-list">
                        {Object.entries(r.detail).map(([k, v]) => (
                          <li key={k}>
                            {words(k)}: {show(v)}
                          </li>
                        ))}
                      </ul>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </>
  );
}
