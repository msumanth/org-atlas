import { useCallback, useEffect, useState } from "react";
import { api, type AiData, type AiWording } from "../api";

const STATUS: Record<AiWording["status"], { text: string; style: string }> = {
  proposed: { text: "Waiting for you", style: "flag-dashed" },
  approved: { text: "In use", style: "status-confirmed" },
  rejected: { text: "Rejected", style: "flag-plain" },
  failed_check: { text: "May change the meaning", style: "flag-solid" },
};

export default function AiPage() {
  const [data, setData] = useState<AiData | null>(null);
  const [taskId, setTaskId] = useState("");
  const [busy, setBusy] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const load = useCallback(
    () =>
      api
        .ai()
        .then((d) => {
          setData(d);
          setTaskId((current) => current || d.tasks[0]?.id || "");
        })
        .catch((e: Error) => setError(e.message)),
    [],
  );
  useEffect(() => {
    void load();
  }, [load]);

  if (!data) return error ? <p className="notice" role="alert">{error}</p> : <p className="muted">Loading</p>;

  const run = async (label: string, work: () => Promise<string>) => {
    setBusy(label);
    setError("");
    setMessage("");
    try {
      const done = await work();
      await load(); // show the refreshed lists before saying it is done
      setMessage(done);
    } catch (e) {
      await load();
      setError((e as Error).message);
    } finally {
      setBusy("");
    }
  };

  const propose = (ids: string[]) =>
    run("wording", async () => {
      let proposed = 0;
      let failed = 0;
      for (const [index, id] of ids.entries()) {
        setBusy(`wording ${index + 1} of ${ids.length}`);
        const counts = await api.proposeWording(id);
        proposed += counts.proposed;
        failed += counts.failed_check;
      }
      return `${proposed} wordings proposed${failed ? `, ${failed} set aside because they may change the meaning` : ""}.`;
    });

  const decide = (keys: string[], decision: "approved" | "rejected") =>
    run("deciding", async () => {
      const { changed } = await api.decideWording(keys, decision);
      return `${changed} ${decision}.`;
    });

  const waiting = data.wording.filter((w) => w.status === "proposed").map((w) => w.key);
  const off = !data.configured || busy !== "";

  return (
    <>
      <header className="page-head">
        <div>
          <span className="muted small">Set up</span>
          <h1>Language model</h1>
          <p className="muted lede">
            Optional. A model can propose friendlier wording for cards, suggest task names that may be the same work,
            and draft an automation outline. A person decides in every case.
          </p>
        </div>
      </header>

      <section className="panel pad">
        <h2>Connection</h2>
        {data.configured ? (
          <p>
            Using <span className="strong">{data.model}</span> ({data.provider}). Requests go to{" "}
            <span className="strong">{data.sent_to}</span>.
          </p>
        ) : (
          <>
            <p>No model is connected, so the buttons on this page are off. Everything else works without one.</p>
            {data.problem && <p className="notice">{data.problem}</p>}
            <p className="muted small">
              To connect one, set ORG_ATLAS_AI_PROVIDER (anthropic or openai), ORG_ATLAS_AI_MODEL and ORG_ATLAS_AI_KEY
              where the API runs. For a model on your own machine, use openai with ORG_ATLAS_AI_BASE_URL pointing at
              it. The README has examples.
            </p>
          </>
        )}
        <p className="muted small">
          What is sent: task, role, department and system names, the card texts, and combined answers. Never people's
          names, their links, or who answered what. Task names that staff typed in are sent as written.
        </p>
      </section>

      {error && <p className="notice" role="alert">{error}</p>}
      {message && <p className="muted" role="status">{message}</p>}

      <section className="panel pad">
        <h2>Card wording</h2>
        <p className="muted small">
          The model proposes a wording for each card about a task. Nothing reaches a respondent until you approve it.
          For yes-or-no cards a second check asks whether "yes" still means the same; a wording that fails cannot be
          approved.
        </p>
        <div className="row">
          <label className="field inline">
            <span>Task</span>
            <select value={taskId} onChange={(e) => setTaskId(e.target.value)}>
              {data.tasks.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.name}
                </option>
              ))}
            </select>
          </label>
          <button type="button" disabled={off || !taskId} onClick={() => propose([taskId])}>
            {busy.startsWith("wording") ? `Working: ${busy}` : "Propose wording for this task"}
          </button>
          <button type="button" disabled={off} onClick={() => propose(data.tasks.map((t) => t.id))}>
            Propose for every task
          </button>
          <button type="button" className="primary" disabled={busy !== "" || waiting.length === 0} onClick={() => decide(waiting, "approved")}>
            Approve all {waiting.length} waiting
          </button>
        </div>
        {data.wording.length > 0 && (
          <div className="scroll-x">
            <table className="wide">
              <thead>
                <tr>
                  <th scope="col">Task</th>
                  <th scope="col">Wording</th>
                  <th scope="col">Status</th>
                  <th scope="col">Decide</th>
                </tr>
              </thead>
              <tbody>
                {data.wording.map((w) => (
                  <tr key={w.key}>
                    <td>{w.task}</td>
                    <td>
                      <div className="two-texts">
                        <span className="strong">{w.text}</span>
                        <span className="muted small">Was: {w.original}</span>
                      </div>
                    </td>
                    <td>
                      <span className={`flag ${STATUS[w.status].style}`}>{STATUS[w.status].text}</span>
                    </td>
                    <td>
                      <div className="row">
                        {w.status !== "approved" && w.status !== "failed_check" && (
                          <button type="button" disabled={busy !== ""} onClick={() => decide([w.key], "approved")}>
                            Approve
                          </button>
                        )}
                        {w.status !== "rejected" && (
                          <button type="button" disabled={busy !== ""} onClick={() => decide([w.key], "rejected")}>
                            Reject
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="panel pad">
        <h2>Names that may be the same work</h2>
        <p className="muted small">
          Word-matching misses pairs like "PO" and "purchase order". The model can suggest more. A suggestion only
          makes the usual question appear in the feed of the people who do either task; they give the answer.
        </p>
        <div className="row">
          <button
            type="button"
            disabled={off}
            onClick={() =>
              run("pairs", async () => {
                const { added } = await api.suggestPairs();
                return added === 1 ? "1 new pair suggested." : `${added} new pairs suggested.`;
              })
            }
          >
            {busy === "pairs" ? "Looking" : "Look for pairs"}
          </button>
        </div>
        {data.pairs.length > 0 && (
          <div className="scroll-x">
            <table className="wide">
              <thead>
                <tr>
                  <th scope="col">One name</th>
                  <th scope="col">The other</th>
                  <th scope="col">The model's reason</th>
                  <th scope="col">Where it stands</th>
                  <th scope="col" />
                </tr>
              </thead>
              <tbody>
                {data.pairs.map((p) => (
                  <tr key={`${p.a}=${p.b}`}>
                    <td>{p.a_name}</td>
                    <td>{p.b_name}</td>
                    <td>{p.reason}</td>
                    <td>{p.state}</td>
                    <td>
                      {p.status === "suggested" && p.state === "Being asked" && (
                        <button
                          type="button"
                          disabled={busy !== ""}
                          onClick={() => run("dismiss", async () => ((await api.dismissPair(p.a, p.b)).dismissed ? "Dismissed." : ""))}
                        >
                          Do not ask
                        </button>
                      )}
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
