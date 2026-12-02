import { useCallback, useEffect, useState } from "react";
import { api, type PeopleData } from "../api";

const day = (iso: string | null) => (iso ? new Date(iso).toLocaleDateString() : "");

export default function People() {
  const [data, setData] = useState<PeopleData | null>(null);
  const [notice, setNotice] = useState("");
  const [links, setLinks] = useState<Record<string, string>>({});
  const [message, setMessage] = useState("");
  const [asking, setAsking] = useState("");
  const [done, setDone] = useState("");
  const [error, setError] = useState("");

  const load = useCallback(
    () =>
      api
        .people()
        .then((d) => {
          setData(d);
          setNotice((current) => current || (d.notice_is_placeholder ? "" : d.notice));
        })
        .catch((e: Error) => setError(e.message)),
    [],
  );
  useEffect(() => {
    void load();
  }, [load]);

  if (!data) return error ? <p className="notice" role="alert">{error}</p> : <p className="muted">Loading</p>;

  const saveNotice = async () => {
    setError("");
    try {
      await api.setNotice(notice);
      setMessage("Notice saved. Everyone will be shown it before their next question.");
      await load();
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const makeLink = async (personId: string) => {
    setError("");
    try {
      const { token } = await api.makeLink(personId);
      setLinks((all) => ({ ...all, [personId]: `${window.location.origin}/join/${token}` }));
      await load();
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const forget = async (personId: string, name: string) => {
    setError("");
    try {
      const result = await api.forgetPerson(personId);
      setAsking("");
      setLinks(({ [personId]: _gone, ...rest }) => rest);
      setDone(
        `Deleted ${result.answers_deleted} answers from ${name} and took them out of ${result.places_in_the_map_changed} places in the map. Their link no longer works.`,
      );
      await load();
    } catch (e) {
      setError((e as Error).message);
    }
  };

  return (
    <>
      <header className="page-head">
        <div>
          <span className="muted small">Set up</span>
          <h1>People and links</h1>
          <p className="muted lede">
            Each person answers through a link that is theirs alone. A link is shown once, when you create it; replacing
            it signs that person out. Anyone can ask for a copy of what they answered, or to have it deleted: deleting
            also takes their answers out of the map and the numbers.
          </p>
        </div>
      </header>

      {error && <p className="notice" role="alert">{error}</p>}
      {done && <p className="panel pad" role="status">{done}</p>}

      <section className="panel pad">
        <h2>What people are told first</h2>
        <p className="muted small">
          Shown to each person before their first question, and again whenever you change it. Say what the tool is for
          and how answers will be used.
        </p>
        {data.notice_is_placeholder && (
          <p className="notice">Nothing has been written yet. Write this before sending any links.</p>
        )}
        <label className="field">
          <span>Notice</span>
          <textarea rows={5} value={notice} onChange={(e) => setNotice(e.target.value)} />
        </label>
        <div className="row">
          <button type="button" className="primary" disabled={!notice.trim() || notice === data.notice} onClick={saveNotice}>
            Save notice
          </button>
          {message && <span className="muted small" role="status">{message}</span>}
        </div>
      </section>

      <section className="panel">
        <div className="scroll-x">
          <table className="wide">
            <thead>
              <tr>
                <th scope="col">Person</th>
                <th scope="col">Department</th>
                <th scope="col">Read the notice</th>
                <th scope="col">Answers</th>
                <th scope="col">Last answer</th>
                <th scope="col">Link</th>
                <th scope="col">Their answers</th>
              </tr>
            </thead>
            <tbody>
              {data.people.map((p) => (
                <tr key={p.id}>
                  <td>
                    <span className="strong">{p.name}</span>
                    <br />
                    <span className="muted small">{p.role}</span>
                  </td>
                  <td>{p.department}</td>
                  <td>{p.read_notice ? "Yes" : "Not yet"}</td>
                  <td>{p.answers}</td>
                  <td>{day(p.last_answer) || "None"}</td>
                  <td>
                    {links[p.id] ? (
                      <div className="link-box">
                        <input readOnly value={links[p.id]} aria-label={`Link for ${p.name}`} onFocus={(e) => e.target.select()} />
                        <button type="button" onClick={() => void navigator.clipboard?.writeText(links[p.id])}>
                          Copy
                        </button>
                      </div>
                    ) : (
                      <div className="row">
                        <button type="button" onClick={() => makeLink(p.id)}>
                          {p.link_created ? "Replace link" : "Create link"}
                        </button>
                        {p.link_created && <span className="muted small">Created {day(p.link_created)}</span>}
                      </div>
                    )}
                  </td>
                  <td>
                    {asking === p.id ? (
                      <div className="row">
                        <span className="small">Delete everything {p.name} answered? This cannot be undone.</span>
                        <button type="button" className="danger" onClick={() => void forget(p.id, p.name)}>
                          Delete
                        </button>
                        <button type="button" onClick={() => setAsking("")}>
                          Keep
                        </button>
                      </div>
                    ) : (
                      <div className="row">
                        <a className="button" href={api.personDataUrl(p.id)} download>
                          Download
                        </a>
                        <button type="button" disabled={p.answers === 0 && !p.link_created} onClick={() => setAsking(p.id)}>
                          Delete
                        </button>
                      </div>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}
