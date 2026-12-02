import { useEffect, useRef, useState } from "react";

export interface BootStage {
  id: string;
  label: string;
  detail: string;
  done: boolean;
}

const LEAVE_MS = 520;
/** Long enough for the stages to be read rather than flash past. */
const MIN_VISIBLE_MS = 2600;

function CheckIcon(): React.ReactElement {
  return (
    <svg viewBox="0 0 16 16" width="13" height="13" aria-hidden="true" focusable="false">
      <path
        d="M3.5 8.4 6.6 11.5 12.5 4.9"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

interface SplashProps {
  active: boolean;
  stages: BootStage[];
}

export default function Splash({ active, stages }: SplashProps): React.ReactElement | null {
  const [mounted, setMounted] = useState(active);
  const [leaving, setLeaving] = useState(false);
  const timer = useRef<number | undefined>(undefined);
  const shownAt = useRef<number>(Date.now());

  useEffect(() => {
    if (active) {
      window.clearTimeout(timer.current);
      if (!mounted) shownAt.current = Date.now();
      setMounted(true);
      setLeaving(false);
      return;
    }
    if (!mounted) return;

    const held = Date.now() - shownAt.current;
    const wait = Math.max(0, MIN_VISIBLE_MS - held);
    timer.current = window.setTimeout(() => {
      setLeaving(true);
      timer.current = window.setTimeout(() => setMounted(false), LEAVE_MS);
    }, wait);
    return () => window.clearTimeout(timer.current);
  }, [active, mounted]);

  if (!mounted) return null;

  const done = stages.filter((stage) => stage.done).length;

  return (
    <div className={`splash${leaving ? " is-leaving" : ""}`} role="status" aria-live="polite">
      <div className="splash-inner">
        <div className="splash-titleline">
          <h1>Commerce Export Controls</h1>
          <span className="demo-badge">Demo only</span>
        </div>
        <p className="splash-description">
          A map of specific goods, software, and technology subject to export licensing authority
          under the US EAR
        </p>

        <ol className="splash-stages">
          {stages.map((stage, index) => (
            <li
              key={stage.id}
              className={stage.done ? "is-done" : "is-pending"}
              style={{ animationDelay: `${index * 70}ms` }}
            >
              <span className="splash-mark" aria-hidden="true">
                {stage.done ? <CheckIcon /> : <i />}
              </span>
              <span className="splash-stage-label">{stage.label}</span>
              <span className="splash-stage-detail">{stage.detail}</span>
            </li>
          ))}
        </ol>

        <div className="splash-progress" aria-hidden="true">
          <div style={{ transform: `scaleX(${stages.length ? done / stages.length : 0})` }} />
        </div>

        <p className="splash-foot">
          Not legal advice. Licence exceptions, de minimis rules and end-use controls (EAR parts
          744, 746 and 764) are not applied.
        </p>
      </div>
    </div>
  );
}
