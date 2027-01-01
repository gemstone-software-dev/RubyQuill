import type {
  Annotation,
  AnnotationAnchor,
  AssetImage,
  AssetOptimizeJob,
  CheckpointResult,
  CompileJob,
  CoreFont,
  CustomSubstitutionRule,
  AppConfig,
  CloudBackupResult,
  CustomStyles,
  DropCaps,
  LockInfo,
  LockRequest,
  LoreCard,
  LoreCategory,
  LoreContextResult,
  ManuscriptTree,
  OpenProjectResult,
  ProjectConfig,
  ProjectFont,
  ProjectSummary,
  RestorePoint,
  RestoreReason,
  RestoreSceneResult,
  RightsFile,
  SceneAtRestorePoint,
  SceneDocument,
  SceneMeta,
  SpellcheckResult,
  TrashItem,
  TrashItemDetail,
  TreeNode,
  TypographyBuiltinToggles,
  UserPreferences,
} from "./types";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    ...init,
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail =
        typeof body.detail === "string"
          ? body.detail
          : JSON.stringify(body.detail ?? body);
    } catch {
      /* ignore */
    }
    throw new Error(detail || `HTTP ${res.status}`);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

export function encodeSlug(slug: string): string {
  // Slug is already percent-encoded on disk; encodeURIComponent would double-encode %.
  // Path segments with % are fine if we leave them; for fetch we use as-is in path.
  return slug
    .split("/")
    .map((part) => encodeURIComponent(decodeURIComponent(part)))
    .join("/");
}

export type RestoreProjectResult = {
  slug: string;
  title: string;
  overwritten: boolean;
  project: ProjectConfig;
};

export type RestoreConflict = {
  title: string;
  slug: string;
  warning?: string;
  path?: string;
};

export type RestoreOutcome =
  | { ok: true; result: RestoreProjectResult }
  | { ok: false; conflict: RestoreConflict; error?: undefined }
  | { ok: false; conflict?: undefined; error: string };

/** Structured restore used by ProjectHome conflict dialog. */
export async function tryRestoreProject(
  file: File,
  opts?: { confirmOverwrite?: boolean; newTitle?: string }
): Promise<RestoreOutcome> {
  const form = new FormData();
  form.append("file", file);
  form.append(
    "confirm_overwrite",
    opts?.confirmOverwrite ? "true" : "false"
  );
  if (opts?.newTitle) form.append("new_title", opts.newTitle);
  const res = await fetch("/api/projects/restore", {
    method: "POST",
    credentials: "include",
    body: form,
  });
  if (res.ok) {
    const result = (await res.json()) as RestoreProjectResult;
    return { ok: true, result };
  }
  let body: unknown = null;
  try {
    body = await res.json();
  } catch {
    /* ignore */
  }
  const detail =
    body && typeof body === "object" && body !== null && "detail" in body
      ? (body as { detail: unknown }).detail
      : null;
  if (res.status === 409) {
    if (
      detail &&
      typeof detail === "object" &&
      detail !== null &&
      "confirm_overwrite_required" in detail
    ) {
      const d = detail as {
        title?: string;
        slug?: string;
        warning?: string;
        path?: string;
      };
      return {
        ok: false,
        conflict: {
          title: String(d.title ?? "Existing project"),
          slug: String(d.slug ?? ""),
          warning: d.warning,
          path: d.path,
        },
      };
    }
    // new_title collide (FileExistsError) — still surface as rename conflict
    const message =
      typeof detail === "string"
        ? detail
        : detail != null
          ? JSON.stringify(detail)
          : res.statusText || `HTTP ${res.status}`;
    return {
      ok: false,
      conflict: {
        title: opts?.newTitle?.trim() || "Existing project",
        slug: "",
        warning: message,
      },
    };
  }
  const message =
    typeof detail === "string"
      ? detail
      : detail != null
        ? JSON.stringify(detail)
        : res.statusText || `HTTP ${res.status}`;
  return { ok: false, error: message };
}

type ImageUploadResult =
  | { kind: "image"; image: AssetImage }
  | { kind: "job"; job_id: string; job: AssetOptimizeJob };

async function uploadOrReplaceImage(
  path: string,
  method: "POST" | "PUT",
  file: File,
  opts?: { optimize?: boolean }
): Promise<ImageUploadResult> {
  const form = new FormData();
  form.append("file", file);
  form.append("optimize", opts?.optimize === false ? "false" : "true");
  const res = await fetch(path, { method, body: form });
  if (!res.ok && res.status !== 202) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail =
        typeof body.detail === "string"
          ? body.detail
          : JSON.stringify(body.detail ?? body);
    } catch {
      /* ignore */
    }
    throw new Error(detail || `HTTP ${res.status}`);
  }
  const body = (await res.json()) as {
    image?: AssetImage;
    job_id?: string;
    job?: AssetOptimizeJob;
  };
  if (res.status === 202 || body.job_id) {
    return {
      kind: "job" as const,
      job_id: String(body.job_id || body.job?.id || ""),
      job: body.job as AssetOptimizeJob,
    };
  }
  return { kind: "image" as const, image: body.image as AssetImage };
}

