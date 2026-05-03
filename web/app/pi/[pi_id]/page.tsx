import Link from "next/link";
import { notFound } from "next/navigation";
import { api } from "@/lib/api";

export const revalidate = 60;

function ScoreBadge({ score }: { score: number }) {
  const color =
    score >= 70 ? "#10b981" : score >= 50 ? "#f59e0b" : score >= 30 ? "#6366f1" : "#6b7280";
  const bg =
    score >= 70 ? "#052e16" : score >= 50 ? "#1c1108" : score >= 30 ? "#1e1f3a" : "#1a1a1a";
  return (
    <span
      className="inline-flex items-center px-3 py-1 rounded-full text-sm font-bold"
      style={{ background: bg, color }}
    >
      {score}
    </span>
  );
}

export default async function PIDetailPage({
  params,
}: {
  params: Promise<{ pi_id: string }>;
}) {
  const { pi_id } = await params;

  let persona;
  let match;
  try {
    persona = await api.personas.get(pi_id);
  } catch {
    notFound();
  }

  try {
    match = await api.matches.get(pi_id);
  } catch {
    // no match score yet
  }

  return (
    <div className="max-w-4xl">
      <div className="mb-6">
        <Link href="/" className="text-sm hover:text-white" style={{ color: "var(--muted)" }}>
          ← All PIs
        </Link>
      </div>

      {/* Header */}
      <div
        className="rounded-xl p-6 mb-6"
        style={{ background: "var(--card)", border: "1px solid var(--border)" }}
      >
        <div className="flex items-start justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold text-white">{persona.name}</h1>
            <p className="text-sm mt-1" style={{ color: "var(--muted)" }}>
              {persona.department} &bull; {persona.institution}
            </p>
            {persona.notes && (
              <p className="text-sm mt-3 text-gray-300 max-w-2xl">{persona.notes}</p>
            )}
          </div>
          {match && (
            <div className="text-center flex-shrink-0">
              <p className="text-xs mb-1" style={{ color: "var(--muted)" }}>Match Score</p>
              <ScoreBadge score={match.match_score} />
              <p className="text-xs mt-1 capitalize" style={{ color: "var(--muted)" }}>
                {match.priority} priority
              </p>
            </div>
          )}
        </div>

        <div className="flex flex-wrap gap-1 mt-4">
          {persona.keywords.map((kw) => (
            <span
              key={kw}
              className="text-xs px-2 py-0.5 rounded-full"
              style={{ background: "#1e1f3a", color: "#a5b4fc" }}
            >
              {kw}
            </span>
          ))}
        </div>

        <div className="grid grid-cols-3 gap-4 mt-4 text-sm">
          <div>
            <p className="text-xs" style={{ color: "var(--muted)" }}>Papers (90d)</p>
            <p className="font-semibold text-white">{persona.paper_count_last_90d}</p>
          </div>
          <div>
            <p className="text-xs" style={{ color: "var(--muted)" }}>Collab Score</p>
            <p className="font-semibold text-white">{persona.collab_openness_score.toFixed(1)} / 10</p>
          </div>
          <div>
            <p className="text-xs" style={{ color: "var(--muted)" }}>Last Updated</p>
            <p className="font-semibold text-white">
              {persona.updated_at ? new Date(persona.updated_at).toLocaleDateString() : "—"}
            </p>
          </div>
        </div>
      </div>

      <div className="grid md:grid-cols-2 gap-6 mb-6">
        {/* Research Focus */}
        <Section title="Research Focus">
          <ul className="space-y-1">
            {persona.research_focus.map((f) => (
              <li key={f} className="text-sm text-gray-300 flex gap-2">
                <span style={{ color: "var(--accent)" }}>▸</span> {f}
              </li>
            ))}
          </ul>
        </Section>

        {/* Methods */}
        <Section title="Methods & Techniques">
          <div className="flex flex-wrap gap-1">
            {persona.methods.map((m) => (
              <span
                key={m}
                className="text-xs px-2 py-1 rounded"
                style={{ background: "#0f1a2e", color: "#93c5fd" }}
              >
                {m}
              </span>
            ))}
          </div>
        </Section>

        {/* Funding */}
        <Section title="Funding Signals">
          <div className="flex flex-wrap gap-1">
            {persona.funding_signals.length > 0 ? (
              persona.funding_signals.map((f) => (
                <span
                  key={f}
                  className="text-xs px-2 py-1 rounded"
                  style={{ background: "#1a1e0a", color: "#a3e635" }}
                >
                  {f}
                </span>
              ))
            ) : (
              <p className="text-sm" style={{ color: "var(--muted)" }}>None identified</p>
            )}
          </div>
        </Section>

        {/* Current Projects */}
        {persona.current_projects.length > 0 && (
          <Section title="Inferred Current Projects">
            <ul className="space-y-1">
              {persona.current_projects.map((p) => (
                <li key={p} className="text-sm text-gray-300">
                  · {p}
                </li>
              ))}
            </ul>
          </Section>
        )}
      </div>

      {/* Match detail */}
      {match && (
        <div
          className="rounded-xl p-6 mb-6"
          style={{ background: "var(--card)", border: "1px solid var(--border)" }}
        >
          <h2 className="font-semibold text-white mb-3">NTH Collaboration Analysis</h2>
          <p className="text-sm text-gray-300 mb-4">{match.rationale}</p>

          <div className="mb-4">
            <p className="text-xs mb-2" style={{ color: "var(--muted)" }}>Recommended NTH Services</p>
            <div className="flex flex-wrap gap-2">
              {match.top_services.map((s) => (
                <span
                  key={s}
                  className="text-xs px-3 py-1 rounded-full font-medium"
                  style={{ background: "#1e1f3a", color: "#818cf8" }}
                >
                  {s}
                </span>
              ))}
            </div>
          </div>

          {match.next_action && (
            <div className="p-3 rounded text-sm" style={{ background: "#0f1a0f", color: "#4ade80" }}>
              <span className="font-medium">Next action:</span> {match.next_action}
            </div>
          )}

          {match.email_draft && (
            <details className="mt-4">
              <summary className="text-sm cursor-pointer font-medium" style={{ color: "var(--accent)" }}>
                View draft outreach email
              </summary>
              <pre
                className="mt-3 text-xs p-4 rounded overflow-x-auto whitespace-pre-wrap"
                style={{ background: "#0d0d0d", color: "#d1d5db", border: "1px solid var(--border)" }}
              >
                {match.email_draft}
              </pre>
            </details>
          )}
        </div>
      )}

      {/* Recent Papers */}
      {persona.raw_papers_snapshot.length > 0 && (
        <Section title="Recent Publications">
          <ul className="space-y-3">
            {persona.raw_papers_snapshot.map((p, i) => (
              <li key={i} className="text-sm">
                {p.link ? (
                  <a
                    href={p.link}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="font-medium leading-snug text-[#c7d2fe] transition-colors hover:text-[#818cf8]"
                  >
                    {p.title}
                    <span className="ml-1 text-xs opacity-50">↗</span>
                  </a>
                ) : (
                  <span className="text-gray-300 leading-snug">{p.title}</span>
                )}
                {p.pubdate && (
                  <p className="text-xs mt-0.5" style={{ color: "var(--muted)" }}>
                    {p.pubdate}
                    {p.pmid && (
                      <>
                        {" · "}
                        {p.link ? (
                          <a
                            href={p.link}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="hover:underline"
                            style={{ color: "var(--muted)" }}
                          >
                            PMID: {p.pmid}
                          </a>
                        ) : (
                          <span>PMID: {p.pmid}</span>
                        )}
                      </>
                    )}
                  </p>
                )}
              </li>
            ))}
          </ul>
        </Section>
      )}
    </div>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div
      className="rounded-xl p-5"
      style={{ background: "var(--card)", border: "1px solid var(--border)" }}
    >
      <h2 className="text-sm font-semibold text-white mb-3">{title}</h2>
      {children}
    </div>
  );
}
