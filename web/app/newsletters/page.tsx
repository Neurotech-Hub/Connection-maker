import Link from "next/link";
import { api, type NewsletterMeta } from "@/lib/api";

export const revalidate = 60;

export default async function NewslettersPage() {
  let newsletters: NewsletterMeta[] = [];
  let error: string | null = null;

  try {
    newsletters = await api.newsletters.list();
  } catch {
    error = "Could not load newsletters. Make sure the API is running.";
  }

  return (
    <div>
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-white">Weekly Newsletters</h1>
        <p className="text-sm mt-1" style={{ color: "var(--muted)" }}>
          {newsletters.length} newsletter{newsletters.length !== 1 ? "s" : ""} generated
        </p>
      </div>

      {error && (
        <div className="mb-6 p-4 rounded border text-sm" style={{ background: "#1e1010", borderColor: "#ef4444", color: "#fca5a5" }}>
          {error}
        </div>
      )}

      {newsletters.length === 0 && !error && (
        <div className="text-center py-20" style={{ color: "var(--muted)" }}>
          <p className="text-lg">No newsletters yet.</p>
          <p className="text-sm mt-2">
            Trigger via <code className="bg-gray-800 px-2 py-1 rounded">POST /api/run/newsletter</code> or wait for Monday&apos;s cron job.
          </p>
        </div>
      )}

      <div className="space-y-3">
        {newsletters.map((n) => (
          <Link
            key={n.id}
            href={`/newsletters/${n.id}`}
            className="flex items-center justify-between px-5 py-4 rounded-xl hover:border-indigo-500 transition-colors"
            style={{ background: "var(--card)", border: "1px solid var(--border)" }}
          >
            <div>
              <p className="font-medium text-white">
                Week of {n.week_of ? new Date(n.week_of).toLocaleDateString("en-US", { month: "long", day: "numeric", year: "numeric" }) : "—"}
              </p>
              <p className="text-xs mt-0.5" style={{ color: "var(--muted)" }}>
                Generated {n.generated_at ? new Date(n.generated_at).toLocaleString() : "—"}
              </p>
            </div>
            <div className="flex items-center gap-3">
              {n.sent_at ? (
                <span className="text-xs px-2 py-0.5 rounded-full" style={{ background: "#052e16", color: "#10b981" }}>
                  Sent
                </span>
              ) : (
                <span className="text-xs px-2 py-0.5 rounded-full" style={{ background: "#1a1a1a", color: "#6b7280" }}>
                  Not sent
                </span>
              )}
              <span className="text-xs" style={{ color: "var(--accent)" }}>View →</span>
            </div>
          </Link>
        ))}
      </div>
    </div>
  );
}
