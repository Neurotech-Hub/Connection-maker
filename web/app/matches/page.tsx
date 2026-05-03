import Link from "next/link";
import { api, type MatchWithName } from "@/lib/api";

export const revalidate = 60;

function ScoreBar({ score }: { score: number }) {
  const color = score >= 70 ? "#10b981" : score >= 50 ? "#f59e0b" : score >= 30 ? "#6366f1" : "#6b7280";
  return (
    <div className="flex items-center gap-3">
      <div className="flex-1 h-2 rounded-full" style={{ background: "var(--border)" }}>
        <div
          className="h-2 rounded-full transition-all"
          style={{ width: `${score}%`, background: color }}
        />
      </div>
      <span className="text-sm font-bold w-8 text-right" style={{ color }}>
        {score}
      </span>
    </div>
  );
}

const PRIORITY_COLORS: Record<string, { bg: string; text: string }> = {
  high: { bg: "#052e16", text: "#10b981" },
  medium: { bg: "#1c1108", text: "#f59e0b" },
  low: { bg: "#1a1a1a", text: "#6b7280" },
};

export default async function MatchesPage() {
  let matches: MatchWithName[] = [];
  let error: string | null = null;

  try {
    matches = await api.matches.list();
  } catch {
    error = "Could not load match scores. Make sure the API is running.";
  }

  const high = matches.filter((m) => m.match_score >= 70);
  const medium = matches.filter((m) => m.match_score >= 40 && m.match_score < 70);
  const low = matches.filter((m) => m.match_score < 40);

  return (
    <div>
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-white">PI Match Leaderboard</h1>
        <p className="text-sm mt-1" style={{ color: "var(--muted)" }}>
          {matches.length} PIs scored · {high.length} high priority
        </p>
      </div>

      {error && (
        <div className="mb-6 p-4 rounded border text-sm" style={{ background: "#1e1010", borderColor: "#ef4444", color: "#fca5a5" }}>
          {error}
        </div>
      )}

      {matches.length === 0 && !error && (
        <div className="text-center py-20" style={{ color: "var(--muted)" }}>
          <p className="text-lg">No match scores yet.</p>
          <p className="text-sm mt-2">
            Trigger relevancy scoring via <code className="bg-gray-800 px-2 py-1 rounded">POST /api/run/relevancy</code>
          </p>
        </div>
      )}

      {[
        { label: "High Priority", items: high, color: "#10b981" },
        { label: "Medium Priority", items: medium, color: "#f59e0b" },
        { label: "Low Priority", items: low, color: "#6b7280" },
      ].map(({ label, items, color }) =>
        items.length > 0 ? (
          <div key={label} className="mb-8">
            <h2 className="text-sm font-semibold mb-3 flex items-center gap-2" style={{ color }}>
              <span
                className="inline-block w-2 h-2 rounded-full"
                style={{ background: color }}
              />
              {label} ({items.length})
            </h2>
            <div
              className="rounded-xl overflow-hidden"
              style={{ border: "1px solid var(--border)" }}
            >
              {items.map((m, i) => {
                const pc = PRIORITY_COLORS[m.priority] ?? PRIORITY_COLORS.low;
                return (
                  <Link
                    key={m.pi_id}
                    href={`/pi/${m.pi_id}`}
                    className="flex items-center gap-4 px-5 py-4 hover:bg-white/5 transition-colors"
                    style={{
                      background: i % 2 === 0 ? "var(--card)" : "color-mix(in srgb, var(--card) 80%, transparent)",
                      borderBottom: i < items.length - 1 ? "1px solid var(--border)" : "none",
                    }}
                  >
                    <span className="text-sm font-medium w-6 text-center" style={{ color: "var(--muted)" }}>
                      {i + 1}
                    </span>
                    <div className="flex-1 min-w-0">
                      <p className="font-medium text-white truncate">{m.name}</p>
                      <p className="text-xs truncate" style={{ color: "var(--muted)" }}>
                        {m.institution.replace("Washington University in St. Louis", "WashU")}
                      </p>
                    </div>
                    <div className="w-48 hidden md:block">
                      <ScoreBar score={m.match_score} />
                    </div>
                    <div className="flex flex-wrap gap-1 max-w-[200px] hidden lg:flex">
                      {m.top_services.slice(0, 2).map((s) => (
                        <span
                          key={s}
                          className="text-xs px-2 py-0.5 rounded-full"
                          style={{ background: "#1e1f3a", color: "#a5b4fc" }}
                        >
                          {s.length > 20 ? s.slice(0, 20) + "…" : s}
                        </span>
                      ))}
                    </div>
                    <span
                      className="text-xs px-2 py-0.5 rounded-full capitalize"
                      style={{ background: pc.bg, color: pc.text }}
                    >
                      {m.priority}
                    </span>
                  </Link>
                );
              })}
            </div>
          </div>
        ) : null
      )}
    </div>
  );
}
