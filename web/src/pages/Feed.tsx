import { useCallback, useEffect, useRef, useState, type TouchEvent } from "react";
import { ApiError, api, type FeedState } from "../api";
import { useSession } from "../session";
import Landing from "./Landing";

const SWIPE_DISTANCE = 60;

export default function Feed() {
  const { me, refresh, signOut } = useSession();
  if (!me) return null;
  if (me.kind !== "person") return <Landing />;
  return (
    <div className="phone">
      <header className="feed-head">
        <div className="feed-top">
          <span className="brand">Org Atlas</span>
          <span className="muted small">
            {me.name} ·{" "}
            <button type="button" className="link" onClick={() => void signOut()}>
              Sign out
            </button>
          </span>
        </div>
      </header>
      {me.notice_required ? <Notice onRead={refresh} /> : <Cards />}
    </div>
  );
}

/** Shown once, and again whenever the text changes: what this is and how answers are used. */
function Notice({ onRead }: { onRead: () => Promise<void> }) {
  const [text, setText] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    api.notice().then((n) => setText(n.text)).catch((e: Error) => setError(e.message));
  }, []);

  const start = () => api.ackNotice().then(onRead).catch((e: Error) => setError(e.message));

  return (
    <main className="feed-main">
      <article className="card">
        <div className="chips">
          <span className="chip chip-blue">Before you start</span>
        </div>
        <h1>What this is</h1>
        <p className="prose">{text}</p>
        {error && (
          <p className="notice" role="alert">
            {error}
          </p>
        )}
        <div className="spacer" />
      </article>
      <button type="button" className="primary big" disabled={!text} onClick={start}>
        I have read this. Start
      </button>
      <p className="status" />
    </main>
  );
}

function Cards() {
  const [state, setState] = useState<FeedState | null>(null);
  const [status, setStatus] = useState("Swipe or tap to answer");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [text, setText] = useState("");
  const touchStart = useRef<{ x: number; y: number } | null>(null);

  useEffect(() => {
    api.nextCard().then(setState).catch((e: Error) => setError(e.message));
  }, []);

  const card = state?.card ?? null;

  const send = useCallback(
    async (value: boolean | string | null, skip = false) => {
      if (!card || busy) return;
      setBusy(true);
      setError("");
      try {
        const next = await api.answer(card.key, value, skip);
        setState(next);
        setText("");
        setStatus(skip ? "Skipped" : `Saved: ${next.saved}`);
      } catch (e) {
        setError((e as Error).message);
        // A rejected entry (a task name that is too short, say) keeps the card; anything else reloads it.
        if (!(e instanceof ApiError && e.status === 422)) api.nextCard().then(setState).catch(() => undefined);
      } finally {
        setBusy(false);
      }
    },
    [busy, card],
  );

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (!card || (event.target as HTMLElement).tagName === "INPUT") return;
      if (event.key === "ArrowUp") void send(null, true);
      if (card.kind === "yesno") {
        if (event.key === "ArrowRight") void send(true);
        if (event.key === "ArrowLeft") void send(false);
      } else if (card.kind === "pair") {
        if (event.key === "ArrowLeft") void send(card.options[0].value);
        if (event.key === "ArrowRight") void send(card.options[1].value);
      }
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
    <>
      <div className="feed-progress">
        <div className="progress" role="progressbar" aria-valuenow={percent} aria-valuemin={0} aria-valuemax={100}>
          <div style={{ width: `${percent}%` }} />
        </div>
        <span className="muted small">
          {progress.answered_today} of {progress.target} today
        </span>
      </div>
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
              {card.kind === "text" && (
                <form
                  className="options"
                  onSubmit={(e) => {
                    e.preventDefault();
                    void send(text);
                  }}
                >
                  <input
                    aria-label="Name of the task"
                    value={text}
                    maxLength={card.max_length || undefined}
                    onChange={(e) => setText(e.target.value)}
                    placeholder="For example: chase late deliveries"
                  />
                  <button type="submit" className="primary" disabled={busy || !text.trim()}>
                    Add it
                  </button>
                </form>
              )}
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
              {card.why && <p className="why">{card.why}</p>}
              <div className="records">
                <span className="label">Your answer records</span>
                <span>{card.records}</span>
              </div>
            </article>

            {card.kind === "pair" && (
              <div className="yesno">
                {card.options.map((option) => (
                  <button key={option.value} type="button" className="no" disabled={busy} onClick={() => send(option.value)}>
                    {option.label}
                  </button>
                ))}
              </div>
            )}
            {card.kind === "text" && (
              <button type="button" className="primary big ghost" disabled={busy} onClick={() => send(null)}>
                {card.none_label}
              </button>
            )}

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
            {card.kind !== "text" && (
              <button type="button" className="skip" disabled={busy} onClick={() => send(null, true)}>
                <Chevron direction="up" /> Not me, skip
              </button>
            )}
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
    </>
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
