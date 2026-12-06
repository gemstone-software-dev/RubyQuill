import { useEffect, useMemo, useRef, useState } from "react";
import { api } from "@/api/client";
import type {
  CustomSubstitutionRule,
  ProjectConfig,
  TypographyBuiltinKey,
  TypographyPreferences,
} from "@/api/types";
import { Button } from "@/components/ui/button";
import {
  resolveTypography,
  rulesToMap,
  TYPOGRAPHY_BUILTIN_KEYS,
  TYPOGRAPHY_BUILTIN_LABELS,
} from "@/lib/typographyPrefs";

type Props = {
  active: boolean;
  projectSlug: string;
  config: ProjectConfig;
  onSaved: (config: ProjectConfig) => void;
};

type Snapshot = {
  user: TypographyPreferences;
  project: TypographyPreferences;
  effectiveBuiltin: Record<TypographyBuiltinKey, boolean>;
  effectiveCustom: CustomSubstitutionRule[];
};

function normalizeRows(rows: CustomSubstitutionRule[]): CustomSubstitutionRule[] {
  const out: CustomSubstitutionRule[] = [];
  const seen = new Set<string>();
  for (const raw of rows) {
    const trigger = raw.trigger.trim();
    if (!trigger || seen.has(trigger)) continue;
    seen.add(trigger);
    out.push({
      trigger,
      replacement: raw.replacement,
      enabled: raw.enabled !== false,
    });
  }
  return out;
}

function equalRule(a: CustomSubstitutionRule | undefined, b: CustomSubstitutionRule | undefined): boolean {
  return (
    (a?.trigger ?? "") === (b?.trigger ?? "") &&
    (a?.replacement ?? "") === (b?.replacement ?? "") &&
    (a?.enabled ?? true) === (b?.enabled ?? true)
  );
}

