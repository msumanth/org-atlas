import { Link } from "react-router-dom";

export default function Landing() {
  return (
    <div className="phone">
      <main className="feed-main center">
        <article className="card done">
          <span className="brand">Org Atlas</span>
          <h1>Open your personal link to start</h1>
          <p>You should have been sent a link that is yours alone. Open it on this device and you will come straight to your questions.</p>
          <p className="muted small">
            Running the pilot? <Link to="/admin">Sign in as an administrator</Link>.
          </p>
        </article>
      </main>
    </div>
  );
}
