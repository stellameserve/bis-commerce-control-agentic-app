interface SignInGateProps {
  hidden: boolean;
  busy: boolean;
  message: string | null;
  inFrame: boolean;
  onSignIn: () => void;
}

export default function SignInGate({
  hidden,
  busy,
  message,
  inFrame,
  onSignIn,
}: SignInGateProps): React.ReactElement {
  return (
    <div className="gate" hidden={hidden}>
      <div className="gate-card">
        <p className="gate-kicker">BIS / EXPORT ADMINISTRATION REGULATIONS</p>
        <h1>Commerce Export Controls</h1>
        <p className="gate-lede">
          An agentic map of the Commerce Control List and the Commerce Country Chart. Sign in
          with your ArcGIS account to load the map and the assistants.
        </p>

        {inFrame ? (
          <p className="gate-error">
            ArcGIS will not render its sign-in page inside a frame. Open{" "}
            <strong>http://localhost:5173</strong> in a real browser tab.
          </p>
        ) : null}

        {message ? <p className="gate-error">{message}</p> : null}

        <button type="button" className="gate-button" onClick={onSignIn} disabled={busy || inFrame}>
          {busy ? "Signing in…" : "Sign in with ArcGIS"}
        </button>

        <p className="gate-foot">
          Not legal advice. Licence exceptions, de minimis rules and end-use controls (EAR parts
          744, 746 and 764) are not applied.
        </p>
      </div>
    </div>
  );
}