export function SubstitutionsPanel({
  active,
  projectSlug,
  config,
  onSaved,
}: Props) {
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [applyAllProjects, setApplyAllProjects] = useState(false);
  const [builtin, setBuiltin] = useState<Record<TypographyBuiltinKey, boolean>>(
    () =>
      Object.fromEntries(TYPOGRAPHY_BUILTIN_KEYS.map((k) => [k, true])) as Record<
        TypographyBuiltinKey,
        boolean
      >
  );
  const [customRows, setCustomRows] = useState<CustomSubstitutionRule[]>([]);
  const snapshotRef = useRef<Snapshot | null>(null);

  useEffect(() => {
    if (!active) return;
    setError(null);
    setApplyAllProjects(false);
    setLoading(true);
    void api
      .getPreferences()
      .then((res) => {
        const userTypography = res.preferences.typography || {};
        const projectTypography = config.typography || {};
        const effective = resolveTypography(userTypography, projectTypography);
        setBuiltin(effective.builtin);
        setCustomRows(effective.custom);
        snapshotRef.current = {
          user: userTypography,
          project: projectTypography,
          effectiveBuiltin: effective.builtin,
          effectiveCustom: effective.custom,
        };
      })
      .catch((e) => setError(e instanceof Error ? e.message : String(e)))
      .finally(() => setLoading(false));
  }, [active, config]);

  const validationError = useMemo(() => {
    const seen = new Set<string>();
    for (const row of customRows) {
      const trigger = row.trigger.trim();
      if (!trigger) return "Custom substitutions need a trigger.";
      if (!row.replacement) return `Missing replacement for "${trigger}".`;
      if (seen.has(trigger)) return `Duplicate trigger "${trigger}".`;
      seen.add(trigger);
    }
    return null;
  }, [customRows]);

  const save = async () => {
    const snap = snapshotRef.current;
    if (!snap) return;
    if (validationError) {
      setError(validationError);
      return;
    }
    setSaving(true);
    setError(null);
    try {
      const normalizedRows = normalizeRows(customRows);
      const changedBuiltin = TYPOGRAPHY_BUILTIN_KEYS.filter(
        (key) => builtin[key] !== snap.effectiveBuiltin[key]
      );
      const beforeMap = rulesToMap(snap.effectiveCustom);
      const afterMap = rulesToMap(normalizedRows);
      const changedTriggers = new Set<string>();
      for (const trigger of beforeMap.keys()) {
        if (!equalRule(beforeMap.get(trigger), afterMap.get(trigger))) {
          changedTriggers.add(trigger);
        }
      }
      for (const trigger of afterMap.keys()) {
        if (!equalRule(beforeMap.get(trigger), afterMap.get(trigger))) {
          changedTriggers.add(trigger);
        }
      }

      if (!changedBuiltin.length && changedTriggers.size === 0) return;

      if (applyAllProjects) {
        const nextUserBuiltin = { ...(snap.user.builtin || {}) };
        for (const key of changedBuiltin) nextUserBuiltin[key] = builtin[key];

        const nextUserCustomMap = rulesToMap(snap.user.custom || []);
        for (const trigger of changedTriggers) {
          const row = afterMap.get(trigger);
          if (row) nextUserCustomMap.set(trigger, row);
          else nextUserCustomMap.delete(trigger);
        }
        const prefRes = await api.patchPreferences({
          typography: {
            builtin: nextUserBuiltin,
            custom: [...nextUserCustomMap.values()],
          },
        });

        const nextProjectBuiltin = { ...(snap.project.builtin || {}) };
        for (const key of changedBuiltin) delete nextProjectBuiltin[key];
        const nextProjectCustomMap = rulesToMap(snap.project.custom || []);
        for (const trigger of changedTriggers) nextProjectCustomMap.delete(trigger);
        const projectRes = await api.patchProjectConfig(projectSlug, {
          typography: {
            builtin: nextProjectBuiltin,
            custom: [...nextProjectCustomMap.values()],
          },
        });
        const updatedProject = projectRes.project;
        onSaved(updatedProject);
        const effective = resolveTypography(
          prefRes.preferences.typography || {},
          updatedProject.typography || {}
        );
        snapshotRef.current = {
          user: prefRes.preferences.typography || {},
          project: updatedProject.typography || {},
          effectiveBuiltin: effective.builtin,
          effectiveCustom: effective.custom,
        };
        setBuiltin(effective.builtin);
        setCustomRows(effective.custom);
        return;
      }

      const nextProjectBuiltin = { ...(snap.project.builtin || {}) };
      for (const key of changedBuiltin) nextProjectBuiltin[key] = builtin[key];
      const nextProjectCustomMap = rulesToMap(snap.project.custom || []);
      for (const trigger of changedTriggers) {
        const row = afterMap.get(trigger);
        if (row) nextProjectCustomMap.set(trigger, row);
        else nextProjectCustomMap.delete(trigger);
      }
      const projectRes = await api.patchProjectConfig(projectSlug, {
        typography: {
          builtin: nextProjectBuiltin,
          custom: [...nextProjectCustomMap.values()],
        },
      });
      onSaved(projectRes.project);
      snapshotRef.current = {
        ...snap,
        project: projectRes.project.typography || {},
        effectiveBuiltin: builtin,
        effectiveCustom: normalizedRows,
      };
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="flex h-full flex-col">
      <div className="min-h-0 flex-1 overflow-y-auto p-4">
        {loading ? (
          <p className="text-sm text-ink-500">Loading substitutions…</p>
        ) : (
          <div className="flex flex-col gap-5 text-sm">
            <label className="flex items-center gap-2 text-ink-700">
              <input
                type="checkbox"
                checked={applyAllProjects}
                onChange={(e) => setApplyAllProjects(e.target.checked)}
              />
              Apply these changes as my default for all projects
            </label>

            <section>
              <h3 className="mb-2 text-sm font-medium text-ink-900">Built-in substitutions</h3>
              <div className="grid grid-cols-1 gap-2 md:grid-cols-2">
                {TYPOGRAPHY_BUILTIN_KEYS.map((key) => (
                  <label key={key} className="flex items-center gap-2 text-ink-700">
                    <input
                      type="checkbox"
                      checked={builtin[key]}
                      onChange={(e) =>
                        setBuiltin((prev) => ({ ...prev, [key]: e.target.checked }))
                      }
                    />
                    {TYPOGRAPHY_BUILTIN_LABELS[key]}
                  </label>
                ))}
              </div>
            </section>

            <section>
              <div className="mb-2 flex items-center justify-between">
                <h3 className="text-sm font-medium text-ink-900">Custom substitutions</h3>
                <Button
                  type="button"
                  size="sm"
                  variant="secondary"
                  onClick={() =>
                    setCustomRows((prev) => [
                      ...prev,
                      { trigger: "", replacement: "", enabled: true },
                    ])
                  }
                >
                  Add rule
                </Button>
              </div>
              <div className="flex flex-col gap-2">
                {customRows.map((row, idx) => (
                  <div key={`${row.trigger}-${idx}`} className="grid grid-cols-[1fr_1fr_auto_auto] items-center gap-2">
                    <input
                      className="rounded border border-ink-200 bg-paper px-2 py-1.5"
                      placeholder="Trigger (example: --)"
                      value={row.trigger}
                      onChange={(e) =>
                        setCustomRows((prev) =>
                          prev.map((it, i) =>
                            i === idx ? { ...it, trigger: e.target.value } : it
                          )
                        )
                      }
                    />
                    <input
                      className="rounded border border-ink-200 bg-paper px-2 py-1.5"
                      placeholder="Replacement (example: —)"
                      value={row.replacement}
                      onChange={(e) =>
                        setCustomRows((prev) =>
                          prev.map((it, i) =>
                            i === idx ? { ...it, replacement: e.target.value } : it
                          )
                        )
                      }
                    />
                    <label className="flex items-center gap-1 text-xs text-ink-600">
                      <input
                        type="checkbox"
                        checked={row.enabled}
                        onChange={(e) =>
                          setCustomRows((prev) =>
                            prev.map((it, i) =>
                              i === idx ? { ...it, enabled: e.target.checked } : it
                            )
                          )
                        }
                      />
                      Enabled
                    </label>
                    <Button
                      type="button"
                      size="sm"
                      variant="ghost"
                      onClick={() =>
                        setCustomRows((prev) => prev.filter((_, i) => i !== idx))
                      }
                    >
                      Remove
                    </Button>
                  </div>
                ))}
                {!customRows.length && (
                  <p className="text-xs text-ink-500">
                    No custom rules yet. Built-ins still apply.
                  </p>
                )}
              </div>
            </section>
            {error && <p className="text-sm text-red-700">{error}</p>}
          </div>
        )}
      </div>
      <div className="flex justify-end gap-2 border-t border-ink-200 px-4 py-3">
        <Button
          type="button"
          size="sm"
          disabled={saving || loading}
          onClick={() => void save()}
        >
          {saving ? "Saving…" : "Save"}
        </Button>
      </div>
    </div>
  );
}
