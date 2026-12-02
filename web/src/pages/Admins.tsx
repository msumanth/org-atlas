import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Navigate } from "react-router-dom";
import { api, type Administrator } from "../api";
import { useSession } from "../session";

export default function Admins() {
  const { me } = useSession();
  const [admins, setAdmins] = useState<Administrator[] | null>(null);
  const [name, setName] = useState("");
  const [fresh, setFresh] = useState<{ name: string; token: string } | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(
    () =>
      api
        .admins()
        .then((d) => setAdmins(d.admins))
        .catch((e: Error) => setError(e.message)),
    [],
  );
  useEffect(() => {
    if (me?.owner) void load();
  }, [load, me?.owner]);

  if (me && !me.owner) return <Navigate to="/map" replace />;
  if (!admins) return error ? <p className="notice" role="alert">{error}</p> : <p className="muted">Loading</p>;

  const add = async (event: FormEvent) => {
    event.preventDefault();
    setError("");
    try {
      const { token } = await api.addAdmin(name);
      setFresh({ name: name.trim(), token });
      setName("");
      await load();
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const remove = async (id: number) => {
    setError("");
    try {
      await api.removeAdmin(id);
      await load();
    } catch (e) {
      setError((e as Error).message);
    }
  };

  return (
    <>
      <header className="page-head">
        <div>
          <span className="muted small">Oversight</span>
          <h1>Administrators</h1>
          <p className="muted lede">
            Give each administrator their own token, so the change log shows who did what and one person can be removed
            without changing everyone's sign-in. Only you, signed in with the main token, can add or remove them.
          </p>
        </div>
      </header>

      {error && <p className="notice" role="alert">{error}</p>}

      <form className="panel pad" onSubmit={add}>
        <h2>Add an administrator</h2>
        <div className="row">
          <label className="field inline">
            <span>Name</span>
            <input value={name} onChange={(e) => setName(e.target.value)} placeholder="For example: Dana Whitfield" />
          </label>
          <button type="submit" className="primary" disabled={name.trim().length < 2}>
            Create token
          </button>
        </div>
        {fresh && (
          <div role="status">
            <p className="strong">Token for {fresh.name}. It is shown only now, so pass it on before leaving this page.</p>
            <div className="link-box">
              <input readOnly value={fresh.token} aria-label={`Token for ${fresh.name}`} onFocus={(e) => e.target.select()} />
              <button type="button" onClick={() => void navigator.clipboard?.writeText(fresh.token)}>
                Copy
              </button>
            </div>
          </div>
        )}
      </form>

      <section className="panel">
        {admins.length === 0 ? (
          <p className="muted pad-x">No other administrators yet. You are the only one.</p>
        ) : (
          <div className="scroll-x">
            <table className="wide">
              <thead>
                <tr>
                  <th scope="col">Name</th>
                  <th scope="col">Added</th>
                  <th scope="col">Access</th>
                  <th scope="col">
                    <span className="sr-only">Action</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {admins.map((a) => (
                  <tr key={a.id}>
                    <td className="strong">{a.name}</td>
                    <td>{new Date(a.created).toLocaleDateString()}</td>
                    <td>{a.active ? "Can sign in" : "Removed"}</td>
                    <td>
                      {a.active && (
                        <button type="button" className="danger" onClick={() => void remove(a.id)}>
                          Remove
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
