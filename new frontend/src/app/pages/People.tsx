import React, { useEffect, useMemo, useState } from "react";
import { motion } from "motion/react";
import { GlassCard } from "../components/GlassCard";
import { people, type PeopleReview, type PersonRecord, type PersonSummary, type SocialBrief, type SocialHealth } from "@/lib/api";
import { Download, GitCompareArrows, Network, Search, UserRound, MessageSquareQuote, Clock3, ShieldOff, Trash2 } from "lucide-react";

export function People() {
  const [query, setQuery] = useState("");
  const [items, setItems] = useState<PersonSummary[]>([]);
  const [selectedId, setSelectedId] = useState<string>("");
  const [selected, setSelected] = useState<PersonRecord | null>(null);
  const [brief, setBrief] = useState<SocialBrief | null>(null);
  const [interactions, setInteractions] = useState<any[]>([]);
  const [audit, setAudit] = useState<any[]>([]);
  const [reviews, setReviews] = useState<PeopleReview[]>([]);
  const [health, setHealth] = useState<SocialHealth | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);

  const loadPeople = async (search = "") => {
    setLoading(true);
    try {
      const result = await people.list(search);
      const next = result.people || [];
      setItems(next);
      const nextHealth = await people.health();
      setHealth(nextHealth);
      if (!selectedId && next.length > 0) {
        setSelectedId(next[0].person_id);
      }
      const nextReviews = await people.reviewQueue();
      setReviews(nextReviews.reviews || []);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadPeople();
  }, []);

  useEffect(() => {
    const timer = setTimeout(() => {
      loadPeople(query);
    }, 220);
    return () => clearTimeout(timer);
  }, [query]);

  useEffect(() => {
    if (!selectedId) {
      setSelected(null);
      setBrief(null);
      setInteractions([]);
      return;
    }
    let active = true;
    setBusy(true);
    Promise.all([people.get(selectedId), people.socialBrief({ personId: selectedId }), people.interactions(selectedId), people.audit(selectedId)])
      .then(([person, nextBrief, nextInteractions, nextAudit]) => {
        if (!active) return;
        setSelected(person);
        setBrief(nextBrief);
        setInteractions(nextInteractions.interactions || []);
        setAudit(nextAudit.audit || []);
      })
      .finally(() => {
        if (active) setBusy(false);
      });
    return () => {
      active = false;
    };
  }, [selectedId]);

  const stats = useMemo(
    () => ({
      total: items.length,
      active: items.filter((item) => !item.suppressed).length,
      followups: brief?.open_loops?.length || 0,
      reviewBacklog: health?.review_backlog_count || 0,
    }),
    [items, brief, health],
  );

  const handleSuppressToggle = async () => {
    if (!selected) return;
    setBusy(true);
    await people.suppress(selected.person_id, !selected.suppressed, "updated from people UI");
    await loadPeople(query);
    const refreshed = await people.get(selected.person_id);
    setSelected(refreshed);
    setBusy(false);
  };

  const handleDelete = async () => {
    if (!selected) return;
    if (!window.confirm(`Delete ${selected.canonical_name} from people memory?`)) return;
    setBusy(true);
    await people.remove(selected.person_id, "deleted from people UI");
    setSelected(null);
    setSelectedId("");
    setBrief(null);
    setInteractions([]);
    await loadPeople(query);
    setBusy(false);
  };

  const handleExport = async () => {
    if (!selected) return;
    setBusy(true);
    try {
      const payload = await people.exportRecord(selected.person_id);
      const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `${selected.canonical_name.replace(/\s+/g, "-").toLowerCase()}-people-export.json`;
      anchor.click();
      URL.revokeObjectURL(url);
    } finally {
      setBusy(false);
    }
  };

  const handleResolveReview = async (review: PeopleReview, action: "merge" | "dismiss") => {
    setBusy(true);
    try {
      await people.resolveReview(review.review_id, action, review.existing_person_id, "reviewed in people UI");
      await loadPeople(query);
      if (selectedId) {
        const refreshedAudit = await people.audit(selectedId);
        setAudit(refreshedAudit.audit || []);
      }
    } finally {
      setBusy(false);
    }
  };

  const handleRebuild = async () => {
    setBusy(true);
    try {
      const nextHealth = await people.rebuild();
      setHealth(nextHealth);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="jarvis-page h-full overflow-auto space-y-5">
      <div className="jarvis-page-header">
        <div>
          <p className="jarvis-page-kicker">Tier 7</p>
          <h1 className="jarvis-page-title">People Intelligence</h1>
          <p className="jarvis-page-subtitle">Contact memory, relationship context, and socially-aware recall without leaving the core Jarvis flow.</p>
        </div>
        <div className="flex items-center gap-2">
          <span className="jarvis-pill accent">{stats.total} people</span>
          <span className="jarvis-pill">{stats.followups} open loops</span>
          <span className="jarvis-pill">{stats.reviewBacklog} reviews</span>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        <GlassCard className="p-4">
          <p className="jarvis-page-kicker">People</p>
          <p className="mt-2 text-3xl font-semibold">{stats.total}</p>
          <p className="mt-1 text-sm text-[color:var(--app-text-soft)]">Stored person cards in the local-first social memory.</p>
        </GlassCard>
        <GlassCard className="p-4">
          <p className="jarvis-page-kicker">Active</p>
          <p className="mt-2 text-3xl font-semibold">{stats.active}</p>
          <p className="mt-1 text-sm text-[color:var(--app-text-soft)]">Unsuppressed contacts currently available for recall and briefs.</p>
        </GlassCard>
        <GlassCard className="p-4">
          <p className="jarvis-page-kicker">Open Loops</p>
          <p className="mt-2 text-3xl font-semibold">{stats.followups}</p>
          <p className="mt-1 text-sm text-[color:var(--app-text-soft)]">Pending promises and social follow-ups tied to the selected person.</p>
        </GlassCard>
        <GlassCard className="p-4 md:col-span-3">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <p className="jarvis-page-kicker">Store Health</p>
              <p className="mt-2 text-sm text-[color:var(--app-text)]">
                Schema v{health?.schema_version ?? 1} · {health?.integrity_ok ? "Integrity OK" : "Needs attention"} · {health?.blocked_people_count ?? 0} blocked contacts
              </p>
              {!!health?.warnings?.length && <p className="mt-2 text-sm text-amber-600">{health.warnings.join(", ")}</p>}
            </div>
            <button className="jarvis-secondary-button" disabled={busy} onClick={handleRebuild}>Rebuild Derived State</button>
          </div>
        </GlassCard>
      </div>

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-[360px_1fr]">
        <GlassCard className="p-4">
          <div className="jarvis-search px-4 py-3">
            <Search className="h-4 w-4" />
            <input
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Search by name, email, phone, relationship..."
              className="w-full bg-transparent text-sm text-[color:var(--app-text)] placeholder:text-[color:var(--app-text-faint)] focus:outline-none"
            />
          </div>

          <div className="mt-4 space-y-2">
            {loading && <div className="jarvis-surface-quiet rounded-[1rem] px-4 py-8 text-center jarvis-muted">Loading people memory…</div>}
            {!loading && items.length === 0 && <div className="jarvis-surface-quiet rounded-[1rem] px-4 py-8 text-center jarvis-muted">No people have been extracted yet.</div>}
            {items.map((person, index) => (
              <motion.button
                key={person.person_id}
                initial={{ opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.35, delay: index * 0.025 }}
                onClick={() => setSelectedId(person.person_id)}
                className={`jarvis-sidebar-item w-full px-4 py-3 text-left ${selectedId === person.person_id ? "active" : ""}`}
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <p className="truncate text-sm">{person.canonical_name}</p>
                    <p className="truncate text-[11px] jarvis-faint">{person.relationship_to_user} · {person.interaction_count} interactions</p>
                  </div>
                  {person.suppressed && <span className="jarvis-pill">Suppressed</span>}
                </div>
                {person.recent_interaction_summary && <p className="mt-2 line-clamp-2 text-[12px] text-[color:var(--app-text-soft)]">{person.recent_interaction_summary}</p>}
              </motion.button>
            ))}
          </div>
        </GlassCard>

        <div className="space-y-4">
          <GlassCard className="p-5">
            {!selected ? (
              <div className="rounded-[1rem] border border-dashed border-[color:var(--app-border)] p-10 text-center">
                <UserRound className="mx-auto h-10 w-10 text-[color:var(--app-text-faint)]" />
                <p className="mt-3 text-sm text-[color:var(--app-text-soft)]">Select a person to inspect their memory, relationship brief, and interaction history.</p>
              </div>
            ) : (
              <div className="space-y-5">
                <div className="flex flex-wrap items-start justify-between gap-4">
                  <div>
                    <p className="jarvis-page-kicker">Contact Card</p>
                    <h2 className="text-2xl font-semibold">{selected.canonical_name}</h2>
                    <p className="mt-1 text-sm text-[color:var(--app-text-soft)]">
                      {selected.relationship_to_user} · {selected.interaction_count} interactions · last seen {selected.last_interaction_at || "unknown"}
                    </p>
                    <div className="mt-3 flex flex-wrap gap-2">
                      {selected.review_required && <span className="jarvis-pill">Review required</span>}
                      {selected.identifier_verified && <span className="jarvis-pill accent">Identifier verified</span>}
                    </div>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <button className="jarvis-secondary-button" onClick={handleExport} disabled={busy}>
                      <Download className="h-4 w-4" />
                      Export
                    </button>
                    <button className="jarvis-secondary-button" onClick={handleSuppressToggle} disabled={busy}>
                      <ShieldOff className="h-4 w-4" />
                      {selected.suppressed ? "Unsuppress" : "Suppress"}
                    </button>
                    <button className="jarvis-secondary-button" onClick={handleDelete} disabled={busy}>
                      <Trash2 className="h-4 w-4" />
                      Delete
                    </button>
                  </div>
                </div>

                <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                  <div className="jarvis-surface-quiet rounded-[1rem] p-4">
                    <p className="jarvis-page-kicker">Social Brief</p>
                    <p className="mt-3 text-sm text-[color:var(--app-text)]">{busy ? "Refreshing social brief…" : brief?.brief || "No brief generated yet."}</p>
                    {(brief?.open_loops || []).length > 0 && (
                      <div className="mt-4 space-y-2">
                        {brief?.open_loops.map((task) => (
                          <div key={task.task_id} className="rounded-[0.9rem] border border-[color:var(--app-border)] bg-[color:var(--app-surface-strong)] px-3 py-2 text-sm">
                            {task.title}
                          </div>
                        ))}
                      </div>
                    )}
                  </div>

                  <div className="jarvis-surface-quiet rounded-[1rem] p-4">
                    <p className="jarvis-page-kicker">Identifiers</p>
                    <div className="mt-3 space-y-2 text-sm text-[color:var(--app-text)]">
                      <p><strong>Aliases:</strong> {(selected.aliases || []).join(", ") || "None"}</p>
                      <p><strong>Emails:</strong> {(selected.emails || []).join(", ") || "None"}</p>
                      <p><strong>Phones:</strong> {(selected.phones || []).join(", ") || "None"}</p>
                      <p><strong>Handles:</strong> {(selected.handles || []).join(", ") || "None"}</p>
                      <p><strong>Tone:</strong> {selected.emotional_tone || "Not enough signal yet"}</p>
                      <p><strong>Consent:</strong> {selected.consent_state || "owner_visible"}</p>
                      <p><strong>Sources:</strong> {(selected.source_refs || []).join(", ") || "None"}</p>
                    </div>
                  </div>
                </div>

                <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                  <div className="jarvis-surface-quiet rounded-[1rem] p-4">
                    <p className="jarvis-page-kicker">Observed Facts</p>
                    <div className="mt-3 space-y-2">
                      {(selected.observed_facts || []).length === 0 && <p className="text-sm text-[color:var(--app-text-soft)]">No observed facts stored yet.</p>}
                      {(selected.observed_facts || []).map((fact, index) => (
                        <div key={`${fact.kind}-${fact.value}-${index}`} className="rounded-[0.9rem] border border-[color:var(--app-border)] bg-[color:var(--app-surface-strong)] px-3 py-2 text-sm">
                          <div className="flex items-center justify-between gap-3">
                            <span>{fact.kind}: {fact.value}</span>
                            <span className="jarvis-faint">{Math.round(fact.confidence * 100)}%</span>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>

                  <div className="jarvis-surface-quiet rounded-[1rem] p-4">
                    <p className="jarvis-page-kicker">Inferred Traits</p>
                    <div className="mt-3 space-y-2">
                      {(selected.inferred_traits || []).length === 0 && <p className="text-sm text-[color:var(--app-text-soft)]">No inferred traits stored yet.</p>}
                      {(selected.inferred_traits || []).map((fact, index) => (
                        <div key={`${fact.kind}-${fact.value}-${index}`} className="rounded-[0.9rem] border border-[color:var(--app-border)] bg-[color:var(--app-surface-strong)] px-3 py-2 text-sm">
                          <div className="flex items-center justify-between gap-3">
                            <span>{fact.kind}: {fact.value}</span>
                            <span className="jarvis-faint">{Math.round(fact.confidence * 100)}%</span>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              </div>
            )}
          </GlassCard>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <GlassCard className="p-4">
              <div className="flex items-center gap-2">
                <GitCompareArrows className="h-4 w-4 text-[color:var(--app-accent)]" />
                <p className="jarvis-page-kicker">Review Queue</p>
              </div>
              <div className="mt-4 space-y-2">
                {reviews.length === 0 && <p className="text-sm text-[color:var(--app-text-soft)]">No unresolved identity collisions right now.</p>}
                {reviews.slice(0, 6).map((review) => (
                  <div key={review.review_id} className="rounded-[1rem] border border-[color:var(--app-border)] bg-[color:var(--app-surface-quiet)] px-3 py-3">
                    <div className="flex items-center justify-between gap-3">
                      <span className="jarvis-pill">{review.source}</span>
                      <span className="jarvis-faint">{review.match_reason}</span>
                    </div>
                    <p className="mt-2 text-sm text-[color:var(--app-text)]">{review.display_name}</p>
                    <p className="mt-1 text-[12px] text-[color:var(--app-text-soft)]">Candidate {review.candidate_person_id} may overlap with {review.existing_person_id}.</p>
                    <div className="mt-3 flex flex-wrap gap-2">
                      <button className="jarvis-secondary-button" disabled={busy} onClick={() => handleResolveReview(review, "merge")}>Merge</button>
                      <button className="jarvis-secondary-button" disabled={busy} onClick={() => handleResolveReview(review, "dismiss")}>Dismiss</button>
                    </div>
                  </div>
                ))}
              </div>
            </GlassCard>

            <GlassCard className="p-4">
              <div className="flex items-center gap-2">
                <MessageSquareQuote className="h-4 w-4 text-[color:var(--app-accent)]" />
                <p className="jarvis-page-kicker">Recent Interactions</p>
              </div>
              <div className="mt-4 space-y-2">
                {interactions.length === 0 && <p className="text-sm text-[color:var(--app-text-soft)]">No linked interaction history yet.</p>}
                {interactions.slice(0, 8).map((interaction) => (
                  <div key={interaction.interaction_id} className="rounded-[1rem] border border-[color:var(--app-border)] bg-[color:var(--app-surface-quiet)] px-3 py-3">
                    <div className="flex items-center justify-between gap-3">
                      <span className="jarvis-pill">{interaction.source}</span>
                      <span className="jarvis-faint">{interaction.timestamp}</span>
                    </div>
                    <p className="mt-2 text-sm text-[color:var(--app-text)]">{interaction.transcript_or_summary || "No summary stored."}</p>
                  </div>
                ))}
              </div>
            </GlassCard>
          </div>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <GlassCard className="p-4">
              <div className="flex items-center gap-2">
                <Clock3 className="h-4 w-4 text-[color:var(--app-accent)]" />
                <p className="jarvis-page-kicker">Audit Trail</p>
              </div>
              <div className="mt-4 space-y-2">
                {audit.length === 0 && <p className="text-sm text-[color:var(--app-text-soft)]">No governance actions logged for this person yet.</p>}
                {audit.slice(0, 8).map((entry) => (
                  <div key={entry.audit_id} className="rounded-[1rem] border border-[color:var(--app-border)] bg-[color:var(--app-surface-quiet)] px-3 py-3">
                    <div className="flex items-center justify-between gap-3">
                      <span className="jarvis-pill">{entry.action}</span>
                      <span className="jarvis-faint">{entry.timestamp}</span>
                    </div>
                    <p className="mt-2 text-sm text-[color:var(--app-text)]">{JSON.stringify(entry.details || {})}</p>
                  </div>
                ))}
              </div>
            </GlassCard>

            <GlassCard className="p-4">
              <div className="flex items-center gap-2">
                <Network className="h-4 w-4 text-[color:var(--app-accent)]" />
                <p className="jarvis-page-kicker">Graph Snapshot</p>
              </div>
              <p className="mt-4 text-sm text-[color:var(--app-text-soft)]">Phase 1 ships the canonical people layer first. The graph stays a derived snapshot so it never slows the main chat path.</p>
              <div className="mt-4 rounded-[1rem] border border-dashed border-[color:var(--app-border)] p-4">
                <p className="text-sm text-[color:var(--app-text)]">The full relationship graph UI comes after the people cards stabilize.</p>
                <div className="mt-3 flex items-center gap-2 text-[12px] text-[color:var(--app-text-soft)]">
                  <Clock3 className="h-4 w-4" />
                  Snapshot-backed graph export is already part of the backend groundwork.
                </div>
              </div>
            </GlassCard>
          </div>
        </div>
      </div>
    </div>
  );
}
