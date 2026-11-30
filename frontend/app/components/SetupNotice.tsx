export function SetupNotice() {
  return (
    <main className="shell">
      <section className="panel setup-card">
        <p className="eyebrow">Setup required</p>
        <h1>Connect ClientPortal authentication</h1>
        <p className="muted">
          Add the Clerk publishable key and API URL to the frontend environment, and configure the Clerk
          issuer, JWKS URL, and secret key on the backend. See the environment examples and project README.
        </p>
      </section>
    </main>
  );
}
