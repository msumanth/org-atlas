import { useCallback, useEffect, useRef, useState, type TouchEvent } from "react";
import { Link } from "react-router-dom";
import { api, type FeedState, type PersonInfo } from "../api";

const SWIPE_DISTANCE = 60;

export default function Feed() {
  const [people, setPeople] = useState<PersonInfo[]>([]);
  // ?person=<id> picks who is answering; otherwise the last choice is remembered.
  const [personId, setPersonId] = useState(
    () => new URLSearchParams(window.location.search).get("person") ?? localStorage.getItem("org-atlas-person") ?? "",
  );
  const [state, setState] = useState<FeedState | null>(null);
  const [status, setStatus] = useState("Swipe or tap to answer");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const touchStart = useRef<{ x: number; y: number } | null>(null);

  useEffect(() => {
    api
      .people()
      .then((list) => {
        setPeople(list);
        setPersonId((current) => (list.some((p) => p.id === current) ? current : (list[0]?.id ?? "")));
      })
      .catch((e: Error) => setError(e.message));
  }, []);

  useEffect(() => {
    if (!personId) return;
    localStorage.setItem("org-atlas-person", personId);
    setStatus("Swipe or tap to answer");
    api.nextCard(personId).then(setState).catch((e: Error) => setError(e.message));
  }, [personId]);

  const card = state?.card ?? null;

  const send = useCallback(
    async (value: boolean | string | null, skip = false) => {
      if (!card || busy) return;
      setBusy(true);
      setError("");
      try {
        const next = await api.answer(personId, card.key, value, skip);
        setState(next);
        setStatus(skip ? "Skipped" : `Saved: ${next.saved}`);
      } catch (e) {
        setError((e as Error).message);
        api.nextCard(personId).then(setState).catch(() => undefined);
      } finally {
        setBusy(false);
      }
    },
    [busy, card, personId],
  );

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (!card || (event.target as HTMLElement).tagName === "SELECT") return;
      if (event.key === "ArrowUp") void send(null, true);
      if (card.kind !== "yesno") return;
      if (event.key === "ArrowRight") void send(true);
      if (event.key === "ArrowLeft") void send(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [card, send]);

  const onTouchEnd = (event: TouchEvent) => {
    const start = touchStart.current;
    touchStart.current = null;
    if (!start || !card) return;
    const touch = event.changedTouches[0];
    const dx = touch.clientX - start.x;
    const dy = touch.clientY - start.y;
    if (-dy > SWIPE_DISTANCE && Math.abs(dy) > Math.abs(dx)) void send(null, true);
    else if (card.kind === "yesno" && Math.abs(dx) > SWIPE_DISTANCE && Math.abs(dx) > Math.abs(dy)) void send(dx > 0);
  };

  const progress = state?.progress ?? { answered_today: 0, target: 20 };
  const percent = Math.min(100, Math.round((progress.answered_today / progress.target) * 100));

  return (
    <div className="phone">
      <header className="feed-head">
        <div className="feed-top">
          <span className="brand">Org Atlas</span>
          <span className="muted small">
            {progress.answered_today} of {progress.target} today
          </span>
        </div>
        <div className="progress" role="progressbar" aria-valuenow={percent} aria-valuemin={0} aria-valuemax={100}>
          <div style={{ width: `${percent}%` }} />
        </div>
        <label className="who">
          <span className="muted small">Answering as</span>
          <select value={personId} onChange={(e) => setPersonId(e.target.value)}>
            {people.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}, {p.role}
              </option>
            ))}
          </select>
        </label>
      </header>

      <main className="feed-main">
        {error && (
          <p className="notice" role="alert">
            {error}
          </p>
        )}
        {card ? (
          <>
            <article
              className="card"
              onTouchStart={(e) => (touchStart.current = { x: e.touches[0].clientX, y: e.touches[0].clientY })}
              onTouchEnd={onTouchEnd}
            >
              <div className="chips">
                <span className="chip chip-blue">{card.chip}</span>
                <span className="chip">{card.tag}</span>
              </div>
              <p className="muted small">{card.source}</p>
              <h1>{card.question}</h1>
              <p>{card.hint}</p>
              {card.kind === "select" && (
                <div className="options">
                  {card.options.map((option) => (
                    <button key={option.value} type="button" disabled={busy} onClick={() => send(option.value)}>
                      {option.label}
                    </button>
                  ))}
                </div>
              )}
              <div className="spacer" />
              <div className="records">
                <span className="label">Your answer records</span>
                <span>{card.records}</span>
              </div>
            </article>

            {card.kind === "yesno" && (
              <div className="yesno">
                <button type="button" className="no" disabled={busy} onClick={() => send(false)}>
                  <Chevron direction="left" /> No
                </button>
                <button type="button" className="yes" disabled={busy} onClick={() => send(true)}>
                  Yes <Chevron direction="right" />
                </button>
              </div>
            )}
            <button type="button" className="skip" disabled={busy} onClick={() => send(null, true)}>
              <Chevron direction="up" /> Not me, skip
            </button>
          </>
        ) : (
          <article className="card done">
            <h1>{state ? "Nothing waiting for you" : "Loading"}</h1>
            {state && <p>New questions appear here when a colleague's answer touches your work.</p>}
          </article>
        )}
        <p className="status" role="status">
          {status}
        </p>
      </main>

      <nav className="feed-nav" aria-label="Main">
        <Link to="/feed" aria-current="page">
          Feed
        </Link>
        <Link to="/map">Process map</Link>
        <Link to="/candidates">Candidates</Link>
      </nav>
    </div>
  );
}

function Chevron({ direction }: { direction: "left" | "right" | "up" }) {
  const path = { left: "M15 6l-6 6 6 6", right: "M9 6l6 6-6 6", up: "M6 15l6-6 6 6" }[direction];
  return (
    <svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
      <path d={path} />
    </svg>
  );
}
