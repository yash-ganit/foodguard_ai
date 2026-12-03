import { useState } from "react";

export default function LoginPage({ onLogin, sessionExpired }) {
  const [apiKey, setApiKey] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  async function submit(event) {
    event.preventDefault();
    setSubmitting(true);
    setError("");
    try {
      await onLogin(apiKey.trim());
    } catch (loginError) {
      setError(
        loginError.status === 401
          ? "That API key was rejected. Use the demo key shown below."
          : loginError.message,
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="login-page">
      <section className="login-card" aria-labelledby="login-heading">
        <p className="eyebrow">FOOD SAFETY OPERATIONS</p>
        <h1 className="login-title">FoodGuard</h1>
        <p className="login-subtitle">
          Inspection follow-up workflow. Sign in to continue.
        </p>

        {sessionExpired && (
          <p className="error" role="alert">
            Your session ended because the API rejected the stored key. Sign
            in again.
          </p>
        )}

        <form className="login-form" onSubmit={submit}>
          <label>
            API key
            <input
              type="password"
              required
              autoFocus
              placeholder="foodguard-demo"
              value={apiKey}
              onChange={(event) => setApiKey(event.target.value)}
            />
          </label>

          {error && (
            <p className="error" role="alert">
              {error}
            </p>
          )}

          <button className="primary-action login-submit" type="submit" disabled={submitting}>
            {submitting ? "Signing in…" : "Sign in"}
          </button>
        </form>

        <p className="login-demo-hint">
          Demo key: <code>foodguard-demo</code>
        </p>

        <ul className="login-meta">
          <li>Supervisor</li>
          <li>Databricks Gold</li>
          <li>Lakebase</li>
        </ul>
      </section>
    </main>
  );
}
