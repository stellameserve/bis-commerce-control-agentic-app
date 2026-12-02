import type { DetailPanel } from "../panelStore";

export default function DetailCard({ panel }: { panel: DetailPanel }): React.ReactElement {
  return (
    <section className="card">
      <header className="card-head">
        <h2>{panel.title}</h2>
        <p>{panel.subtitle}</p>
      </header>

      {panel.chips.length > 0 ? (
        <div className="chip-row">
          {panel.chips.map((chip) => (
            <span className="chip" key={chip}>
              {chip}
            </span>
          ))}
        </div>
      ) : null}

      <dl className="detail-rows">
        {panel.rows.map((row) => (
          <div className="detail-row" key={row.label}>
            <dt>{row.label}</dt>
            <dd>{row.value}</dd>
          </div>
        ))}
      </dl>

      {panel.body ? <div className="detail-body">{panel.body}</div> : null}

      {panel.links.length > 0 ? (
        <div className="link-row">
          {panel.links.map((link) => (
            <a key={link.href} href={link.href} target="_blank" rel="noreferrer noopener">
              {link.label}
            </a>
          ))}
        </div>
      ) : null}
    </section>
  );
}
