import Link from "next/link";
import { api, type PersonaSummary } from "@/lib/api";

export const revalidate = 60;

export default async function PIListPage({
  searchParams,
}: {
  searchParams: Promise<{ search?: string; min_score?: string }>;
}) {
  const params = await searchParams;
  let personas: PersonaSummary[] = [];
  let error: string | null = null;

  try {
    personas = await api.personas.list({
      search: params.search,
      min_score: params.min_score ? parseInt(params.min_score, 10) : undefined,
      limit: 100,
    });
  } catch (e) {
    error = "Could not reach API. Make sure the FastAPI server is running at localhost:8000.";
  }

  return (
    <div>
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-2xl font-bold text-white">Principal Investigators</h1>
          <p className="text-sm mt-1" style={{ color: "var(--muted)" }}>
            {personas.length} PI{personas.length !== 1 ? "s" : ""} in registry
          </p>
        </div>
        <form className="flex gap-2" method="get">
          <input
            name="search"
            defaultValue={params.search}
            placeholder="Search name or keyword..."
            className="px-3 py-2 rounded text-sm text-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
            style={{ background: "var(--card)", border: "1px solid var(--border)" }}
          />
          <select
            name="min_score"
            defaultValue={params.min_score ?? ""}
            className="px-3 py-2 rounded text-sm text-white focus:outline-none"
            style={{ background: "var(--card)", border: "1px solid var(--border)" }}
          >
            <option value="">All scores</option>
            <option value="70">High match (70+)</option>
            <option value="50">Medium+ (50+)</option>
            <option value="40">Low+ (40+)</option>
          </select>
          <button
            type="submit"
            className="px-4 py-2 rounded text-sm font-medium text-white cursor-pointer"
            style={{ background: "var(--accent)" }}
          >
            Filter
          </button>
        </form>
      </div>

      {error && (
        <div className="mb-6 p-4 rounded border text-sm" style={{ background: "#1e1010", borderColor: "var(--danger)", color: "#fca5a5" }}>
          {error}
        </div>
      )}

      {personas.length === 0 && !error && (
        <div className="text-center py-20" style={{ color: "var(--muted)" }}>
          <p className="text-lg">No PI personas yet.</p>
          <p className="text-sm mt-2">
            Run <code className="bg-gray-800 px-2 py-1 rounded">python scripts/test_phase4.py</code> to seed the first PI.
          </p>
        </div>
      )}

      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
        {personas.map((pi) => (
          <Link
            key={pi.pi_id}
            href={`/pi/${pi.pi_id}`}
            className="block rounded-lg p-5 hover:border-indigo-500 transition-colors"
            style={{ background: "var(--card)", border: "1px solid var(--border)" }}
          >
            <div className="flex items-start justify-between gap-2">
              <div className="min-w-0">
                <h2 className="font-semibold text-white truncate">{pi.name}</h2>
                <p className="text-xs mt-0.5" style={{ color: "var(--muted)" }}>
                  {pi.department} &bull; {pi.institution.replace("Washington University in St. Louis", "WashU")}
                </p>
              </div>
              {pi.paper_count_last_90d > 0 && (
                <span className="text-xs px-2 py-0.5 rounded-full flex-shrink-0" style={{ background: "#1e2a1e", color: "var(--success)" }}>
                  {pi.paper_count_last_90d} papers/90d
                </span>
              )}
            </div>

            {pi.research_focus.length > 0 && (
              <p className="text-xs mt-3 line-clamp-2" style={{ color: "var(--muted)" }}>
                {pi.research_focus.join(" · ")}
              </p>
            )}

            <div className="flex flex-wrap gap-1 mt-3">
              {pi.keywords.slice(0, 4).map((kw) => (
                <span
                  key={kw}
                  className="text-xs px-2 py-0.5 rounded-full"
                  style={{ background: "#1e1f3a", color: "#a5b4fc" }}
                >
                  {kw}
                </span>
              ))}
              {pi.keywords.length > 4 && (
                <span className="text-xs px-2 py-0.5 rounded-full" style={{ background: "#1e1f3a", color: "#6366f1" }}>
                  +{pi.keywords.length - 4}
                </span>
              )}
            </div>

            {pi.updated_at && (
              <p className="text-xs mt-3" style={{ color: "var(--muted)" }}>
                Updated {new Date(pi.updated_at).toLocaleDateString()}
              </p>
            )}
          </Link>
        ))}
      </div>
    </div>
  );
}