export const api = {
  health: () => request<{ status: string; version: string }>("/api/health"),

  listProjects: () =>
    request<{ user_id: string; projects: ProjectSummary[] }>("/api/projects"),

  getAppConfig: () => request<{ config: AppConfig }>("/api/config"),

  putAppConfig: (patch: Partial<AppConfig>) =>
    request<{ config: AppConfig }>("/api/config", {
      method: "PUT",
      body: JSON.stringify(patch),
    }),

  regenerateInstanceId: () =>
    request<{ config: AppConfig; session: { session_id: string } }>(
      "/api/config/instance-id/regenerate",
      { method: "POST", body: "{}" }
    ),

  testCloudBackup: () =>
    request<{ ok: boolean; detail?: string }>(
      "/api/config/cloud-backup/test",
      { method: "POST", body: "{}" }
    ),

  putCloudBackupCredentials: (body: {
    access_key_id: string;
    secret_access_key: string;
  }) =>
    request<{ ok: boolean; credentials_configured: boolean }>(
      "/api/config/cloud-backup/credentials",
      { method: "PUT", body: JSON.stringify(body) }
    ),

  deleteCloudBackupCredentials: () =>
    request<{
      ok: boolean;
      credentials_configured: boolean;
      cleared: boolean;
    }>("/api/config/cloud-backup/credentials", { method: "DELETE" }),

  cloudBackupProject: (
    slug: string,
    opts: { tab_id: string; force?: boolean; lock_id?: string }
  ) =>
    request<CloudBackupResult>(
      `/api/projects/${encodeSlug(slug)}/cloud-backup`,
      {
        method: "POST",
        body: JSON.stringify({
          tab_id: opts.tab_id,
          force: opts.force ?? false,
          lock_id: opts.lock_id ?? null,
        }),
      }
    ),

  createProject: (
    title: string,
    opts?: { custom_path?: string; shared?: boolean }
  ) =>
    request<{ project: ProjectConfig }>("/api/projects", {
      method: "POST",
      body: JSON.stringify({
        title,
        custom_path: opts?.custom_path || null,
        shared: opts?.shared ?? false,
      }),
    }),

  folderForTitle: (parent: string, title: string) =>
    request<{ path: string }>("/api/projects/folder-for-title", {
      method: "POST",
      body: JSON.stringify({ parent, title }),
    }),

  linkProject: (path: string) =>
    request<{ project: ProjectConfig }>("/api/projects/link", {
      method: "POST",
      body: JSON.stringify({ path }),
    }),

  openProject: (slug: string, sessionId?: string, tabId?: string) =>
    request<OpenProjectResult>(`/api/projects/${encodeSlug(slug)}/open`, {
      method: "POST",
      body: JSON.stringify({
        session_id: sessionId ?? null,
        tab_id: tabId ?? null,
      }),
    }),

  confirmProjectHistory: (slug: string) =>
    request<{ started: boolean; slug: string }>(
      `/api/projects/${encodeSlug(slug)}/history/confirm`,
      {
        method: "POST",
        body: JSON.stringify({ confirm: true }),
      }
    ),

  forceLock: (
    slug: string,
    sessionId?: string,
    tabId?: string,
    confirmed = true
  ) =>
    request<{
      lock: LockInfo;
      previous?: LockInfo | null;
      bundle_import?: OpenProjectResult["bundle_import"];
    }>(`/api/projects/${encodeSlug(slug)}/lock/force`, {
      method: "POST",
      body: JSON.stringify({
        session_id: sessionId ?? null,
        tab_id: tabId ?? null,
        confirmed,
      }),
    }),

  requestLock: (slug: string, sessionId: string, tabId: string) =>
    request<{ request: LockRequest }>(
      `/api/projects/${encodeSlug(slug)}/lock/request`,
      {
        method: "POST",
        body: JSON.stringify({ session_id: sessionId, tab_id: tabId }),
      }
    ),

  lockRequestStatus: (slug: string, reqId: string) =>
    request<{
      status: "pending" | "yielded" | "denied" | "timed_out";
      req_id: string;
      lock?: LockInfo | null;
      yield_git_sha?: string | null;
      request?: LockRequest;
    }>(`/api/projects/${encodeSlug(slug)}/lock/request/${encodeURIComponent(reqId)}`),

  respondLock: (
    slug: string,
    body: {
      req_id: string;
      action: "yield" | "deny";
      tab_id: string;
      scene_id?: string;
      body_html?: string;
      title?: string;
    }
  ) =>
    request<{
      lock: LockInfo;
      mode?: string;
      restore_point?: RestorePoint;
    }>(`/api/projects/${encodeSlug(slug)}/lock/respond`, {
      method: "POST",
      body: JSON.stringify(body),
    }),

  completeLock: (
    slug: string,
    body: {
      req_id: string;
      session_id: string;
      tab_id: string;
      expected_git_sha?: string;
    }
  ) =>
    request<{
      acquired: boolean;
      lock?: LockInfo;
      mode?: string;
      tree?: ManuscriptTree;
      git_conflict?: OpenProjectResult["git_conflict"];
    }>(`/api/projects/${encodeSlug(slug)}/lock/complete`, {
      method: "POST",
      body: JSON.stringify(body),
    }),

  heartbeat: (
    slug: string,
    sessionId: string,
    tabId?: string,
    active = true
  ) =>
    request(`/api/projects/${encodeSlug(slug)}/lock/heartbeat`, {
      method: "POST",
      body: JSON.stringify({
        session_id: sessionId,
        tab_id: tabId ?? null,
        active,
      }),
    }),

  releaseLock: (slug: string, sessionId: string, tabId?: string) =>
    request(`/api/projects/${encodeSlug(slug)}/lock/release`, {
      method: "POST",
      body: JSON.stringify({ session_id: sessionId, tab_id: tabId ?? null }),
    }),

  renameProject: (slug: string, title: string, tabId?: string) =>
    request<{ project: ProjectConfig }>(
      `/api/projects/${encodeSlug(slug)}`,
      {
        method: "PATCH",
        body: JSON.stringify({ title, tab_id: tabId ?? null }),
      }
    ),

  deleteProject: (slug: string, tabId?: string) =>
    request<{ deleted: boolean; slug: string }>(
      `/api/projects/${encodeSlug(slug)}?confirm=true${
        tabId ? `&tab_id=${encodeURIComponent(tabId)}` : ""
      }`,
      { method: "DELETE" }
    ),

  backupProject: async (slug: string) => {
    const res = await fetch(`/api/projects/${encodeSlug(slug)}/backup`, {
      credentials: "include",
    });
    if (!res.ok) throw new Error(`Backup failed: ${res.status}`);
    const blob = await res.blob();
    const cd = res.headers.get("content-disposition") || "";
    const match = /filename\*=UTF-8''([^;]+)|filename="?([^";]+)"?/i.exec(cd);
    let filename: string | undefined;
    if (match?.[1]) {
      try {
        filename = decodeURIComponent(match[1]);
      } catch {
        filename = match[1];
      }
    } else if (match?.[2]) {
      filename = match[2];
    }
    return { blob, filename };
  },

  restoreProject: async (
    file: File,
    opts?: { confirmOverwrite?: boolean; newTitle?: string }
  ) => {
    const outcome = await tryRestoreProject(file, opts);
    if (outcome.ok) return outcome.result;
    if (outcome.conflict) {
      const c = outcome.conflict;
      throw new Error(
        c.warning ||
          `Project already exists${c.title ? `: ${c.title}` : ""} (${c.slug})`
      );
    }
    throw new Error(outcome.error || "Restore failed");
  },

  /** Structured restore for home UX (409 conflict vs success). */
  tryRestoreProject,

  getScene: (slug: string, sceneId: string) =>
    request<SceneDocument>(
      `/api/projects/${encodeSlug(slug)}/scenes/${sceneId}`
    ),

  checkpoint: (
    slug: string,
    sceneId: string,
    body: {
      body_html: string;
      title?: string;
      git_commit?: boolean;
      summary?: string;
    }
  ) =>
    request<CheckpointResult>(
      `/api/projects/${encodeSlug(slug)}/scenes/${sceneId}/checkpoint`,
      {
        method: "POST",
        body: JSON.stringify(body),
      }
    ),

  appendWalSteps: (
    slug: string,
    sceneId: string,
    steps: unknown[],
    parentCheckpoint?: string | null
  ) =>
    request(`/api/projects/${encodeSlug(slug)}/scenes/${sceneId}/wal/steps`, {
      method: "POST",
      body: JSON.stringify({
        steps,
        parent_checkpoint: parentCheckpoint ?? null,
      }),
    }),

  getTree: (slug: string) =>
    request<ManuscriptTree>(`/api/projects/${encodeSlug(slug)}/tree`),

  reorder: (slug: string, folderRelpath: string, order: string[]) =>
    request(`/api/projects/${encodeSlug(slug)}/tree/reorder`, {
      method: "PUT",
      body: JSON.stringify({ folder_relpath: folderRelpath, order }),
    }),

  createTreeNode: (
    slug: string,
    body: {
      kind: "section" | "chapter" | "scene" | "break";
      parent_relpath: string;
      after_id?: string | null;
      title?: string;
    }
  ) =>
    request<{ node: TreeNode; parent_order: string[] }>(
      `/api/projects/${encodeSlug(slug)}/tree/nodes`,
      {
        method: "POST",
        body: JSON.stringify(body),
      }
    ),

  moveTreeNode: (
    slug: string,
    body: {
      kind: "section" | "chapter" | "scene" | "break";
      id: string;
      from_parent_relpath: string;
      to_parent_relpath: string;
      after_id?: string | null;
    }
  ) =>
    request<{
      kind: string;
      id: string;
      from_parent_order: string[];
      to_parent_order: string[];
      from_parent_relpath: string;
      to_parent_relpath: string;
    }>(`/api/projects/${encodeSlug(slug)}/tree/move`, {
      method: "POST",
      body: JSON.stringify(body),
    }),

  deleteTreeNode: (
    slug: string,
    body: {
      kind: "section" | "chapter" | "scene" | "break";
      id: string;
      section_id?: string;
      parent_relpath?: string;
    }
  ) =>
    request<{ trashed?: unknown[]; trashed_scenes?: unknown[] }>(
      `/api/projects/${encodeSlug(slug)}/tree/delete`,
      {
        method: "POST",
        body: JSON.stringify(body),
      }
    ),

  patchBreakMeta: (slug: string, breakId: string, title: string) =>
    request<{ meta: { id: string; type: string; title: string } }>(
      `/api/projects/${encodeSlug(slug)}/tree/breaks/${breakId}`,
      {
        method: "PATCH",
        body: JSON.stringify({ title }),
      }
    ),

  listTrash: (slug: string) =>
    request<{ items: TrashItem[] }>(`/api/projects/${encodeSlug(slug)}/trash`),

  getTrashItem: (slug: string, itemId: string) =>
    request<TrashItemDetail>(
      `/api/projects/${encodeSlug(slug)}/trash/${encodeURIComponent(itemId)}`
    ),

  restoreTrashItem: (slug: string, itemId: string) =>
    request<{ type: string; item: unknown }>(
      `/api/projects/${encodeSlug(slug)}/trash/${itemId}/restore`,
      { method: "POST" }
    ),

  emptyTrash: (slug: string) =>
    request<{ removed: number }>(
      `/api/projects/${encodeSlug(slug)}/trash?confirm=true`,
      { method: "DELETE" }
    ),

  renameFolder: (slug: string, folderRelpath: string, title: string) =>
    request<{ folder: Record<string, unknown> }>(
      `/api/projects/${encodeSlug(slug)}/tree/folder`,
      {
        method: "PATCH",
        body: JSON.stringify({ folder_relpath: folderRelpath, title }),
      }
    ),

  patchSceneMeta: (
    slug: string,
    sceneId: string,
    meta: Partial<SceneMeta>
  ) =>
    request<{ meta: SceneMeta }>(
      `/api/projects/${encodeSlug(slug)}/scenes/${sceneId}/meta`,
      {
        method: "PATCH",
        body: JSON.stringify(meta),
      }
    ),

  combineScenes: (
    slug: string,
    body: { scene_a_id: string; scene_b_id: string }
  ) =>
    request<{
      created: { id: string; title: string }[];
      trashed: string[];
      parent_relpath: string;
      parent_order: string[];
    }>(`/api/projects/${encodeSlug(slug)}/scenes/combine`, {
      method: "POST",
      body: JSON.stringify(body),
    }),

  lineageUndoState: (slug: string) =>
    request<{
      can_undo: boolean;
      can_redo: boolean;
      records: {
        id: string;
        op: "combine" | "split" | "rewrite";
        inputs: string[];
        outputs: string[];
        undone: boolean;
        stale: boolean;
      }[];
    }>(`/api/projects/${encodeSlug(slug)}/scenes/lineage/undo-state`),

  lineageUndo: (slug: string) =>
    request<{
      focus_id: string | null;
      restored: string[];
      removed: string[];
    }>(`/api/projects/${encodeSlug(slug)}/scenes/lineage/undo`, {
      method: "POST",
    }),

  lineageRedo: (slug: string) =>
    request<{
      focus_id: string | null;
      restored: string[];
      removed: string[];
    }>(`/api/projects/${encodeSlug(slug)}/scenes/lineage/redo`, {
      method: "POST",
    }),

  listAnchors: (slug: string) =>
    request<{
      anchors: { slug: string; scene_id: string; scene_title: string }[];
    }>(`/api/projects/${encodeSlug(slug)}/scenes/xrefs/anchors`),

  enterChapterEdit: (slug: string, chapterId: string) =>
    request<import("./types").ChapterEditPayload>(
      `/api/projects/${encodeSlug(slug)}/chapters/${chapterId}/edit/enter`,
      { method: "POST" }
    ),

  checkpointChapterEdit: (
    slug: string,
    chapterId: string,
    body_html: string
  ) =>
    request(`/api/projects/${encodeSlug(slug)}/chapters/${chapterId}/edit/checkpoint`, {
      method: "POST",
      body: JSON.stringify({ body_html }),
    }),

  commitChapterEdit: (
    slug: string,
    chapterId: string,
    body: { body_html: string; annotations: Annotation[] }
  ) =>
    request<{
      ok: boolean;
      focus_id: string | null;
      order: string[];
      structural: boolean;
      tree: ManuscriptTree;
    }>(`/api/projects/${encodeSlug(slug)}/chapters/${chapterId}/edit/commit`, {
      method: "POST",
      body: JSON.stringify(body),
    }),

  discardChapterEdit: (slug: string, chapterId: string) =>
    request(`/api/projects/${encodeSlug(slug)}/chapters/${chapterId}/edit/discard`, {
      method: "POST",
    }),

  splitScene: (
    slug: string,
    body: {
      scene_id: string;
      before_html: string;
      after_html: string;
      cut_pos: number;
      major_break?: boolean;
    }
  ) =>
    request<{
      created: { id: string; title: string }[];
      trashed: string[];
      parent_relpath: string;
      parent_order: string[];
    }>(`/api/projects/${encodeSlug(slug)}/scenes/split`, {
      method: "POST",
      body: JSON.stringify(body),
    }),

  listLore: (slug: string, opts?: { category?: LoreCategory; trashed?: boolean }) => {
    const params = new URLSearchParams();
    if (opts?.category) params.set("category", opts.category);
    if (opts?.trashed) params.set("trashed", "true");
    const q = params.toString();
    return request<{ cards: LoreCard[] }>(
      `/api/projects/${encodeSlug(slug)}/lore${q ? `?${q}` : ""}`
    );
  },

  getLore: (slug: string, cardId: string) =>
    request<{ card: LoreCard }>(
      `/api/projects/${encodeSlug(slug)}/lore/${cardId}`
    ),

  createLore: (
    slug: string,
    body: Partial<LoreCard> & { name: string; category: LoreCategory }
  ) =>
    request<{ card: LoreCard }>(`/api/projects/${encodeSlug(slug)}/lore`, {
      method: "POST",
      body: JSON.stringify(body),
    }),

  patchLore: (slug: string, cardId: string, body: Partial<LoreCard>) =>
    request<{ card: LoreCard }>(
      `/api/projects/${encodeSlug(slug)}/lore/${cardId}`,
      {
        method: "PATCH",
        body: JSON.stringify(body),
      }
    ),

  deleteLore: (slug: string, cardId: string) =>
    request<{ card: LoreCard }>(
      `/api/projects/${encodeSlug(slug)}/lore/${cardId}`,
      { method: "DELETE" }
    ),

  restoreLore: (slug: string, cardId: string) =>
    request<{ card: LoreCard }>(
      `/api/projects/${encodeSlug(slug)}/lore/${cardId}/restore`,
      { method: "POST" }
    ),

  loreContext: (slug: string, sceneId: string) =>
    request<LoreContextResult>(
      `/api/projects/${encodeSlug(slug)}/lore/context?scene_id=${encodeURIComponent(sceneId)}`
    ),

  spellcheck: (slug: string, words: string[]) =>
    request<SpellcheckResult>(
      `/api/projects/${encodeSlug(slug)}/spellcheck`,
      {
        method: "POST",
        body: JSON.stringify({ words }),
      }
    ),

  addToDictionary: (slug: string, word: string) =>
    request<{ word: string }>(
      `/api/projects/${encodeSlug(slug)}/spellcheck/dictionary`,
      {
        method: "POST",
        body: JSON.stringify({ word }),
      }
    ),

  listAnnotations: (slug: string, sceneId: string) =>
    request<{ annotations: Annotation[] }>(
      `/api/projects/${encodeSlug(slug)}/scenes/${encodeURIComponent(sceneId)}/annotations`
    ),

  createAnnotation: (
    slug: string,
    sceneId: string,
    body: {
      body: string;
      from: number;
      to: number;
      quote?: string;
      prefix?: string;
      suffix?: string;
    }
  ) =>
    request<{ annotation: Annotation }>(
      `/api/projects/${encodeSlug(slug)}/scenes/${encodeURIComponent(sceneId)}/annotations`,
      {
        method: "POST",
        body: JSON.stringify(body),
      }
    ),

  patchAnnotation: (
    slug: string,
    annotationId: string,
    body: {
      body?: string;
      resolved?: boolean;
      anchor?: Partial<AnnotationAnchor>;
    }
  ) =>
    request<{ annotation: Annotation }>(
      `/api/projects/${encodeSlug(slug)}/annotations/${encodeURIComponent(annotationId)}`,
      {
        method: "PATCH",
        body: JSON.stringify(body),
      }
    ),

  deleteAnnotation: (slug: string, annotationId: string) =>
    request<{ ok: boolean; id: string }>(
      `/api/projects/${encodeSlug(slug)}/annotations/${encodeURIComponent(annotationId)}`,
      { method: "DELETE" }
    ),

  getProjectConfig: (slug: string) =>
    request<{ project: ProjectConfig }>(
      `/api/projects/${encodeSlug(slug)}/config`
    ),

  patchProjectConfig: (
    slug: string,
    body: {
      custom_styles?: CustomStyles;
      project_fonts?: ProjectFont[];
      footnote_placement?: string;
      footnote_marker_style?: "ordinal" | "symbol" | "id";
      chapter_heading_format?:
        | "bare-number"
        | "chapter-number"
        | "title"
        | "chapter-number-title";
      drop_caps?: DropCaps;
      export_font_colors?: boolean;
      figure_caption_numbers?: boolean;
      docx_mode?: "manuscript" | "book_import";
      docx_manuscript_font?: "times" | "courier";
      docx_scene_break?: "vellum" | "atticus";
      docx_embed_fonts?: boolean;
      manuscript_legal_name?: string;
      manuscript_address?: string;
      manuscript_phone?: string;
      manuscript_email?: string;
      manuscript_pronouns?: string;
      manuscript_affiliations?: string;
      html_profile?: "book" | "blog";
      emoji_font_mono?: string;
      emoji_font_color?: string;
      emoji_export?: "auto" | "color" | "mono";
      book_title?: string;
      book_subtitle?: string;
      content_note?: string;
      dedication?: string;
      copyright?: string;
      imprint_name?: string;
      isbn?: string;
      isbns?: { description: string; isbn: string }[];
      edition?: string;
      printer_line?: string;
      imprint_logo?: string | null;
      cover_image?: string | null;
      major_break_ornament?: string | null;
      default_chapter_header_image?: string | null;
      compile_targets?: string[];
      print?: {
        trim_id: string;
        custom_width: number;
        custom_height: number;
        custom_unit: "in" | "mm";
        bleed: boolean;
        interior: "mono" | "color";
        front_matter_folios: "none" | "roman";
        folio_placement: "bottom-center" | "bottom-outer" | "upper-outer";
        running_headers: boolean;
        chapter_recto: boolean;
        even_page_count: boolean;
        scale_type_for_trim: boolean;
        toc_tracking?: "auto" | "leaders" | "bands" | "none";
      };
      author?: string;
      shared?: boolean;
      title?: string;
      typography?: {
        builtin?: TypographyBuiltinToggles;
        custom?: CustomSubstitutionRule[];
      };
    }
  ) =>
    request<{ project: ProjectConfig }>(
      `/api/projects/${encodeSlug(slug)}/config`,
      { method: "PATCH", body: JSON.stringify(body) }
    ),

  getPreferences: () =>
    request<{ preferences: UserPreferences }>("/api/preferences"),

  patchPreferences: (body: { typography?: UserPreferences["typography"] }) =>
    request<{ preferences: UserPreferences }>("/api/preferences", {
      method: "PATCH",
      body: JSON.stringify(body),
    }),

  startCompile: (
    slug: string,
    body: {
      targets?: string[];
      profile?: string;
      include_ids?: string[];
      overrides?: {
        book_title?: string;
        book_subtitle?: string;
        content_note?: string;
        dedication?: string;
        copyright?: string;
        imprint_name?: string;
        isbn?: string;
        isbns?: { description: string; isbn: string }[];
        edition?: string;
        printer_line?: string;
        imprint_logo?: string | null;
        cover_image?: string | null;
        html_profile?: "book" | "blog";
        export_font_colors?: boolean;
        figure_caption_numbers?: boolean;
        docx_mode?: "manuscript" | "book_import";
        docx_manuscript_font?: "times" | "courier";
        docx_scene_break?: "vellum" | "atticus";
        docx_embed_fonts?: boolean;
        manuscript_legal_name?: string;
        manuscript_address?: string;
        manuscript_phone?: string;
        manuscript_email?: string;
        manuscript_pronouns?: string;
        manuscript_affiliations?: string;
        major_break_ornament?: string | null;
        default_chapter_header_image?: string | null;
        print?: {
          trim_id: string;
          custom_width: number;
          custom_height: number;
          custom_unit: "in" | "mm";
          bleed: boolean;
          interior: "mono" | "color";
          front_matter_folios: "none" | "roman";
          folio_placement: "bottom-center" | "bottom-outer" | "upper-outer";
          running_headers: boolean;
          chapter_recto: boolean;
          even_page_count: boolean;
          scale_type_for_trim: boolean;
          large_print?: boolean;
          toc_tracking?: "auto" | "leaders" | "bands" | "none";
        };
        footnote_placement?: string;
        footnote_marker_style?: "ordinal" | "symbol" | "id";
        emoji_export?: "auto" | "color" | "mono";
        emoji_font_mono?: string;
        emoji_font_color?: string;
        chapter_heading_format?:
          | "bare-number"
          | "chapter-number"
          | "title"
          | "chapter-number-title";
      };
    } = { targets: ["html"] }
  ) =>
    request<{ job_id: string; job: CompileJob }>(
      `/api/projects/${encodeSlug(slug)}/compile`,
      { method: "POST", body: JSON.stringify(body) }
    ),

  resetFrontMatter: (slug: string) =>
    request<{ ok: boolean; path: string }>(
      `/api/projects/${encodeSlug(slug)}/compile/reset-front-matter`,
      { method: "POST", body: "{}" }
    ),

  resetEpubFrontMatter: (slug: string) =>
    request<{ ok: boolean; path: string }>(
      `/api/projects/${encodeSlug(slug)}/compile/reset-epub-front-matter`,
      { method: "POST", body: "{}" }
    ),

  createFrontMatterFormat: (slug: string, format: "html" | "epub" | "print") =>
    request<{ format: string; path: string; title: string; tree: ManuscriptTree }>(
      `/api/projects/${encodeSlug(slug)}/front-matter/formats/${format}`,
      { method: "POST", body: "{}" }
    ),

  deleteFrontMatterFormat: (slug: string, format: "html" | "epub" | "print") =>
    request<{ ok: boolean; tree: ManuscriptTree }>(
      `/api/projects/${encodeSlug(slug)}/front-matter/formats/${format}`,
      { method: "DELETE" }
    ),

  getCompileJob: (slug: string, jobId: string) =>
    request<{ job: CompileJob }>(
      `/api/projects/${encodeSlug(slug)}/compile/${encodeURIComponent(jobId)}`
    ),

  downloadCompile: async (slug: string, jobId: string) => {
    const res = await fetch(
      `/api/projects/${encodeSlug(slug)}/compile/${encodeURIComponent(jobId)}/download`
    );
    if (!res.ok) {
      let detail = res.statusText;
      try {
        const body = await res.json();
        detail =
          typeof body.detail === "string"
            ? body.detail
            : JSON.stringify(body.detail ?? body);
      } catch {
        /* ignore */
      }
      throw new Error(`Save failed: ${detail}`);
    }
    const blob = await res.blob();
    const cd = res.headers.get("content-disposition") || "";
    const match = /filename\*=UTF-8''([^;]+)|filename="?([^";]+)"?/i.exec(cd);
    let filename: string | undefined;
    if (match?.[1]) {
      try {
        filename = decodeURIComponent(match[1]);
      } catch {
        filename = match[1];
      }
    } else if (match?.[2]) {
      filename = match[2];
    }
    return { blob, filename: filename || "manuscript-html.zip" };
  },

  listImages: (slug: string) =>
    request<{ images: AssetImage[] }>(
      `/api/projects/${encodeSlug(slug)}/assets/images`
    ),

  uploadImage: async (
    slug: string,
    file: File,
    opts?: { optimize?: boolean }
  ) => {
    return uploadOrReplaceImage(
      `/api/projects/${encodeSlug(slug)}/assets/images`,
      "POST",
      file,
      opts
    );
  },

  replaceImage: async (
    slug: string,
    name: string,
    file: File,
    opts?: { optimize?: boolean }
  ) => {
    return uploadOrReplaceImage(
      `/api/projects/${encodeSlug(slug)}/assets/images/${encodeURIComponent(name)}`,
      "PUT",
      file,
      opts
    );
  },

  getImageOptimizeJob: (slug: string, jobId: string) =>
    request<{ job: AssetOptimizeJob }>(
      `/api/projects/${encodeSlug(slug)}/assets/images/jobs/${encodeURIComponent(jobId)}`
    ),

  imageUrl: (slug: string, name: string) =>
    `/api/projects/${encodeSlug(slug)}/assets/images/${encodeURIComponent(name)}`,

  deleteImage: (slug: string, name: string) =>
    request<{
      item: {
        id: string;
        trash_type: "image";
        title: string;
        original_parent_title: string;
        deleted_at?: string;
        trashed?: boolean;
        name?: string;
      };
    }>(
      `/api/projects/${encodeSlug(slug)}/assets/images/${encodeURIComponent(name)}`,
      { method: "DELETE" }
    ),

  listRights: (slug: string) =>
    request<{ files: RightsFile[] }>(
      `/api/projects/${encodeSlug(slug)}/rights`
    ),

  uploadRights: async (slug: string, file: File, note?: string) => {
    const form = new FormData();
    form.append("file", file);
    if (note) form.append("note", note);
    const res = await fetch(`/api/projects/${encodeSlug(slug)}/rights`, {
      method: "POST",
      body: form,
    });
    if (!res.ok) {
      let detail = res.statusText;
      try {
        const body = await res.json();
        detail =
          typeof body.detail === "string"
            ? body.detail
            : JSON.stringify(body.detail ?? body);
      } catch {
        /* ignore */
      }
      throw new Error(detail || `HTTP ${res.status}`);
    }
    return (await res.json()) as { file: RightsFile };
  },

  rightsUrl: (slug: string, name: string, download = false) =>
    `/api/projects/${encodeSlug(slug)}/rights/${encodeURIComponent(name)}${
      download ? "?download=1" : ""
    }`,

  updateRightsNote: (slug: string, name: string, note: string) =>
    request<{ file: RightsFile }>(
      `/api/projects/${encodeSlug(slug)}/rights/${encodeURIComponent(name)}/note`,
      { method: "PUT", body: JSON.stringify({ note }) }
    ),

  deleteRights: (slug: string, name: string) =>
    request<{
      item: {
        id: string;
        trash_type: "rights";
        title: string;
        original_parent_title: string;
        deleted_at?: string;
        trashed?: boolean;
        name?: string;
      };
    }>(
      `/api/projects/${encodeSlug(slug)}/rights/${encodeURIComponent(name)}`,
      { method: "DELETE" }
    ),

  listProjectFonts: (slug: string) =>
    request<{ core: CoreFont[]; project_fonts: ProjectFont[] }>(
      `/api/projects/${encodeSlug(slug)}/fonts`
    ),

  addGoogleFont: (slug: string, family: string, weights?: number[]) =>
    request<{ font: ProjectFont; project_fonts: ProjectFont[] }>(
      `/api/projects/${encodeSlug(slug)}/fonts/google`,
      {
        method: "POST",
        body: JSON.stringify({ family, weights: weights ?? [400, 700] }),
      }
    ),

  uploadProjectFont: async (
    slug: string,
    opts: {
      family: string;
      licenseAck: boolean;
      fonts: File[];
      licenseFile?: File | null;
    }
  ) => {
    const form = new FormData();
    form.append("family", opts.family);
    form.append("license_ack", opts.licenseAck ? "true" : "false");
    for (const file of opts.fonts) {
      form.append("files", file);
    }
    if (opts.licenseFile) {
      form.append("license_file", opts.licenseFile);
    }
    const res = await fetch(
      `/api/projects/${encodeSlug(slug)}/fonts/upload`,
      { method: "POST", body: form }
    );
    if (!res.ok) {
      let detail = res.statusText;
      try {
        const body = await res.json();
        detail =
          typeof body.detail === "string"
            ? body.detail
            : JSON.stringify(body.detail ?? body);
      } catch {
        /* ignore */
      }
      throw new Error(detail || `HTTP ${res.status}`);
    }
    return (await res.json()) as {
      font: ProjectFont;
      project_fonts: ProjectFont[];
    };
  },

  deleteProjectFont: (slug: string, fontId: string) =>
    request<{ deleted: boolean; project_fonts: ProjectFont[] }>(
      `/api/projects/${encodeSlug(slug)}/fonts/${encodeURIComponent(fontId)}`,
      { method: "DELETE" }
    ),

  searchGoogleFonts: (q: string, limit = 25) =>
    request<{
      results: {
        id: string;
        family: string;
        category?: string;
        variants?: number[];
      }[];
    }>(
      `/api/fonts/google/search?q=${encodeURIComponent(q)}&limit=${limit}`
    ),

  coreFonts: () => request<{ fonts: CoreFont[] }>("/api/fonts/core"),

  patchFolder: (
    slug: string,
    body: {
      folder_relpath: string;
      title?: string;
      header_image?: string | null;
      clear_header_image?: boolean;
      subtitle?: string | null;
      clear_subtitle?: boolean;
      epigraph_quote?: string | null;
      clear_epigraph_quote?: boolean;
      epigraph_attribution?: string | null;
      clear_epigraph_attribution?: boolean;
    }
  ) =>
    request<{ folder: Record<string, unknown> }>(
      `/api/projects/${encodeSlug(slug)}/tree/folder`,
      { method: "PATCH", body: JSON.stringify(body) }
    ),

  listRestorePoints: (slug: string) =>
    request<{ restore_points: RestorePoint[] }>(
      `/api/projects/${encodeSlug(slug)}/restore-points`
    ),

  createRestorePoint: (
    slug: string,
    body: {
      reason: RestoreReason;
      scene_id?: string;
      body_html?: string;
      title?: string;
      label?: string | null;
    }
  ) =>
    request<{ restore_point: RestorePoint }>(
      `/api/projects/${encodeSlug(slug)}/restore-points`,
      { method: "POST", body: JSON.stringify(body) }
    ),

  getSceneAtRestorePoint: (slug: string, rpId: string, sceneId: string) =>
    request<SceneAtRestorePoint>(
      `/api/projects/${encodeSlug(slug)}/restore-points/${encodeURIComponent(rpId)}/scenes/${sceneId}`
    ),

  restoreSceneFromPoint: (slug: string, rpId: string, sceneId: string) =>
    request<RestoreSceneResult>(
      `/api/projects/${encodeSlug(slug)}/restore-points/${encodeURIComponent(rpId)}/scenes/${sceneId}/restore`,
      { method: "POST", body: "{}" }
    ),
};

export type WsHandlers = {
  onOpen?: () => void;
  onMessage?: (data: Record<string, unknown>) => void;
  onClose?: () => void;
  onError?: (ev: Event) => void;
};

export function connectProjectSocket(
  slug: string,
  handlers: WsHandlers = {}
): WebSocket {
  const proto = window.location.protocol === "https:" ? "wss" : "ws";
  const url = `${proto}://${window.location.host}/ws/projects/${encodeSlug(slug)}`;
  const ws = new WebSocket(url);
  ws.onopen = () => handlers.onOpen?.();
  ws.onclose = () => handlers.onClose?.();
  ws.onerror = (ev) => handlers.onError?.(ev);
  ws.onmessage = (ev) => {
    try {
      handlers.onMessage?.(JSON.parse(ev.data as string));
    } catch {
      /* ignore */
    }
  };
  return ws;
}
