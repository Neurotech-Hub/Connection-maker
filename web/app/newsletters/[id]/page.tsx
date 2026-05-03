import Link from "next/link";
import { notFound } from "next/navigation";
import { api } from "@/lib/api";

export const revalidate = 60;

export default async function NewsletterDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;

  let newsletter;
  try {
    newsletter = await api.newsletters.get(id);
  } catch {
    notFound();
  }

  return (
    <div className="max-w-3xl">
      <div className="mb-6 flex items-center justify-between">
        <Link href="/newsletters" className="text-sm hover:text-white" style={{ color: "var(--muted)" }}>
          ← All Newsletters
        </Link>
        {newsletter.sent_at ? (
          <span className="text-xs px-3 py-1 rounded-full" style={{ background: "#052e16", color: "#10b981" }}>
            Sent {new Date(newsletter.sent_at).toLocaleString()}
          </span>
        ) : (
          <span className="text-xs px-3 py-1 rounded-full" style={{ background: "#1a1a1a", color: "#6b7280" }}>
            Not sent
          </span>
        )}
      </div>

      <h1 className="text-xl font-bold text-white mb-1">
        NTH Weekly PI Intelligence
      </h1>
      <p className="text-sm mb-6" style={{ color: "var(--muted)" }}>
        Week of {newsletter.week_of ? new Date(newsletter.week_of).toLocaleDateString("en-US", { month: "long", day: "numeric", year: "numeric" }) : "—"}
        {" · "}Generated {newsletter.generated_at ? new Date(newsletter.generated_at).toLocaleString() : "—"}
      </p>

      <div
        className="rounded-xl overflow-hidden"
        style={{ border: "1px solid var(--border)" }}
      >
        <div className="p-4 border-b flex gap-3 text-xs" style={{ background: "var(--card)", borderColor: "var(--border)", color: "var(--muted)" }}>
          <span>Newsletter Preview</span>
          <span>·</span>
          <span>{newsletter.html_content.length.toLocaleString()} characters</span>
        </div>
        <iframe
          srcDoc={newsletter.html_content}
          className="w-full"
          style={{ height: "800px", background: "white", border: "none" }}
          title="Newsletter Preview"
          sandbox="allow-same-origin"
        />
      </div>
    </div>
  );
}
