import { useCallback, useEffect, useRef, useState, type TouchEvent } from "react";
import { ApiError, api, type FeedState } from "../api";
import { useSession } from "../session";
import Landing from "./Landing";

const SWIPE_DISTANCE = 60;
const TIMER_STORE = "org-atlas-timer";

/** A clock started on this device. Kept in the browser so closing the page does not lose it. */
type Running = { key: string; startedAt: number; stoppedAt?: number };

function readTimer(): Running | null {
  try {
    const stored = JSON.parse(localStorage.getItem(TIMER_STORE) ?? "null") as Running | null;
    return stored && typeof stored.key === "string" && typeof stored.startedAt === "number" ? stored : null;
  } catch {
    return null;
  }
}

function writeTimer(timer: Running | null) {
  try {
    if (timer) localStorage.setItem(TIMER_STORE, JSON.stringify(timer));
    else localStorage.removeItem(TIMER_STORE);
  } catch {
    // Storage is unavailable: the clock still runs while the page stays open.
  }
}

/** A typed amount as a number, or null while it is not one. Reads "10000", "10,000", "10 000", "10.000" and "1,234.50" or "1.234,50". */
function parseAmount(typed: string): number | null {
  const match = /^(\d{1,3}(?:[ ,.'\u00a0]?\d{3})*)(?:[.,](\d{1,2}))?$/.exec(typed.trim());
  if (!match) return null;
  const value = Number(`${match[1].replace(/\D/g, "")}.${match[2] ?? "0"}`);
  return value > 0 ? value : null;
}

function clock(ms: number): string {
  const seconds = Math.max(0, Math.floor(ms / 1000));
  const hours = Math.floor(seconds / 3600);
  const rest = `${String(Math.floor((seconds % 3600) / 60)).padStart(2, "0")}:${String(seconds % 60).padStart(2, "0")}`;
  return hours ? `${hours}:${rest}` : rest;
}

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
  // Timer cards put off until the person next does the task. Held for this visit only.
  const [later, setLater] = useState<string[]>([]);
  const [running, setRunning] = useState<Running | null>(readTimer);
  const [now, setNow] = useState(Date.now());
  const touchStart = useRef<{ x: number; y: number } | null>(null);

  useEffect(() => {
    const timer = readTimer();
    api
      .nextCard([], timer?.key ?? null)
      .then((next) => {
        // A clock whose card is gone (answered on another device, say) has nothing to save to.
        if (timer && next.card?.key !== timer.key) {
          writeTimer(null);
          setRunning(null);
        }
        setState(next);
      })
      .catch((e: Error) => setError(e.message));
  }, []);

  useEffect(() => {
    if (!running || running.stoppedAt) return;
    setNow(Date.now());
    const tick = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(tick);
  }, [running]);

  const card = state?.card ?? null;
  const timing = card?.kind === "timer" && running?.key === card.key ? running : null;
  const amount = parseAmount(text);

  const stopTimer = () => {
    writeTimer(null);
    setRunning(null);
  };

  const send = useCallback(
    async (value: boolean | string | number | null, skip = false): Promise<"saved" | "refused" | "failed"> => {
      if (!card || busy) return "failed";
      setBusy(true);
      setError("");
      try {
        const next = await api.answer(card.key, value, skip, later);
        setState(next);
        setText("");
        setStatus(skip ? "Skipped" : `Saved: ${next.saved}`);
        return "saved";
      } catch (e) {
        setError((e as Error).message);
        // A rejected entry (a task name that is too short, say) keeps the card; anything else reloads it.
        if (e instanceof ApiError && e.status === 422) return "refused";
        api.nextCard(later, readTimer()?.key ?? null).then(setState).catch(() => undefined);
        return "failed";
      } finally {
        setBusy(false);
      }
    },
    [busy, card, later],
  );

  const startTimer = () => {
    if (!card) return;
    const started = { key: card.key, startedAt: Date.now() };
    writeTimer(started);
    setRunning(started);
    setError("");
    setStatus("Timing. You can close this page; the clock keeps running.");
  };

  const saveTiming = async () => {
    if (!timing) return;
    // Freeze the clock first, so a failed save can be tried again without the time running on.
    const stopped = { ...timing, stoppedAt: timing.stoppedAt ?? Date.now() };
    writeTimer(stopped);
    setRunning(stopped);
    const minutes = Math.round(((stopped.stoppedAt - stopped.startedAt) / 60000) * 100) / 100;
    if ((await send(minutes)) !== "failed") stopTimer(); // saved or refused: this clock is finished
  };

  const showLater = async (keys: string[]) => {
    setLater(keys);
    setError("");
    try {
      setState(await api.nextCard(keys));
      setStatus(keys.length ? "Left for later" : "Swipe or tap to answer");
    } catch (e) {
      setError((e as Error).message);
    }
  };

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (!card || (event.target as HTMLElement).tagName === "INPUT") return;
      if (card.kind === "timer") return; // a timing is started and stopped on purpose, never by a stray key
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
    if (!start || !card || card.kind === "timer") return;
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
                    aria-label="Your answer"
                    value={text}
                    maxLength={card.max_length || undefined}
                    onChange={(e) => setText(e.target.value)}
                    placeholder={card.placeholder || "For example: chase late deliveries"}
                  />
                  <button type="submit" className="primary" disabled={busy || !text.trim()}>
                    Add it
                  </button>
                </form>
              )}
              {card.kind === "number" && (
                <form
                  className="options"
                  onSubmit={(e) => {
                    e.preventDefault();
                    if (amount !== null) void send(amount);
                  }}
                >
                  <input
                    aria-label="The amount"
                    inputMode="decimal"
                    autoComplete="off"
                    value={text}
                    maxLength={20}
                    onChange={(e) => setText(e.target.value)}
                    placeholder={card.placeholder}
                  />
                  <button type="submit" className="primary" disabled={busy || amount === null}>
                    Save it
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
              {timing && (
                <div>
                  <p className="clock" role="timer" aria-label="Time so far">
                    {clock((timing.stoppedAt ?? now) - timing.startedAt)}
                  </p>
                  <p className="muted small clock-note">
                    Started at {new Date(timing.startedAt).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })}
                  </p>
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
            {card.kind === "timer" &&
              (timing ? (
                <div className="timer-actions">
                  <button type="button" className="primary big" disabled={busy} onClick={() => void saveTiming()}>
                    {timing.stoppedAt ? "Save this timing" : "Stop and save"}
                  </button>
                  <button type="button" className="skip" disabled={busy} onClick={stopTimer}>
                    {timing.stoppedAt ? "Discard it" : "Cancel this timing"}
                  </button>
                </div>
              ) : (
                <div className="timer-actions">
                  <button type="button" className="primary big" disabled={busy} onClick={startTimer}>
                    Start timer
                  </button>
                  <button type="button" className="primary big ghost" disabled={busy} onClick={() => void showLater([...later, card.key])}>
                    Later, when I next do it
                  </button>
                  <button type="button" className="skip" disabled={busy} onClick={() => send(null, true)}>
                    Don't ask me to time this
                  </button>
                </div>
              ))}
            {card.kind !== "text" && card.kind !== "timer" && (
              <button type="button" className="skip" disabled={busy} onClick={() => send(null, true)}>
                <Chevron direction="up" /> Not me, skip
              </button>
            )}
          </>
        ) : (
          <article className="card done">
            <h1>{state ? "Nothing waiting for you" : "Loading"}</h1>
            {state && <p>New questions appear here when a colleague's answer touches your work.</p>}
            {state && state.timers_waiting > 0 && (
              <>
                <p>
                  {state.timers_waiting === 1 ? "One timing is" : `${state.timers_waiting} timings are`} waiting for when
                  you next do {state.timers_waiting === 1 ? "that task" : "those tasks"}.
                </p>
                <button type="button" className="primary" onClick={() => void showLater([])}>
                  Show {state.timers_waiting === 1 ? "it" : "them"}
                </button>
              </>
            )}
          </article>
        )}
        <p className="status" role="status">
          {card?.kind === "timer" && status === "Swipe or tap to answer" ? "" : status}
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
