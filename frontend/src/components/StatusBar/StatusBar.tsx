import type { ScopeStats } from "@/lib/metrics";

type SceneScope = ScopeStats & { tokens: number };

type Props = {
  scene: SceneScope | null;
  chapter: ScopeStats | null;
  manuscript: ScopeStats;
  sceneTitle: string | null;
  readOnly: boolean;
  saving: boolean;
};

function fmtDelta(delta: number): string {
  return `Δ ${delta >= 0 ? "+" : ""}${delta}`;
}

function ScopeGroup({
  label,
  stats,
}: {
  label: string;
  stats: ScopeStats;
}) {
  return (
    <span className="flex items-center gap-1.5">
      <span className="text-ink-400">{label}</span>
      <span>
        {stats.words.toLocaleString()} w · ~{stats.pages.toFixed(1)}p ·{" "}
        {fmtDelta(stats.delta)}
      </span>
    </span>
  );
}

export function StatusBar({
  scene,
  chapter,
  manuscript,
  sceneTitle,
  readOnly,
  saving,
}: Props) {
  return (
    <footer className="flex h-8 shrink-0 items-center justify-between gap-4 border-t border-ink-200 bg-ink-50 px-3 font-sans text-[11px] text-ink-500">
      <div className="flex min-w-0 items-center gap-3 truncate">
        <span className="truncate font-medium text-ink-700">
          {sceneTitle ?? "No scene"}
        </span>
        {readOnly && (
          <span className="rounded bg-quill-600/10 px-1.5 py-0.5 text-quill-600">
            Read-only
          </span>
        )}
        {saving && <span>Saving…</span>}
      </div>
      <div className="flex shrink-0 items-center gap-3 tabular-nums">
        {scene && (
          <>
            <ScopeGroup label="Scene" stats={scene} />
            <span>~{scene.tokens} tok</span>
          </>
        )}
        {chapter && <ScopeGroup label="Ch" stats={chapter} />}
        <ScopeGroup label="MS" stats={manuscript} />
      </div>
    </footer>
  );
}
