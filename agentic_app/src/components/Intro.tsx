import { useEffect, useState } from "react";
import { loadIntroFacts, type IntroFacts } from "../provenance";

interface IntroProps {
  onProceed: () => void;
}

export default function Intro({ onProceed }: IntroProps): React.ReactElement {
  const [facts, setFacts] = useState<IntroFacts>({
    issueDate: null,
    eccns: null,
    destinations: null,
    determinations: null,
  });

  useEffect(() => {
    let cancelled = false;
    void loadIntroFacts().then((next) => {
      if (!cancelled) setFacts(next);
    });
    return () => {
      cancelled = true;
    };
  }, []);

  const figures = [
    { value: facts.eccns, label: "ECCN entries" },
    { value: facts.destinations, label: "Destinations" },
    { value: facts.determinations, label: "Licence determinations" },
  ].filter((figure) => figure.value);

  return (
    <div className="intro">
      <div className="intro-inner">
        <div className="intro-titleline">
          <h1>Commerce Export Controls</h1>
          <span className="demo-badge">Demo only</span>
        </div>
        <p className="intro-lede">
          A map of specific goods, software, and technology subject to export licensing authority
          under the US EAR.
        </p>

        <div className="intro-body">
          <section>
            <h2>What these controls are</h2>
            <p>
              The Bureau of Industry and Security administers the Export Administration
              Regulations. The <strong>Commerce Control List</strong> classifies an item under an
              Export Control Classification Number and names the reasons it is controlled. The{" "}
              <strong>Commerce Country Chart</strong> then says which destinations require a
              licence for each of those reasons.
            </p>
          </section>

          <section>
            <h2>What you can ask</h2>
            <ul className="intro-prompts">
              <li>What countries need an 0A501?</li>
              <li>How many countries require NS2?</li>
              <li>Which destinations are embargoed?</li>
              <li>Which ECCNs can use licence exception GBS?</li>
            </ul>
            <p>
              The assistant filters the map, charts the counts, and opens the underlying entry
              beside it.
            </p>
          </section>
        </div>

        {figures.length > 0 ? (
          <dl className="intro-figures">
            {figures.map((figure) => (
              <div key={figure.label}>
                <dt>{figure.value}</dt>
                <dd>{figure.label}</dd>
              </div>
            ))}
          </dl>
        ) : null}

        <button type="button" className="intro-proceed" onClick={onProceed}>
          Proceed
        </button>

        <p className="intro-foot">
          <strong>Not legal advice.</strong> Licence exceptions, de minimis rules and end-use or
          end-user controls (EAR parts 744, 746 and 764) are not applied.{" "}
          {facts.issueDate ? <>Built from the eCFR as of {facts.issueDate}. </> : null}
          <a href="https://www.bis.gov/regulations/ear" target="_blank" rel="noreferrer noopener">
            Bureau of Industry and Security
          </a>
        </p>
      </div>
    </div>
  );
}
