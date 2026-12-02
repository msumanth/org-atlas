import { useEffect, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api } from "../api";
import { useSession } from "../session";

/** Where a personal link lands: trade the link's token for a session, then go to the feed. */
export default function Join() {
  const { token = "" } = useParams();
  const { refresh } = useSession();
  const navigate = useNavigate();
  const [error, setError] = useState("");
  const started = useRef(false);

  useEffect(() => {
    if (started.current) return;
    started.current = true;
    api
      .join(token)
      .then(refresh)
      .then(() => navigate("/feed", { replace: true }))
      .catch((e: Error) => setError(e.message));
  }, [token, refresh, navigate]);

  return (
    <div className="phone">
      <main className="feed-main center">
        <article className="card done">
          <span className="brand">Org Atlas</span>
          {error ? (
            <>
              <h1>This link did not work</h1>
              <p>{error}</p>
            </>
          ) : (
            <h1>Signing you in</h1>
          )}
        </article>
      </main>
    </div>
  );
}
