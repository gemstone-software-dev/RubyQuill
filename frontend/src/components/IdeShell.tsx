import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  startTransition,
} from "react";
import {
  Panel,
  PanelGroup,
  PanelResizeHandle,
  type ImperativePanelHandle,
} from "react-resizable-panels";
import { Icon } from "@/components/ui/Icon";
import { AboutDialog } from "@/components/AboutDialog";
import { HelpButton } from "@/components/HelpButton";
import {
  helpTopicForSettingsTab,
  openHelp,
  type HelpTopic,
} from "@/lib/help";
import { api, connectProjectSocket, encodeSlug } from "@/api/client";
import type {
  AppConfig,
  AssetImage,
  CustomStyles,
  LockInfo,
  LockRequest,
  LoreCard,
  LoreCategory,
  LoreContextHit,
  ManuscriptTree,
  OpenProjectResult,
  ProjectConfig,
  ProjectFont,
  RestorePoint,
  RestoreReason,
  RightsFile,
  ChapterEditPayload,
  SceneDocument,
  SceneMeta,
  TrashItem,
  TrashItemDetail,
  TreeNode,
  UserPreferences,
} from "@/api/types";
import { formatFriendlyTime } from "@/lib/friendlyTime";
import { publishAssetOptimizeProgress } from "@/lib/assetOptimizeEvents";
import { setImageDisplayMtimes } from "@/lib/imageDisplay";
import { AppConfigDialog } from "@/components/AppConfigDialog";
import { CompileDialog } from "@/components/Editor/CompileDialog";
import {
  ProjectSettingsDialog,
  type SettingsTab,
} from "@/components/Editor/ProjectSettingsDialog";
import {
  Binder,
  type CreateNodeRequest,
  type CreateNodeResult,
  type DeleteNodeRequest,
  type MoveNodeRequest,
} from "@/components/Binder/Binder";
import {
  SceneEditor,
  type SceneEditorHandle,
} from "@/components/Editor/SceneEditor";
import { FolderPlaceholder } from "@/components/Editor/FolderPlaceholder";
import { RevisionCompareBar } from "@/components/Editor/RevisionCompareBar";
import {
  Inspector,
  type FolderFocus,
} from "@/components/Inspector/Inspector";
import { StatusBar } from "@/components/StatusBar/StatusBar";
import { ThemeToggle } from "@/components/ThemeToggle";
import { Button } from "@/components/ui/button";
import {
  computeMetrics,
  scopeStats,
  type SceneCounts,
  type TextMetrics,
} from "@/lib/metrics";
import { saveBackupBlob } from "@/lib/downloadBackup";
import {
  anchorsInHtml,
  getXrefIndex,
  indexFromTrees,
  setXrefIndex,
  type AnchorTarget,
  type LineageRecord,
} from "@/lib/xrefs";
import { getTabId, patchAppSession } from "@/lib/session";
import { cn } from "@/lib/utils";
import type { ProjectTabActions } from "@/components/Editor/EditorToolbar";

const LAYOUT_KEY = "rq.ide.layout";
const COLLAPSE_KEY = "rq.ide.inspectorCollapsed";

function lastSceneKey(slug: string): string {
  return `rq.ide.lastScene.${slug}`;
}

type Props = {
  slug: string;
  title: string;
  openResult: OpenProjectResult;
  onClose: () => void;
  onForceAcquire: () => Promise<void>;
  onProjectMeta?: (meta: { slug: string; title: string }) => void;
};

/** `cancelled`: the user declined a prompt. `busy`: already closing. */
type CloseOutcome = "closed" | "cancelled" | "busy";

declare global {
  interface Window {
    /** Set while a project is open. Rejects if the last save fails. */
    rubyquillPrepareClose?: () => Promise<CloseOutcome>;
  }
}

type CloudBackupBanner =
  | { kind: "error"; detail: string }
  | { kind: "success"; message: string }
  | null;

type ManuscriptMetricsIndex = {
  byScene: Map<string, SceneCounts>;
  byChapter: Map<string, SceneCounts>;
  manuscript: SceneCounts;
  sceneChapter: Map<string, string>;
};

type SessionBaselines = {
  scenes: Map<string, number>;
  chapters: Map<string, number>;
  manuscript: number;
};

function findFirstScene(node: TreeNode): string | null {
  if (node.type === "scene") return node.id;
  for (const child of node.children ?? []) {
    const found = findFirstScene(child);
    if (found) return found;
  }
  return null;
}

function sceneExistsInTree(node: TreeNode, id: string): boolean {
  if (node.type === "scene" && node.id === id) return true;
  for (const child of node.children ?? []) {
    if (sceneExistsInTree(child, id)) return true;
  }
  return false;
}

function readLastScene(slug: string, manuscript: ManuscriptTree): string | null {
  try {
    const id = localStorage.getItem(lastSceneKey(slug));
    if (!id) return null;
    if (sceneExistsInTree(manuscript.tree, id)) return id;
    if (manuscript.front_matter && sceneExistsInTree(manuscript.front_matter, id)) {
      return id;
    }
    if (manuscript.back_matter && sceneExistsInTree(manuscript.back_matter, id)) {
      return id;
    }
    return null;
  } catch {
    return null;
  }
}

function writeLastScene(slug: string, id: string): void {
  try {
    localStorage.setItem(lastSceneKey(slug), id);
  } catch {
    /* ignore quota / private mode */
  }
}

function emptyCounts(): SceneCounts {
  return { words: 0, characters: 0 };
}

function collectManuscriptMetrics(tree: TreeNode): ManuscriptMetricsIndex {
  const byScene = new Map<string, SceneCounts>();
  const byChapter = new Map<string, SceneCounts>();
  const sceneChapter = new Map<string, string>();
  const manuscript = emptyCounts();

  for (const section of tree.children ?? []) {
    if (section.type !== "section") continue;
    for (const chapter of section.children ?? []) {
      if (chapter.type !== "chapter") continue;
      const chapterCounts = emptyCounts();
      for (const scene of chapter.children ?? []) {
        if (scene.type !== "scene") continue;
        const counts: SceneCounts = {
          words: scene.word_count ?? 0,
          characters: scene.character_count ?? 0,
        };
        byScene.set(scene.id, counts);
        sceneChapter.set(scene.id, chapter.id);
        chapterCounts.words += counts.words;
        chapterCounts.characters += counts.characters;
      }
      byChapter.set(chapter.id, chapterCounts);
      manuscript.words += chapterCounts.words;
      manuscript.characters += chapterCounts.characters;
    }
  }

  return { byScene, byChapter, manuscript, sceneChapter };
}

function baselinesFromIndex(index: ManuscriptMetricsIndex): SessionBaselines {
  const scenes = new Map<string, number>();
  for (const [id, counts] of index.byScene) {
    scenes.set(id, counts.words);
  }
  const chapters = new Map<string, number>();
  for (const [id, counts] of index.byChapter) {
    chapters.set(id, counts.words);
  }
  return {
    scenes,
    chapters,
    manuscript: index.manuscript.words,
  };
}

function sumScenesExcept(
  byScene: Map<string, SceneCounts>,
  sceneIds: Iterable<string>,
  exceptId: string | null,
  live: SceneCounts | null
): SceneCounts {
  const total = emptyCounts();
  let includesExcept = false;
  for (const id of sceneIds) {
    if (id === exceptId) {
      includesExcept = true;
      continue;
    }
    const c = byScene.get(id);
    if (!c) continue;
    total.words += c.words;
    total.characters += c.characters;
  }
  if (exceptId && live && includesExcept) {
    total.words += live.words;
    total.characters += live.characters;
  }
  return total;
}

function chapterSceneIds(
  index: ManuscriptMetricsIndex,
  chapterId: string
): string[] {
  const ids: string[] = [];
  for (const [sceneId, chId] of index.sceneChapter) {
    if (chId === chapterId) ids.push(sceneId);
  }
  return ids;
}

function updateSceneTitle(node: TreeNode, sceneId: string, title: string): TreeNode {
  if (node.type === "scene" && node.id === sceneId) {
    return { ...node, title };
  }
  return {
    ...node,
    children: (node.children ?? []).map((c) =>
      updateSceneTitle(c, sceneId, title)
    ),
  };
}

function updateNodeTitle(node: TreeNode, id: string, title: string): TreeNode {
  if (node.id === id) {
    return { ...node, title };
  }
  return {
    ...node,
    children: (node.children ?? []).map((c) => updateNodeTitle(c, id, title)),
  };
}

function updateNodeMeta(
  node: TreeNode,
  id: string,
  meta: Record<string, unknown>,
  title?: string
): TreeNode {
  if (node.id === id) {
    return {
      ...node,
      title: title ?? node.title,
      meta: { ...(node.meta ?? {}), ...meta },
    };
  }
  return {
    ...node,
    children: (node.children ?? []).map((c) =>
      updateNodeMeta(c, id, meta, title)
    ),
  };
}

function findTreeNode(node: TreeNode, id: string): TreeNode | null {
  if (node.id === id) return node;
  for (const child of node.children ?? []) {
    const found = findTreeNode(child, id);
    if (found) return found;
  }
  return null;
}

function chapterFolderFocusFromTree(
  tree: TreeNode,
  chapterId: string,
  payload?: Pick<ChapterEditPayload, "chapter_relpath" | "chapter_title"> | null
): FolderFocus | null {
  const walk = (node: TreeNode, parentPath: string): FolderFocus | null => {
    const path = parentPath ? `${parentPath}/${node.id}` : node.id;
    if (node.id === chapterId && node.type === "chapter") {
      return {
        kind: "chapter",
        id: node.id,
        folderRelpath: payload?.chapter_relpath || path,
        title: node.title || payload?.chapter_title || "Chapter",
        meta: (node.meta as Record<string, unknown>) ?? {},
      };
    }
    for (const child of node.children ?? []) {
      const found = walk(child, path);
      if (found) return found;
    }
    return null;
  };
  const found = walk(tree, "");
  if (found) return found;
  if (!payload?.chapter_relpath) return null;
  return {
    kind: "chapter",
    id: chapterId,
    folderRelpath: payload.chapter_relpath,
    title: payload.chapter_title || "Chapter",
    meta: {},
  };
}

function firstSceneUnder(node: TreeNode): TreeNode | null {
  if (node.type === "scene") return node;
  for (const child of node.children ?? []) {
    const found = firstSceneUnder(child);
    if (found) return found;
  }
  return null;
}

function emptyMatter(type: "front_matter" | "back_matter", title: string): TreeNode {
  return {
    id: type === "front_matter" ? "front-matter-default" : "back-matter-default",
    type,
    title,
    children: [],
  };
}

/** All section / chapter / scene / matter ids for compile include defaults. */
function collectCompileIncludeIds(
  tree: TreeNode,
  frontMatter: TreeNode,
  backMatter: TreeNode
): Set<string> {
  const ids = new Set<string>();
  for (const section of tree.children ?? []) {
    if (section.type !== "section") continue;
    ids.add(section.id);
    for (const chapter of section.children ?? []) {
      if (chapter.type !== "chapter") continue;
      ids.add(chapter.id);
      for (const scene of chapter.children ?? []) {
        if (scene.type === "scene") ids.add(scene.id);
      }
    }
  }
  for (const scene of frontMatter.children ?? []) {
    if (scene.type === "scene") ids.add(scene.id);
  }
  for (const scene of backMatter.children ?? []) {
    if (scene.type === "scene") ids.add(scene.id);
  }
  return ids;
}

export function IdeShell({
  slug,
  title,
  openResult,
  onClose,
  onForceAcquire,
  onProjectMeta,
}: Props) {
  const [tree, setTree] = useState(openResult.tree.tree);
  const treeRef = useRef(tree);
  treeRef.current = tree;
  const [frontMatter, setFrontMatter] = useState<TreeNode>(
    () =>
      openResult.tree.front_matter ??
      emptyMatter("front_matter", "Front Matter")
  );
  const [backMatter, setBackMatter] = useState<TreeNode>(
    () =>
      openResult.tree.back_matter ?? emptyMatter("back_matter", "Back Matter")
  );
  const [trashItems, setTrashItems] = useState<TrashItem[]>([]);
  const [, setLock] = useState<LockInfo>(openResult.lock);
  const [mode, setMode] = useState(openResult.mode);
  const [callerSessionId] = useState(
    openResult.caller_session_id || openResult.lock.session_id
  );
  const [callerTabId] = useState(
    openResult.caller_tab_id || getTabId()
  );
  const [projectSlug, setProjectSlug] = useState(slug);
  const [projectTitle, setProjectTitle] = useState(title);
  const [sceneId, setSceneId] = useState<string | null>(() =>
    readLastScene(slug, openResult.tree) ??
    findFirstScene(openResult.tree.tree)
  );
  const [folderFocus, setFolderFocus] = useState<FolderFocus | null>(null);
  const [trashPreview, setTrashPreview] = useState<TrashItemDetail | null>(
    null
  );
  const [scene, setScene] = useState<SceneDocument | null>(null);
  const [html, setHtml] = useState("<p></p>");
  const [htmlEpoch, setHtmlEpoch] = useState(0);
  const [htmlSceneId, setHtmlSceneId] = useState<string | null>(null);
  const loadSceneSeq = useRef(0);
  const [recoverySteps, setRecoverySteps] = useState<unknown[]>([]);
  const [metrics, setMetrics] = useState<TextMetrics>({
    words: 0,
    characters: 0,
    pages: 0,
    tokens: 0,
  });
  const [msIndex, setMsIndex] = useState<ManuscriptMetricsIndex>(() =>
    collectManuscriptMetrics(openResult.tree.tree)
  );
  const [sessionBaselines, setSessionBaselines] = useState<SessionBaselines>(
    () => baselinesFromIndex(collectManuscriptMetrics(openResult.tree.tree))
  );
  const baselinesCapturedRef = useRef(true);
  const [saving, setSaving] = useState(false);
  const [fileBusy, setFileBusy] = useState(false);
  const [loreCards, setLoreCards] = useState<LoreCard[]>([]);
  const [loreTrashed, setLoreTrashed] = useState<LoreCard[]>([]);
  const [loreRelated, setLoreRelated] = useState<LoreContextHit[]>([]);
  const [assetImages, setAssetImages] = useState<AssetImage[]>([]);
  const [rightsFiles, setRightsFiles] = useState<RightsFile[]>([]);
  const sceneEditorRef = useRef<SceneEditorHandle | null>(null);
  const [editorMode, setEditorMode] = useState<"scene" | "chapter">("scene");
  const [chapterEdit, setChapterEdit] = useState<ChapterEditPayload | null>(
    openResult.chapter_edit ?? null
  );
  const chapterEditRef = useRef<ChapterEditPayload | null>(
    openResult.chapter_edit ?? null
  );
  const [caretSceneId, setCaretSceneId] = useState<string | null>(null);
  const [scrollToChapterSceneId, setScrollToChapterSceneId] = useState<
    string | null
  >(null);
  const [lineageRecords, setLineageRecords] = useState<LineageRecord[]>([]);
  const [serverAnchors, setServerAnchors] = useState<AnchorTarget[]>([]);
  const liveAnchorsBySceneRef = useRef(new Map<string, AnchorTarget[]>());
  const [scrollToAnchor, setScrollToAnchor] = useState<string | null>(null);
  const [selectedLoreId, setSelectedLoreId] = useState<string | null>(null);
  const [customStyles, setCustomStyles] = useState<CustomStyles | undefined>();
  const [projectFonts, setProjectFonts] = useState<ProjectFont[]>([]);
  const [projectConfig, setProjectConfig] = useState<ProjectConfig | null>(
    null
  );
  const [userPreferences, setUserPreferences] = useState<UserPreferences | null>(
    null
  );
  const [compileOpen, setCompileOpen] = useState(false);
  const [compileIncludeIds, setCompileIncludeIds] = useState<Set<string> | null>(
    null
  );
  const [compareOpen, setCompareOpen] = useState(false);
  const [comparePoints, setComparePoints] = useState<RestorePoint[]>([]);
  const [compareTipId, setCompareTipId] = useState<string | null>(null);
  const [compareBaseId, setCompareBaseId] = useState<string | null>(null);
  const [compareBaseHtml, setCompareBaseHtml] = useState<string | null>(null);
  const [compareChangeCount, setCompareChangeCount] = useState(0);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [settingsTab, setSettingsTab] = useState<SettingsTab>("general");
  const [aboutOpen, setAboutOpen] = useState(false);
  const [appConfigOpen, setAppConfigOpen] = useState(false);
  const [sharedProject] = useState(Boolean(openResult.shared));
  const [lockId, setLockId] = useState(openResult.lock.lock_id || "");
  const [incomingLockReq, setIncomingLockReq] = useState<LockRequest | null>(
    null
  );
  const [lockReqBusy, setLockReqBusy] = useState(false);
  const [requestingLock, setRequestingLock] = useState(false);
  const [requestStatus, setRequestStatus] = useState<string | null>(null);
  const [syncWarning, setSyncWarning] = useState<{
    reqId: string;
    holderLabel: string;
  } | null>(null);
  const [flushIdleMs, setFlushIdleMs] = useState(45_000);
  const [flushMaxMs, setFlushMaxMs] = useState(180_000);
  const [flushNonSharedMs, setFlushNonSharedMs] = useState(30_000);
  const [cloudBackupEnabled, setCloudBackupEnabled] = useState(false);
  const [cloudBackupIntervalMs, setCloudBackupIntervalMs] = useState(
    6 * 60 * 60 * 1000
  );
  const [cloudBackupBanner, setCloudBackupBanner] =
    useState<CloudBackupBanner>(null);

  const applyCloudBackupConfig = useCallback((cfg: AppConfig) => {
    const cb = cfg.cloud_backup;
    setCloudBackupEnabled(Boolean(cb?.enabled));
    const secs = Number(cb?.frequency_seconds ?? 6 * 60 * 60);
    setCloudBackupIntervalMs(
      Number.isFinite(secs) && secs >= 0 ? secs * 1000 : 6 * 60 * 60 * 1000
    );
  }, []);
  const [footnoteMarkerStyle, setFootnoteMarkerStyle] = useState<
    "ordinal" | "symbol" | "id"
  >("ordinal");
  const [inspectorCollapsed, setInspectorCollapsed] = useState(() => {
    try {
      return localStorage.getItem(COLLAPSE_KEY) === "1";
    } catch {
      return false;
    }
  });
  const inspectorRef = useRef<ImperativePanelHandle>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const checkpointIdRef = useRef<string | null>(null);
  const dirtyRef = useRef(false);
  const userActiveRef = useRef(false);
  const lastActivityRef = useRef(Date.now());
  const lastFlushRef = useRef(Date.now());
  const htmlRef = useRef(html);
  const sceneIdRef = useRef(sceneId);
  const modeRef = useRef(mode);
  const closingRef = useRef(false);
  const restoreInputRef = useRef<HTMLInputElement>(null);

  const readOnly = mode !== "read_write";

  const openSettings = useCallback((tab: SettingsTab = "general") => {
    setSettingsTab(tab);
    setSettingsOpen(true);
  }, []);

  useEffect(() => {
    htmlRef.current = html;
  }, [html]);
  useEffect(() => {
    sceneIdRef.current = sceneId;
  }, [sceneId]);

  useEffect(() => {
    if (!sceneId) return;
    writeLastScene(projectSlug, sceneId);
  }, [projectSlug, sceneId]);
  useEffect(() => {
    modeRef.current = mode;
  }, [mode]);

  useEffect(() => {
    void patchAppSession({
      open_project_slug: projectSlug,
      active_tab_id: callerTabId,
    }).catch(console.error);
  }, [projectSlug, callerTabId]);

  // Cross-tab lock notification
  useEffect(() => {
    let bc: BroadcastChannel | null = null;
    try {
      bc = new BroadcastChannel("rq-lock");
      bc.onmessage = (ev) => {
        const data = ev.data as { type?: string; slug?: string; tab_id?: string };
        if (data?.type !== "lock_stolen") return;
        if (data.slug !== projectSlug) return;
        if (data.tab_id === callerTabId) return;
        setMode("read_only");
      };
    } catch {
      /* ignore */
    }
    return () => bc?.close();
  }, [projectSlug, callerTabId]);

  useEffect(() => {
    void api
      .getAppConfig()
      .then((r) => {
        setFlushIdleMs((r.config.wal_idle_flush_seconds ?? 45) * 1000);
        setFlushMaxMs((r.config.wal_max_flush_seconds ?? 180) * 1000);
        setFlushNonSharedMs(
          (r.config.wal_checkpoint_interval_seconds ?? 30) * 1000
        );
        applyCloudBackupConfig(r.config);
      })
      .catch(() => undefined);
  }, [applyCloudBackupConfig]);

  // WebSocket heartbeat + WAL channel
  useEffect(() => {
    const ws = connectProjectSocket(projectSlug, {
      onOpen: () => {
        if (mode !== "read_write") return;
        ws.send(
          JSON.stringify({
            type: "hello",
            session_id: callerSessionId,
            tab_id: callerTabId,
          })
        );
      },
      onMessage: (data) => {
        const t = String(data.type ?? "");
        if (t === "asset_optimize_progress") {
          publishAssetOptimizeProgress(data);
          return;
        }
        if (t === "lock_lost") {
          setMode("read_only");
          setIncomingLockReq(null);
          const nextLock = data.lock as LockInfo | undefined;
          if (nextLock && typeof nextLock.session_id === "string") {
            setLock(nextLock);
          }
          window.alert(
            String(data.message || "Edit lock lost — switched to read-only.")
          );
          return;
        }
        if (t === "lock_requested" && mode === "read_write") {
          const req = data.request as LockRequest | undefined;
          if (req?.req_id) setIncomingLockReq(req);
          if (data.auto_yield_due && req?.req_id) {
            void (async () => {
              try {
                if (chapterEditRef.current) {
                  const committed = await commitChapterEdit({
                    confirmStructural: true,
                  });
                  if (!committed && chapterEditRef.current) return;
                }
                await api.respondLock(projectSlug, {
                  req_id: req.req_id,
                  action: "yield",
                  tab_id: callerTabId,
                  scene_id: sceneIdRef.current || undefined,
                  body_html: dirtyRef.current ? htmlRef.current : undefined,
                });
                setMode("read_only");
                setIncomingLockReq(null);
              } catch (e) {
                console.error(e);
              }
            })();
          }
        }
        if (t === "hello_ack" && data.lock) {
          const next = data.lock as LockInfo;
          setLock(next);
          if (next.lock_id) setLockId(next.lock_id);
        }
      },
    });
    wsRef.current = ws;
    const hb = window.setInterval(() => {
      if (ws.readyState === WebSocket.OPEN && mode === "read_write") {
        const active = userActiveRef.current;
        userActiveRef.current = false;
        ws.send(
          JSON.stringify({
            type: "heartbeat",
            session_id: callerSessionId,
            tab_id: callerTabId,
            active,
            lock_id: lockId || undefined,
          })
        );
      }
    }, 10_000);
    return () => {
      window.clearInterval(hb);
      ws.close();
      wsRef.current = null;
    };
  }, [projectSlug, callerSessionId, callerTabId, mode, lockId]);

  const loadScene = useCallback(
    async (id: string) => {
      const seq = ++loadSceneSeq.current;
      const doc = await api.getScene(projectSlug, id);
      if (seq !== loadSceneSeq.current) return;
      setScene(doc);
      setRecoverySteps(doc.recovery_steps ?? []);
      const nextHtml = doc.body_html || "<p></p>";
      htmlRef.current = nextHtml;
      setHtml(nextHtml);
      setHtmlSceneId(id);
      setHtmlEpoch((n) => n + 1);
      checkpointIdRef.current = doc.last_checkpoint_id ?? null;
      dirtyRef.current = false;
      const m = computeMetrics(doc.body_html || "");
      setMetrics(m);
    },
    [projectSlug]
  );

  useEffect(() => {
    if (!sceneId || chapterEditRef.current) return;
    void loadScene(sceneId).catch(console.error);
  }, [sceneId, loadScene, chapterEdit]);

  // Keep manuscript count index in sync with binder tree; freeze session
  // baselines only on the first IdeShell binder snapshot (already seeded).
  useEffect(() => {
    const next = collectManuscriptMetrics(tree);
    setMsIndex(next);
    if (!baselinesCapturedRef.current) {
      baselinesCapturedRef.current = true;
      setSessionBaselines(baselinesFromIndex(next));
    }
  }, [tree]);

  const patchSceneCounts = useCallback(
    (id: string, counts: SceneCounts) => {
      setMsIndex((prev) => {
        if (!prev.byScene.has(id) && !prev.sceneChapter.has(id)) {
          // Matter / unknown scene — manuscript index unchanged
          return prev;
        }
        const byScene = new Map(prev.byScene);
        byScene.set(id, counts);
        const chapterId = prev.sceneChapter.get(id);
        const byChapter = new Map(prev.byChapter);
        if (chapterId) {
          const chapterTotal = emptyCounts();
          for (const [sid, chId] of prev.sceneChapter) {
            if (chId !== chapterId) continue;
            const c = sid === id ? counts : byScene.get(sid) ?? emptyCounts();
            chapterTotal.words += c.words;
            chapterTotal.characters += c.characters;
          }
          byChapter.set(chapterId, chapterTotal);
        }
        const manuscript = emptyCounts();
        for (const c of byScene.values()) {
          manuscript.words += c.words;
          manuscript.characters += c.characters;
        }
        return {
          byScene,
          byChapter,
          manuscript,
          sceneChapter: prev.sceneChapter,
        };
      });
      setTree((prev) => {
        const patchNode = (node: TreeNode): TreeNode => {
          if (node.type === "scene" && node.id === id) {
            return {
              ...node,
              word_count: counts.words,
              character_count: counts.characters,
            };
          }
          if (!node.children?.length) return node;
          return {
            ...node,
            children: node.children.map(patchNode),
          };
        };
        return patchNode(prev);
      });
    },
    []
  );

  const refreshAnchors = useCallback(async () => {
    try {
      const anchors = await api.listAnchors(projectSlug);
      setServerAnchors(
        anchors.anchors.map((anchor) => ({
          slug: anchor.slug,
          sceneId: anchor.scene_id,
          sceneTitle: anchor.scene_title,
        }))
      );
    } catch (e) {
      console.error(e);
    }
  }, [projectSlug]);

  const refreshBinder = useCallback(async () => {
    const [binder, trash] = await Promise.all([
      api.getTree(projectSlug),
      api.listTrash(projectSlug),
    ]);
    setTree(binder.tree);
    setFrontMatter(
      binder.front_matter ?? emptyMatter("front_matter", "Front Matter")
    );
    setBackMatter(
      binder.back_matter ?? emptyMatter("back_matter", "Back Matter")
    );
    setTrashItems(trash.items);
    try {
      const [lineage, anchors] = await Promise.all([
        api.lineageUndoState(projectSlug),
        api.listAnchors(projectSlug),
      ]);
      setLineageRecords(
        lineage.records.map((record) => ({
          id: record.id,
          op: record.op,
          inputs: record.inputs,
          outputs: record.outputs,
          undone: record.undone,
          stale: record.stale,
        }))
      );
      setServerAnchors(
        anchors.anchors.map((anchor) => ({
          slug: anchor.slug,
          sceneId: anchor.scene_id,
          sceneTitle: anchor.scene_title,
        }))
      );
    } catch (e) {
      console.error(e);
    }
  }, [projectSlug]);

  useEffect(() => {
    void refreshBinder();
  }, [refreshBinder]);

  const refreshImages = useCallback(async () => {
    const res = await api.listImages(projectSlug);
    setAssetImages(res.images);
    setImageDisplayMtimes(res.images);
  }, [projectSlug]);

  const refreshRights = useCallback(async () => {
    const res = await api.listRights(projectSlug);
    setRightsFiles(res.files);
  }, [projectSlug]);

  const refreshLore = useCallback(async () => {
    const [active, trash] = await Promise.all([
      api.listLore(projectSlug),
      api.listLore(projectSlug, { trashed: true }),
    ]);
    setLoreCards(active.cards);
    setLoreTrashed(trash.cards);
  }, [projectSlug]);

  const refreshRelated = useCallback(async () => {
    if (!sceneId) {
      setLoreRelated([]);
      return;
    }
    try {
      const ctx = await api.loreContext(projectSlug, sceneId);
      setLoreRelated(ctx.hits);
    } catch {
      setLoreRelated([]);
    }
  }, [projectSlug, sceneId]);

  useEffect(() => {
    void refreshLore().catch(console.error);
  }, [refreshLore]);

  useEffect(() => {
    void refreshImages().catch(console.error);
  }, [refreshImages]);

  useEffect(() => {
    void refreshRights().catch(console.error);
  }, [refreshRights]);

  useEffect(() => {
    void api.listTrash(projectSlug).then((r) => setTrashItems(r.items)).catch(console.error);
  }, [projectSlug]);

  useEffect(() => {
    void api
      .getProjectConfig(projectSlug)
      .then((res) => {
        setProjectConfig(res.project);
        setCustomStyles(res.project.custom_styles);
        setProjectFonts(res.project.project_fonts || []);
        const style = res.project.footnote_marker_style;
        setFootnoteMarkerStyle(
          style === "symbol" || style === "id" || style === "ordinal"
            ? style
            : "ordinal"
        );
      })
      .catch(console.error);
  }, [projectSlug]);

  useEffect(() => {
    void api
      .getPreferences()
      .then((res) => setUserPreferences(res.preferences))
      .catch(console.error);
  }, []);

  useEffect(() => {
    if (settingsOpen) return;
    void api
      .getPreferences()
      .then((res) => setUserPreferences(res.preferences))
      .catch(() => {
        /* ignore transient errors after close */
      });
  }, [settingsOpen]);

  useEffect(() => {
    void refreshRelated().catch(console.error);
  }, [refreshRelated]);

  const onCreateLore = useCallback(
    async (category: LoreCategory, name?: string) => {
      if (readOnly) return;
      const res = await api.createLore(projectSlug, {
        category,
        name: name?.trim() || "Untitled",
      });
      await refreshLore();
      setSelectedLoreId(res.card.id);
      await refreshRelated();
    },
    [projectSlug, readOnly, refreshLore, refreshRelated]
  );

  const onSaveLore = useCallback(
    async (cardId: string, patch: Partial<LoreCard>) => {
      if (readOnly) return;
      await api.patchLore(projectSlug, cardId, patch);
      await refreshLore();
      await refreshRelated();
    },
    [projectSlug, readOnly, refreshLore, refreshRelated]
  );

  const onDeleteLore = useCallback(
    async (cardId: string) => {
      if (readOnly) return;
      await api.deleteLore(projectSlug, cardId);
      setSelectedLoreId(null);
      await refreshLore();
      await refreshRelated();
    },
    [projectSlug, readOnly, refreshLore, refreshRelated]
  );

  const onRestoreLore = useCallback(
    async (cardId: string) => {
      if (readOnly) return;
      await api.restoreLore(projectSlug, cardId);
      setSelectedLoreId(cardId);
      await refreshLore();
      await refreshRelated();
    },
    [projectSlug, readOnly, refreshLore, refreshRelated]
  );

  const chapterAnnotationsForCommit = useCallback(() => {
    const live = sceneEditorRef.current?.getLiveAnnotations() ?? [];
    const base = chapterEditRef.current?.annotations ?? [];
    const byId = new Map(base.map((ann) => [ann.id, ann]));
    return live.map((hit) => {
      const ann = byId.get(hit.id);
      if (!ann) {
        return {
          version: 1,
          id: hit.id,
          review_id: null,
          scene_id: caretSceneId || chapterEditRef.current?.first_scene_id || "",
          kind: "comment",
          author_id: "",
          author_display: "",
          created_at: "",
          updated_at: "",
          body: hit.body,
          resolved: false,
          resolved_at: null,
          resolved_by: null,
          parent_id: null,
          anchor: {
            from: hit.from,
            to: hit.to,
            quote: hit.quote,
            prefix: "",
            suffix: "",
          },
        };
      }
      return {
        ...ann,
        anchor: {
          ...ann.anchor,
          from: hit.from,
          to: hit.to,
          quote: hit.quote || ann.anchor.quote,
        },
      };
    });
  }, []);

  const commitChapterEdit = useCallback(
    async (opts?: { confirmStructural?: boolean }) => {
      const session = chapterEditRef.current;
      if (!session || readOnly) return null;
      const htmlNow = sceneEditorRef.current?.getHTML() || htmlRef.current;
      if (opts?.confirmStructural) {
        const dividerCount = (htmlNow.match(/rq-scene-divider/g) || []).length;
        const originalScenes = (session.original_order || []).filter((id) =>
          (session.scenes || []).some((s) => s.id === id)
        ).length;
        if (dividerCount !== Math.max(0, originalScenes - 1)) {
          const ok = window.confirm(
            "Scene splits or merges will be written back to the binder. Continue?"
          );
          if (!ok) return null;
        }
      }
      const result = await api.commitChapterEdit(projectSlug, session.chapter_id, {
        body_html: htmlNow,
        annotations: chapterAnnotationsForCommit(),
      });
      chapterEditRef.current = null;
      setChapterEdit(null);
      setEditorMode("scene");
      dirtyRef.current = false;
      setTree(result.tree.tree);
      if (result.tree.front_matter) setFrontMatter(result.tree.front_matter);
      if (result.tree.back_matter) setBackMatter(result.tree.back_matter);
      setFolderFocus(null);
      if (result.focus_id) {
        setSceneId(result.focus_id);
      }
      void refreshAnchors();
      return result;
    },
    [projectSlug, readOnly, chapterAnnotationsForCommit, caretSceneId, refreshAnchors]
  );

  const discardChapterEdit = useCallback(async () => {
    const session = chapterEditRef.current;
    if (!session) return;
    await api.discardChapterEdit(projectSlug, session.chapter_id);
    chapterEditRef.current = null;
    setChapterEdit(null);
    setEditorMode("scene");
    setFolderFocus(null);
    dirtyRef.current = false;
    if (sceneIdRef.current) void loadScene(sceneIdRef.current);
  }, [projectSlug, loadScene]);

  const checkpoint = useCallback(
    async (opts?: { gitCommit?: boolean }) => {
      if (chapterEditRef.current && !readOnly) {
        setSaving(true);
        try {
          await api.checkpointChapterEdit(
            projectSlug,
            chapterEditRef.current.chapter_id,
            sceneEditorRef.current?.getHTML() || htmlRef.current
          );
          dirtyRef.current = false;
          void refreshAnchors();
        } finally {
          setSaving(false);
        }
        return;
      }
      const id = sceneIdRef.current;
      if (!id || readOnly) return;
      setSaving(true);
      try {
        const result = await api.checkpoint(projectSlug, id, {
          body_html: sceneEditorRef.current?.getHTML() || htmlRef.current,
          title: scene?.meta.title,
          git_commit: Boolean(opts?.gitCommit),
          summary: opts?.gitCommit ? "manual save" : "auto checkpoint",
        });
        if (result.checkpoint_id) {
          checkpointIdRef.current = result.checkpoint_id;
        }
        const fallback = computeMetrics(htmlRef.current);
        patchSceneCounts(id, {
          words: result.word_count ?? fallback.words,
          characters: result.character_count ?? fallback.characters,
        });
        dirtyRef.current = false;
        void refreshAnchors();
      } finally {
        setSaving(false);
      }
    },
    [projectSlug, readOnly, scene?.meta.title, patchSceneCounts, refreshAnchors]
  );

  const enterChapterEdit = useCallback(
    async (chapterId: string, resume?: ChapterEditPayload | null) => {
      if (chapterEditRef.current?.chapter_id === chapterId && !resume) return;
      if (chapterEditRef.current && chapterEditRef.current.chapter_id !== chapterId) {
        const committed = await commitChapterEdit({ confirmStructural: true });
        if (!committed && chapterEditRef.current) return;
      } else if (dirtyRef.current && !readOnly && sceneIdRef.current) {
        await checkpoint();
      }
      const payload = resume ?? (await api.enterChapterEdit(projectSlug, chapterId));
      chapterEditRef.current = payload;
      setChapterEdit(payload);
      setEditorMode("chapter");
      setFolderFocus(
        chapterFolderFocusFromTree(treeRef.current, payload.chapter_id, payload)
      );
      const nextHtml = payload.body_html || "<p></p>";
      htmlRef.current = nextHtml;
      setHtml(nextHtml);
      setHtmlSceneId(`chapter:${payload.chapter_id}`);
      setHtmlEpoch((n) => n + 1);
      setMetrics(computeMetrics(nextHtml));
      setRecoverySteps(payload.recovery_steps ?? []);
      dirtyRef.current = Boolean(resume);
      setCaretSceneId(payload.first_scene_id);
      setScrollToChapterSceneId(sceneIdRef.current || payload.first_scene_id);
    },
    [checkpoint, commitChapterEdit, projectSlug, readOnly]
  );

  useEffect(() => {
    if (!chapterEdit || !caretSceneId) return;
    let cancelled = false;
    void api
      .getScene(projectSlug, caretSceneId)
      .then((doc) => {
        if (!cancelled) setScene(doc);
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [chapterEdit, caretSceneId, projectSlug]);

  useEffect(() => {
    if (openResult.chapter_edit?.chapter_id) {
      void enterChapterEdit(
        openResult.chapter_edit.chapter_id,
        openResult.chapter_edit
      );
    }
    // Resume once on mount.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const createRestorePoint = useCallback(
    async (reason: RestoreReason) => {
      if (readOnly) return null;
      if (chapterEditRef.current) {
        const committed = await commitChapterEdit({
          confirmStructural: true,
        });
        if (!committed) return null;
        setSaving(true);
        try {
          const { restore_point } = await api.createRestorePoint(projectSlug, {
            reason,
          });
          dirtyRef.current = false;
          return restore_point;
        } finally {
          setSaving(false);
        }
      }
      setSaving(true);
      try {
        const id = sceneIdRef.current;
        const body =
          id != null
            ? {
                reason,
                scene_id: id,
                body_html: htmlRef.current,
                title: scene?.meta.title,
              }
            : { reason };
        const { restore_point } = await api.createRestorePoint(projectSlug, body);
        dirtyRef.current = false;
        if (restore_point.checkpoint_id) {
          checkpointIdRef.current = restore_point.checkpoint_id;
        }
        if (id) {
          const fallback = computeMetrics(htmlRef.current);
          patchSceneCounts(id, {
            words: restore_point.word_count ?? fallback.words,
            characters:
              restore_point.character_count ?? fallback.characters,
          });
        }
        void refreshAnchors();
        return restore_point;
      } finally {
        setSaving(false);
      }
    },
    [projectSlug, readOnly, scene?.meta.title, patchSceneCounts, commitChapterEdit, refreshAnchors]
  );

  // Idle / max flush when dirty (shared uses cloud-friendly cadence)
  useEffect(() => {
    const tickMs = sharedProject ? 5_000 : flushNonSharedMs;
    const t = window.setInterval(() => {
      if (!dirtyRef.current || readOnly) return;
      const now = Date.now();
      if (sharedProject) {
        const idle = now - lastActivityRef.current >= flushIdleMs;
        const maxed = now - lastFlushRef.current >= flushMaxMs;
        if (idle || maxed) {
          lastFlushRef.current = now;
          void checkpoint();
        }
      } else {
        lastFlushRef.current = now;
        void checkpoint();
      }
    }, tickMs);
    return () => window.clearInterval(t);
  }, [
    checkpoint,
    readOnly,
    sharedProject,
    flushIdleMs,
    flushMaxMs,
    flushNonSharedMs,
  ]);

  const selectScene = useCallback(
    async (id: string) => {
      setTrashPreview(null);
      setFolderFocus(null);
      if (chapterEditRef.current) {
        const committed = await commitChapterEdit({ confirmStructural: true });
        if (!committed && chapterEditRef.current) return;
      }
      if (id === sceneIdRef.current) return;
      if (dirtyRef.current && !readOnly) {
        await checkpoint();
      }
      setSceneId(id);
    },
    [checkpoint, commitChapterEdit, readOnly]
  );

  const selectFolder = useCallback(
    async (focus: FolderFocus | null) => {
      if (focus?.kind === "chapter" && editorMode === "chapter") {
        await enterChapterEdit(focus.id);
        return;
      }
      if (chapterEditRef.current) {
        const committed = await commitChapterEdit({ confirmStructural: true });
        if (!committed && chapterEditRef.current) return;
      }
      if (dirtyRef.current && !readOnly && sceneIdRef.current) {
        await checkpoint();
      }
      setTrashPreview(null);
      setFolderFocus(focus);
      if (focus && inspectorCollapsed) {
        inspectorRef.current?.expand();
        setInspectorCollapsed(false);
      }
    },
    [checkpoint, commitChapterEdit, editorMode, enterChapterEdit, readOnly, inspectorCollapsed]
  );

  const onSaveFolderMeta = useCallback(
    async (
      folderRelpath: string,
      patch: {
        title?: string;
        subtitle?: string | null;
        clear_subtitle?: boolean;
        epigraph_quote?: string | null;
        clear_epigraph_quote?: boolean;
        epigraph_attribution?: string | null;
        clear_epigraph_attribution?: boolean;
        header_image?: string | null;
        clear_header_image?: boolean;
      }
    ) => {
      if (readOnly) return;
      const res = await api.patchFolder(projectSlug, {
        folder_relpath: folderRelpath,
        ...patch,
      });
      const folder = res.folder;
      const id = String(folder.id ?? folderFocus?.id ?? "");
      const nextTitle = String(folder.title ?? folderFocus?.title ?? "");
      if (id) {
        setTree((prev) => updateNodeMeta(prev, id, folder, nextTitle));
      }
      setFolderFocus((prev) =>
        prev && prev.folderRelpath === folderRelpath
          ? {
              ...prev,
              title: nextTitle || prev.title,
              meta: { ...prev.meta, ...folder },
            }
          : prev
      );
      if (
        nextTitle &&
        chapterEditRef.current &&
        chapterEditRef.current.chapter_id === id
      ) {
        const next = { ...chapterEditRef.current, chapter_title: nextTitle };
        chapterEditRef.current = next;
        setChapterEdit(next);
      }
    },
    [projectSlug, readOnly, folderFocus?.id, folderFocus?.title]
  );

  const onRecoveryApplied = useCallback(() => {
    setRecoverySteps([]);
  }, []);

  const onHtmlChange = useCallback((next: string) => {
    dirtyRef.current = true;
    userActiveRef.current = true;
    lastActivityRef.current = Date.now();
    htmlRef.current = next;
    setHtml(next);
    setHtmlSceneId(
      chapterEditRef.current
        ? `chapter:${chapterEditRef.current.chapter_id}`
        : sceneIdRef.current
    );
    startTransition(() => {
      setMetrics(computeMetrics(next));
    });
  }, []);

  useEffect(() => {
    if (openResult.git_conflict) {
      window.alert(
        "Local and imported git histories diverged. Use Revision Compare to review differences."
      );
    }
  }, [openResult.git_conflict]);

  const onSteps = useCallback(
    (steps: unknown[]) => {
      if (readOnly) return;
      userActiveRef.current = true;
      lastActivityRef.current = Date.now();
      const ws = wsRef.current;
      if (chapterEditRef.current) {
        if (ws && ws.readyState === WebSocket.OPEN) {
          ws.send(
            JSON.stringify({
              type: "chapter_wal_steps",
              chapter_id: chapterEditRef.current.chapter_id,
              steps,
              lock_id: lockId || undefined,
            })
          );
        }
        return;
      }
      if (!sceneIdRef.current) return;
      if (ws && ws.readyState === WebSocket.OPEN) {
        ws.send(
          JSON.stringify({
            type: "wal_steps",
            scene_id: sceneIdRef.current,
            steps,
            parent_checkpoint: checkpointIdRef.current,
            lock_id: lockId || undefined,
          })
        );
      } else {
        void api.appendWalSteps(
          projectSlug,
          sceneIdRef.current,
          steps,
          checkpointIdRef.current
        );
      }
    },
    [readOnly, projectSlug, lockId]
  );

  const onReorder = useCallback(
    async (folderRelpath: string, order: string[]) => {
      await api.reorder(projectSlug, folderRelpath, order);
      // Optimistically reorder local tree by reloading open tree would be heavier;
      // mutate children order in place.
      setTree((prev) => reorderInTree(prev, order));
    },
    [projectSlug]
  );

  const onRenameNode = useCallback(
    async (
      kind: "section" | "chapter" | "scene" | "break",
      id: string,
      folderRelpath: string,
      title: string
    ) => {
      if (readOnly) return;
      if (kind === "scene") {
        const res = await api.patchSceneMeta(projectSlug, id, { title });
        setTree((prev) => updateNodeTitle(prev, id, res.meta.title));
        setFrontMatter((prev) => updateNodeTitle(prev, id, res.meta.title));
        setBackMatter((prev) => updateNodeTitle(prev, id, res.meta.title));
        setScene((prev) =>
          prev && prev.id === id
            ? { ...prev, meta: res.meta, title: res.meta.title }
            : prev
        );
        return;
      }
      if (kind === "break") {
        const res = await api.patchBreakMeta(projectSlug, id, title);
        setTree((prev) => updateNodeTitle(prev, id, res.meta.title));
        setFrontMatter((prev) => updateNodeTitle(prev, id, res.meta.title));
        setBackMatter((prev) => updateNodeTitle(prev, id, res.meta.title));
        return;
      }
      const res = await api.renameFolder(projectSlug, folderRelpath, title);
      const nextTitle = String(res.folder.title ?? title);
      setTree((prev) => updateNodeTitle(prev, id, nextTitle));
      setFolderFocus((prev) =>
        prev && prev.id === id ? { ...prev, title: nextTitle } : prev
      );
      if (
        chapterEditRef.current &&
        chapterEditRef.current.chapter_id === id
      ) {
        const next = { ...chapterEditRef.current, chapter_title: nextTitle };
        chapterEditRef.current = next;
        setChapterEdit(next);
      }
    },
    [projectSlug, readOnly]
  );

  const onCreateNode = useCallback(
    async (req: CreateNodeRequest): Promise<CreateNodeResult> => {
      if (readOnly) {
        throw new Error("Project is read-only");
      }
      const res = await api.createTreeNode(projectSlug, {
        kind: req.kind,
        parent_relpath: req.parentRelpath,
        after_id: req.afterId,
      });
      if (
        req.parentRelpath.startsWith("front_matter") ||
        req.parentRelpath.startsWith("back_matter")
      ) {
        await refreshBinder();
      } else {
        setTree((prev) =>
          insertNodeInTree(prev, req.parentRelpath, res.node, res.parent_order)
        );
      }
      return { node: res.node, parentOrder: res.parent_order };
    },
    [projectSlug, readOnly, refreshBinder]
  );

  const onMoveNode = useCallback(
    async (req: MoveNodeRequest) => {
      if (readOnly) return;
      await api.moveTreeNode(projectSlug, {
        kind: req.kind,
        id: req.id,
        from_parent_relpath: req.fromParentRelpath,
        to_parent_relpath: req.toParentRelpath,
        after_id: req.afterId,
      });
      await refreshBinder();
    },
    [projectSlug, readOnly, refreshBinder]
  );

  const onDeleteNode = useCallback(
    async (req: DeleteNodeRequest) => {
      if (readOnly) return;
      if (req.kind === "lore") {
        await api.deleteLore(projectSlug, req.id);
        if (selectedLoreId === req.id) setSelectedLoreId(null);
        await refreshLore();
        const trash = await api.listTrash(projectSlug);
        setTrashItems(trash.items);
        return;
      }
      await api.deleteTreeNode(projectSlug, {
        kind: req.kind,
        id: req.id,
        section_id: req.kind === "chapter" ? req.sectionId : undefined,
      });
      if (req.kind === "scene" && sceneIdRef.current === req.id) {
        setSceneId(null);
        setScene(null);
        htmlRef.current = "<p></p>";
        setHtml("<p></p>");
        setHtmlSceneId(null);
        setHtmlEpoch((n) => n + 1);
      }
      await refreshBinder();
      // Re-select first scene if current was deleted
      const binder = await api.getTree(projectSlug);
      const first = findFirstScene(binder.tree);
      if (!sceneIdRef.current && first) {
        setSceneId(first);
      } else if (sceneIdRef.current) {
        const still =
          findFirstScene(binder.tree) &&
          (function hasScene(n: TreeNode, id: string): boolean {
            if (n.type === "scene" && n.id === id) return true;
            return (n.children ?? []).some((c) => hasScene(c, id));
          })(binder.tree, sceneIdRef.current);
        const inMatter =
          (binder.front_matter &&
            sceneExistsInTree(binder.front_matter, sceneIdRef.current)) ||
          (binder.back_matter &&
            sceneExistsInTree(binder.back_matter, sceneIdRef.current));
        if (!still && !inMatter && first) setSceneId(first);
      }
    },
    [projectSlug, readOnly, refreshBinder, refreshLore, selectedLoreId]
  );

  const undoStructural = useCallback(async () => {
    if (readOnly) return false;
    try {
      const state = await api.lineageUndoState(projectSlug);
      if (!state.can_undo) return false;
      const result = await api.lineageUndo(projectSlug);
      await refreshBinder();
      if (result.focus_id) {
        setFolderFocus(null);
        setSceneId(result.focus_id);
      }
      return true;
    } catch (e) {
      console.error(e);
      return false;
    }
  }, [projectSlug, readOnly, refreshBinder]);

  const redoStructural = useCallback(async () => {
    if (readOnly) return false;
    try {
      const state = await api.lineageUndoState(projectSlug);
      if (!state.can_redo) return false;
      const result = await api.lineageRedo(projectSlug);
      await refreshBinder();
      if (result.focus_id) {
        setFolderFocus(null);
        setSceneId(result.focus_id);
      }
      return true;
    } catch (e) {
      console.error(e);
      return false;
    }
  }, [projectSlug, readOnly, refreshBinder]);

  useEffect(() => {
    const local = sceneId
      ? anchorsInHtml(
          html,
          sceneId,
          scene?.meta?.title || scene?.title || "Scene"
        )
      : [];
    const cache = liveAnchorsBySceneRef.current;
    if (sceneId) cache.set(sceneId, local);
    const mergedBySlug = new Map<string, AnchorTarget>();
    for (const anchor of serverAnchors) {
      if (anchor.sceneId !== sceneId) mergedBySlug.set(anchor.slug, anchor);
    }
    for (const [cachedSceneId, cached] of cache) {
      if (cachedSceneId === sceneId) continue;
      for (const [slug, anchor] of mergedBySlug) {
        if (anchor.sceneId === cachedSceneId) mergedBySlug.delete(slug);
      }
      for (const anchor of cached) mergedBySlug.set(anchor.slug, anchor);
    }
    for (const anchor of local) mergedBySlug.set(anchor.slug, anchor);
    const merged = [...mergedBySlug.values()];
    setXrefIndex(
      indexFromTrees(tree, frontMatter, backMatter, lineageRecords, merged)
    );
  }, [
    tree,
    frontMatter,
    backMatter,
    lineageRecords,
    serverAnchors,
    html,
    sceneId,
    scene?.meta?.title,
    scene?.title,
  ]);

  useEffect(() => {
    const onOpen = (event: Event) => {
      const detail = (event as CustomEvent<{
        kind?: string;
        chapterId?: string;
        sceneId?: string;
        anchorSlug?: string;
        broken?: boolean;
      }>).detail;
      if (!detail || detail.broken) return;
      if (detail.kind === "chapter" && detail.chapterId) {
        const chapter = getXrefIndex().chapters.find(
          (item) => item.id === detail.chapterId
        );
        if (!chapter) return;
        void selectFolder({
          kind: "chapter",
          id: chapter.id,
          folderRelpath: chapter.folderRelpath,
          title: chapter.title,
          meta: chapter.meta,
        });
        return;
      }
      if (!detail.sceneId) return;
      if (
        detail.anchorSlug &&
        detail.sceneId === sceneIdRef.current
      ) {
        const escaped = CSS.escape(detail.anchorSlug);
        document
          .querySelector(`[data-rq-anchor="${escaped}"]`)
          ?.scrollIntoView({ block: "center" });
        return;
      }
      setScrollToAnchor(detail.anchorSlug ?? null);
      void selectScene(detail.sceneId);
    };
    window.addEventListener("rq-xref-open", onOpen);
    return () => window.removeEventListener("rq-xref-open", onOpen);
  }, [selectFolder, selectScene]);

  const onCombineScenes = useCallback(
    async (sceneAId: string, sceneBId: string) => {
      if (readOnly) return;
      if (
        sceneIdRef.current === sceneAId ||
        sceneIdRef.current === sceneBId
      ) {
        if (dirtyRef.current) await checkpoint();
      }
      try {
        const result = await api.combineScenes(projectSlug, {
          scene_a_id: sceneAId,
          scene_b_id: sceneBId,
        });
        await refreshBinder();
        const first = result.created[0]?.id;
        if (first) setSceneId(first);
      } catch (e) {
        window.alert(e instanceof Error ? e.message : String(e));
      }
    },
    [readOnly, checkpoint, projectSlug, refreshBinder]
  );

  const onSplitScene = useCallback(
    async (id: string, opts?: { majorBreak?: boolean }) => {
      if (readOnly) return;
      if (sceneIdRef.current !== id) {
        window.alert("Open the scene and place the caret where it should split.");
        return;
      }
      if (dirtyRef.current) await checkpoint();
      const payload = sceneEditorRef.current?.getSplitPayload();
      if (!payload) {
        window.alert(
          "Place the caret between content so both halves are non-empty."
        );
        return;
      }
      try {
        const result = await api.splitScene(projectSlug, {
          scene_id: id,
          before_html: payload.beforeHtml,
          after_html: payload.afterHtml,
          cut_pos: payload.cutPos,
          major_break: Boolean(opts?.majorBreak),
        });
        await refreshBinder();
        const first = result.created[0]?.id;
        if (first) setSceneId(first);
      } catch (e) {
        window.alert(e instanceof Error ? e.message : String(e));
      }
    },
    [readOnly, checkpoint, projectSlug, refreshBinder]
  );

  const onInsertSceneBreak = useCallback(async () => {
    if (readOnly) return;
    if (chapterEditRef.current) {
      sceneEditorRef.current?.insertSceneDivider("normal");
      return;
    }
    const id = sceneIdRef.current;
    if (!id) return;
    await onSplitScene(id);
  }, [readOnly, onSplitScene]);

  const onInsertMajorBreak = useCallback(async () => {
    if (readOnly) return;
    if (chapterEditRef.current) {
      sceneEditorRef.current?.insertSceneDivider("major");
      return;
    }
    const id = sceneIdRef.current;
    if (!id) return;
    await onSplitScene(id, { majorBreak: true });
  }, [readOnly, onSplitScene]);

  const onInsertPageBreak = useCallback(() => {
    if (readOnly) return;
    sceneEditorRef.current?.insertPageBreak();
  }, [readOnly]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!(e.ctrlKey || e.metaKey) || e.key.toLowerCase() !== "z") {
        return;
      }
      const redo = e.shiftKey;
      const target = e.target as HTMLElement | null;
      const inField =
        target &&
        (target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.isContentEditable);
      if (redo) {
        if (inField && sceneEditorRef.current?.canRedo()) return;
        if (sceneEditorRef.current?.canRedo()) return;
        e.preventDefault();
        void redoStructural();
        return;
      }
      if (inField && sceneEditorRef.current?.canUndo()) return;
      if (sceneEditorRef.current?.canUndo()) return;
      e.preventDefault();
      void undoStructural();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [undoStructural, redoStructural]);

  const onSelectTrashScene = useCallback(
    async (item: TrashItem) => {
      if (item.trash_type !== "scene") return;
      if (dirtyRef.current && !readOnly && sceneIdRef.current) {
        await checkpoint();
      }
      try {
        const detail = await api.getTrashItem(projectSlug, item.id);
        setFolderFocus(null);
        setSceneId(null);
        setTrashPreview(detail);
      } catch (e) {
        window.alert(e instanceof Error ? e.message : String(e));
      }
    },
    [projectSlug, readOnly, checkpoint]
  );

  const onRestoreTrash = useCallback(
    async (itemId: string) => {
      if (readOnly) return;
      const res = await api.restoreTrashItem(projectSlug, itemId);
      await refreshBinder();
      await refreshLore();
      await refreshImages();
      if (res.type === "rights") await refreshRights();
      setTrashPreview((prev) => (prev?.id === itemId ? null : prev));
      if (res.type === "scene") {
        const item = res.item as { id?: string };
        if (item.id) setSceneId(item.id);
      } else if (res.type === "lore_card") {
        const item = res.item as { id?: string };
        if (item.id) setSelectedLoreId(item.id);
      }
    },
    [projectSlug, readOnly, refreshBinder, refreshLore, refreshImages, refreshRights]
  );

  const onEmptyTrash = useCallback(async () => {
    if (readOnly) return;
    await api.emptyTrash(projectSlug);
    setTrashItems([]);
    setTrashPreview(null);
    await refreshLore();
    await refreshImages();
  }, [projectSlug, readOnly, refreshLore, refreshImages]);

  const onSaveMeta = useCallback(
    async (patch: Partial<SceneMeta>) => {
      const targetId = chapterEditRef.current
        ? caretSceneId || sceneId
        : sceneId;
      if (!targetId) return;
      const res = await api.patchSceneMeta(projectSlug, targetId, patch);
      setScene((prev) =>
        prev ? { ...prev, meta: res.meta, title: res.meta.title } : prev
      );
      if (patch.title) {
        setTree((prev) => updateSceneTitle(prev, targetId, String(patch.title)));
      }
    },
    [projectSlug, sceneId, caretSceneId]
  );

  const closeProject = useCallback(
    async (opts?: {
      gitCommit?: boolean;
      /** Throw if saving fails, keeping the project open and locked. */
      strict?: boolean;
    }): Promise<CloseOutcome> => {
      if (closingRef.current) return "busy";
      closingRef.current = true;
      setFileBusy(true);
      try {
        if (chapterEditRef.current && modeRef.current === "read_write") {
          const committed = await commitChapterEdit({
            confirmStructural: true,
          });
          if (!committed && chapterEditRef.current) return "cancelled";
        }
        if (modeRef.current === "read_write" && (opts?.gitCommit ?? true)) {
          try {
            await createRestorePoint("close");
          } catch (e) {
            if (opts?.strict) throw e;
            /* best effort — still release lock */
          }
        }
        if (modeRef.current === "read_write") {
          try {
            await api.releaseLock(projectSlug, callerSessionId, callerTabId);
          } catch {
            /* best effort */
          }
        }
        try {
          wsRef.current?.close();
        } catch {
          /* ignore */
        }
        wsRef.current = null;
        try {
          await patchAppSession({ clear_project: true, active_tab_id: callerTabId });
        } catch (e) {
          // The text is saved and the lock released, so a strict close is done.
          if (!opts?.strict) throw e;
        }
        onClose();
        return "closed";
      } finally {
        setFileBusy(false);
        closingRef.current = false;
      }
    },
    [createRestorePoint, commitChapterEdit, projectSlug, callerSessionId, callerTabId, onClose]
  );

  // The desktop launcher calls this before it closes the window.
  useEffect(() => {
    window.rubyquillPrepareClose = () => closeProject({ strict: true });
    return () => {
      delete window.rubyquillPrepareClose;
    };
  }, [closeProject]);

  const enterRevisionCompare = useCallback(async () => {
    if (chapterEditRef.current) {
      const committed = await commitChapterEdit({ confirmStructural: true });
      if (!committed) return;
    }
    if (readOnly || !sceneIdRef.current) return;
    setFileBusy(true);
    try {
      const tip = await createRestorePoint("compare");
      if (!tip) return;
      const { restore_points } = await api.listRestorePoints(projectSlug);
      setComparePoints(restore_points);
      setCompareTipId(tip.id);
      const older = restore_points.filter((p) => p.id !== tip.id);
      const base = older[0] ?? null;
      setCompareBaseId(base?.id ?? null);
      if (base) {
        const snap = await api.getSceneAtRestorePoint(
          projectSlug,
          base.id,
          sceneIdRef.current
        );
        setCompareBaseHtml(snap.body_html);
      } else {
        setCompareBaseHtml(null);
      }
      setCompareOpen(true);
    } catch (e) {
      window.alert(e instanceof Error ? e.message : String(e));
    } finally {
      setFileBusy(false);
    }
  }, [readOnly, createRestorePoint, commitChapterEdit, projectSlug]);

  const onSelectCompareBase = useCallback(
    async (rpId: string) => {
      const id = sceneIdRef.current;
      if (!id) return;
      setCompareBaseId(rpId);
      setFileBusy(true);
      try {
        const snap = await api.getSceneAtRestorePoint(projectSlug, rpId, id);
        setCompareBaseHtml(snap.body_html);
      } catch (e) {
        window.alert(e instanceof Error ? e.message : String(e));
      } finally {
        setFileBusy(false);
      }
    },
    [projectSlug]
  );

  const onRestoreSceneToBase = useCallback(async () => {
    const id = sceneIdRef.current;
    const baseId = compareBaseId;
    if (!id || !baseId) return;
    if (
      !window.confirm(
        "Restore this scene to the selected restore point? Current tip content will be replaced."
      )
    ) {
      return;
    }
    setFileBusy(true);
    try {
      const result = await api.restoreSceneFromPoint(projectSlug, baseId, id);
      setHtml(result.body_html);
      setHtmlSceneId(id);
      htmlRef.current = result.body_html;
      setHtmlEpoch((n) => n + 1);
      dirtyRef.current = false;
      patchSceneCounts(id, {
        words: result.word_count,
        characters: result.character_count,
      });
      setCompareOpen(false);
      setCompareBaseHtml(null);
      setCompareTipId(null);
      setCompareBaseId(null);
      setComparePoints([]);
      setCompareChangeCount(0);
    } catch (e) {
      window.alert(e instanceof Error ? e.message : String(e));
    } finally {
      setFileBusy(false);
    }
  }, [compareBaseId, projectSlug, patchSceneCounts]);

  const exitRevisionCompare = useCallback(() => {
    setCompareOpen(false);
    setCompareBaseHtml(null);
    setCompareTipId(null);
    setCompareBaseId(null);
    setComparePoints([]);
    setCompareChangeCount(0);
  }, []);

  // Best-effort flush on tab close
  useEffect(() => {
    const onBeforeUnload = () => {
      if (modeRef.current !== "read_write") return;
      if (dirtyRef.current && sceneIdRef.current) {
        const body = JSON.stringify({
          body_html: htmlRef.current,
          git_commit: false,
          summary: "beforeunload checkpoint",
        });
        try {
          navigator.sendBeacon(
            `/api/projects/${encodeSlug(projectSlug)}/scenes/${sceneIdRef.current}/checkpoint`,
            new Blob([body], { type: "application/json" })
          );
        } catch {
          /* ignore */
        }
      }
      try {
        navigator.sendBeacon(
          `/api/projects/${encodeSlug(projectSlug)}/lock/release`,
          new Blob(
            [
              JSON.stringify({
                session_id: callerSessionId,
                tab_id: callerTabId,
              }),
            ],
            { type: "application/json" }
          )
        );
      } catch {
        /* ignore */
      }
    };
    window.addEventListener("beforeunload", onBeforeUnload);
    return () => window.removeEventListener("beforeunload", onBeforeUnload);
  }, [projectSlug, callerSessionId, callerTabId]);

  const downloadBackup = useCallback(async () => {
    if (chapterEditRef.current) {
      const committed = await commitChapterEdit({ confirmStructural: true });
      if (!committed) return;
    }
    const { blob, filename } = await api.backupProject(projectSlug);
    await saveBackupBlob(projectTitle, blob, filename);
  }, [projectSlug, projectTitle, commitChapterEdit]);

  const runCloudBackup = useCallback(
    async (force: boolean) => {
      if (modeRef.current !== "read_write") return;
      try {
        const res = await api.cloudBackupProject(projectSlug, {
          tab_id: callerTabId,
          force,
          lock_id: lockId || undefined,
        });
        if (res.status === "error") {
          setCloudBackupBanner({
            kind: "error",
            detail: res.detail || "Unknown error",
          });
        } else if (res.status === "uploaded") {
          // Clear any prior error; quiet success only for forced uploads
          if (force) {
            setCloudBackupBanner({
              kind: "success",
              message: res.key
                ? `Cloud backup uploaded (${res.key})`
                : "Cloud backup uploaded",
            });
          } else {
            setCloudBackupBanner(null);
          }
        }
        // skipped / disabled: leave error banner alone; do not clear
      } catch (e) {
        setCloudBackupBanner({
          kind: "error",
          detail: e instanceof Error ? e.message : String(e),
        });
      }
    },
    [projectSlug, callerTabId, lockId]
  );

  useEffect(() => {
    // frequency 0 / 0s = on-demand only (no timer or kick)
    if (!cloudBackupEnabled || readOnly || cloudBackupIntervalMs <= 0) return;
    const t = window.setInterval(() => {
      void runCloudBackup(false);
    }, cloudBackupIntervalMs);
    // Kick once shortly after open so first enable does not wait a full interval
    const kick = window.setTimeout(() => {
      void runCloudBackup(false);
    }, 15_000);
    return () => {
      window.clearInterval(t);
      window.clearTimeout(kick);
    };
  }, [
    cloudBackupEnabled,
    readOnly,
    cloudBackupIntervalMs,
    runCloudBackup,
  ]);

  useEffect(() => {
    if (cloudBackupBanner?.kind !== "success") return;
    const t = window.setTimeout(() => setCloudBackupBanner(null), 6_000);
    return () => window.clearTimeout(t);
  }, [cloudBackupBanner]);

  const renameProject = useCallback(async () => {
    const next = window.prompt("Rename project", projectTitle);
    if (!next?.trim() || next.trim() === projectTitle) return;
    setFileBusy(true);
    try {
      const res = await api.renameProject(
        projectSlug,
        next.trim(),
        callerTabId
      );
      setProjectSlug(res.project.slug);
      setProjectTitle(res.project.title);
      onProjectMeta?.({ slug: res.project.slug, title: res.project.title });
    } catch (e) {
      window.alert(e instanceof Error ? e.message : String(e));
    } finally {
      setFileBusy(false);
    }
  }, [projectSlug, projectTitle, callerTabId, onProjectMeta]);

  const deleteProject = useCallback(async () => {
    if (
      !window.confirm(
        `Permanently delete “${projectTitle}”? This cannot be undone.`
      )
    ) {
      return;
    }
    if (window.confirm("Download a backup first?")) {
      try {
        await downloadBackup();
      } catch (e) {
        window.alert(e instanceof Error ? e.message : String(e));
        return;
      }
    }
    setFileBusy(true);
    try {
      if (modeRef.current === "read_write" && dirtyRef.current) {
        await checkpoint({ gitCommit: false });
      }
      await api.deleteProject(projectSlug, callerTabId);
      try {
        wsRef.current?.close();
      } catch {
        /* ignore */
      }
      await patchAppSession({ clear_project: true, active_tab_id: callerTabId });
      onClose();
    } catch (e) {
      window.alert(e instanceof Error ? e.message : String(e));
    } finally {
      setFileBusy(false);
    }
  }, [
    projectTitle,
    downloadBackup,
    checkpoint,
    projectSlug,
    callerTabId,
    onClose,
  ]);

  const onRestoreFile = useCallback(
    async (file: File) => {
      setFileBusy(true);
      try {
        const asNew = window.confirm(
          "Restore as a new project? OK = new title, Cancel = overwrite existing."
        );
        if (asNew) {
          const t = window.prompt("Title for restored project");
          if (!t?.trim()) return;
          const result = await api.restoreProject(file, {
            newTitle: t.trim(),
          });
          window.alert(
            `Restored as “${result.title}”. Close and open it from home when ready.`
          );
          return;
        }
        if (
          !window.confirm(
            "Overwrite the project in this backup (closing the current one)?"
          )
        ) {
          return;
        }
        await closeProject({ gitCommit: true });
        const result = await api.restoreProject(file, {
          confirmOverwrite: true,
        });
        window.alert(
          `Restored “${result.title}”. Open it from the home screen.`
        );
      } catch (e) {
        window.alert(e instanceof Error ? e.message : String(e));
      } finally {
        setFileBusy(false);
      }
    },
    [closeProject]
  );

  const fileActions: ProjectTabActions = useMemo(
    () => ({
      disabled: fileBusy,
      onNew: () => {
        void (async () => {
          await closeProject({ gitCommit: true });
        })();
      },
      onOpen: () => {
        void closeProject({ gitCommit: true });
      },
      onClose: () => {
        void closeProject({ gitCommit: true });
      },
      onSave: () => {
        void createRestorePoint("save").catch((e: Error) =>
          window.alert(e.message)
        );
      },
      onBackup: () => {
        void downloadBackup().catch((e: Error) => window.alert(e.message));
      },
      onCloudBackup: () => {
        if (!cloudBackupEnabled) return;
        void runCloudBackup(true);
      },
      cloudBackupEnabled,
      onRestore: () => restoreInputRef.current?.click(),
      onRename: () => {
        void renameProject();
      },
      onDelete: () => {
        void deleteProject();
      },
      onCompile: () => {
        void (async () => {
          if (chapterEditRef.current) {
            const committed = await commitChapterEdit({
              confirmStructural: true,
            });
            if (!committed) return;
          }
          setCompileIncludeIds(
            collectCompileIncludeIds(tree, frontMatter, backMatter)
          );
          setCompileOpen(true);
        })();
      },
      onRevisionCompare: () => {
        void enterRevisionCompare();
      },
    }),
    [
      fileBusy,
      closeProject,
      createRestorePoint,
      downloadBackup,
      cloudBackupEnabled,
      runCloudBackup,
      renameProject,
      deleteProject,
      tree,
      frontMatter,
      backMatter,
      enterRevisionCompare,
    ]
  );

  const onSettingsSaved = useCallback((cfg: ProjectConfig) => {
    setProjectConfig(cfg);
    if (cfg.custom_styles) setCustomStyles(cfg.custom_styles);
    if (cfg.project_fonts) setProjectFonts(cfg.project_fonts);
    const style = cfg.footnote_marker_style;
    if (style === "symbol" || style === "id" || style === "ordinal") {
      setFootnoteMarkerStyle(style);
    }
  }, []);

  const toggleInspector = useCallback(() => {
    const panel = inspectorRef.current;
    if (!panel) return;
    if (panel.isCollapsed()) {
      panel.expand();
      setInspectorCollapsed(false);
      try {
        localStorage.setItem(COLLAPSE_KEY, "0");
      } catch {
        /* ignore */
      }
    } else {
      panel.collapse();
      setInspectorCollapsed(true);
      try {
        localStorage.setItem(COLLAPSE_KEY, "1");
      } catch {
        /* ignore */
      }
    }
  }, []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key === "\\") {
        e.preventDefault();
        toggleInspector();
      }
      if (e.key === "F1") {
        e.preventDefault();
        let topic: HelpTopic = "editor";
        if (compileOpen) topic = "compile";
        else if (settingsOpen) topic = helpTopicForSettingsTab(settingsTab);
        else if (appConfigOpen) topic = "getting_started";
        openHelp(topic);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [
    toggleInspector,
    compileOpen,
    settingsOpen,
    settingsTab,
    appConfigOpen,
  ]);

  useEffect(() => {
    const panel = inspectorRef.current;
    if (!panel) return;
    if (inspectorCollapsed && !panel.isCollapsed()) {
      panel.collapse();
    }
  }, [inspectorCollapsed]);

  const statusMetrics = useMemo(() => {
    const live: SceneCounts = {
      words: metrics.words,
      characters: metrics.characters,
    };
    const openId = chapterEdit ? caretSceneId || sceneId : sceneId;
    const chapterId = chapterEdit
      ? chapterEdit.chapter_id
      : openId
        ? msIndex.sceneChapter.get(openId) ?? null
        : null;
    const inManuscript = Boolean(openId && msIndex.byScene.has(openId));

    const sceneLive =
      chapterEdit && openId
        ? msIndex.byScene.get(openId) ?? live
        : live;
    const sceneScope = openId
      ? {
          ...scopeStats(
            sceneLive,
            sessionBaselines.scenes.get(openId) ?? sceneLive.words
          ),
          tokens: metrics.tokens,
        }
      : null;

    let chapterScope = null;
    if (chapterEdit) {
      const chapterBaseline =
        sessionBaselines.chapters.get(chapterEdit.chapter_id) ?? live.words;
      chapterScope = scopeStats(live, chapterBaseline);
    } else if (chapterId) {
      const chapterLive = sumScenesExcept(
        msIndex.byScene,
        chapterSceneIds(msIndex, chapterId),
        inManuscript ? openId : null,
        inManuscript ? live : null
      );
      const chapterBaseline =
        sessionBaselines.chapters.get(chapterId) ?? chapterLive.words;
      chapterScope = scopeStats(chapterLive, chapterBaseline);
    }

    let msLive = sumScenesExcept(
      msIndex.byScene,
      msIndex.byScene.keys(),
      !chapterEdit && inManuscript ? openId : null,
      !chapterEdit && inManuscript ? live : null
    );
    if (chapterEdit) {
      const previous = msIndex.byChapter.get(chapterEdit.chapter_id);
      msLive = {
        words: msLive.words - (previous?.words ?? 0) + live.words,
        characters:
          msLive.characters - (previous?.characters ?? 0) + live.characters,
      };
    }
    const manuscriptScope = scopeStats(
      msLive,
      sessionBaselines.manuscript
    );

    return {
      scene: sceneScope,
      chapter: chapterScope,
      manuscript: manuscriptScope,
    };
  }, [metrics, sceneId, msIndex, sessionBaselines, chapterEdit, caretSceneId]);

  const defaultLayout = useMemo(() => {
    try {
      const raw = localStorage.getItem(LAYOUT_KEY);
      if (raw) return JSON.parse(raw) as number[];
    } catch {
      /* ignore */
    }
    return [22, 50, 28];
  }, []);

  return (
    <div className="flex h-screen flex-col bg-ink-100 text-ink-900">
      <input
        ref={restoreInputRef}
        type="file"
        accept=".zip,.rquill,application/zip"
        className="hidden"
        onChange={(e) => {
          const f = e.target.files?.[0];
          e.target.value = "";
          if (f) void onRestoreFile(f);
        }}
      />
      <header className="flex h-11 shrink-0 items-center justify-between gap-3 border-b border-ink-200 bg-paper px-3">
        <div className="flex min-w-0 items-center gap-3">
          <button
            type="button"
            onClick={() => void closeProject({ gitCommit: true })}
            className="flex items-center gap-2 font-display text-lg font-semibold tracking-tight text-ink-900"
          >
            <img
              src="/logo/RubyQuill_logo.svg"
              alt=""
              className="h-6 w-6"
            />
            RubyQuill
          </button>
          <span className="truncate text-sm text-ink-500">{projectTitle}</span>
        </div>
        <div className="flex items-center gap-2">
          {mode === "read_only" && !sharedProject && (
            <Button size="sm" variant="danger" onClick={() => void onForceAcquire()}>
              Force Acquire Lock
            </Button>
          )}
          {mode === "read_only" && sharedProject && (
            <Button
              size="sm"
              variant="danger"
              disabled={requestingLock}
              onClick={() => {
                void (async () => {
                  setRequestingLock(true);
                  setRequestStatus("Requesting lock…");
                  try {
                    const { request: req } = await api.requestLock(
                      projectSlug,
                      callerSessionId,
                      callerTabId
                    );
                    const started = Date.now();
                    for (;;) {
                      const st = await api.lockRequestStatus(
                        projectSlug,
                        req.req_id
                      );
                      setRequestStatus(`Lock request: ${st.status}`);
                      if (st.status === "yielded") {
                        const done = await api.completeLock(projectSlug, {
                          req_id: req.req_id,
                          session_id: callerSessionId,
                          tab_id: callerTabId,
                          expected_git_sha: st.yield_git_sha || undefined,
                        });
                        if (done.acquired && done.lock) {
                          setLock(done.lock);
                          setLockId(done.lock.lock_id || "");
                          setMode("read_write");
                          if (done.tree) {
                            setTree(done.tree.tree);
                            if (done.tree.front_matter)
                              setFrontMatter(done.tree.front_matter);
                            if (done.tree.back_matter)
                              setBackMatter(done.tree.back_matter);
                          }
                          if (sceneIdRef.current) {
                            await loadScene(sceneIdRef.current);
                          }
                        } else if (done.git_conflict) {
                          window.alert(
                            "Git histories diverged after yield. Open Revision Compare to resolve."
                          );
                        }
                        break;
                      }
                      if (st.status === "denied") {
                        window.alert(
                          `${st.lock?.user_id || "Holder"} on ${
                            st.lock?.machine_name || "another machine"
                          } denied the lock request.`
                        );
                        break;
                      }
                      if (st.status === "timed_out") {
                        setSyncWarning({
                          reqId: req.req_id,
                          holderLabel: `${st.lock?.user_id || "unknown"} on ${
                            st.lock?.machine_name || "remote"
                          }`,
                        });
                        break;
                      }
                      if (Date.now() - started > 120_000) {
                        setSyncWarning({
                          reqId: req.req_id,
                          holderLabel: "remote holder",
                        });
                        break;
                      }
                      await new Promise((r) => window.setTimeout(r, 2000));
                    }
                  } catch (e) {
                    window.alert(e instanceof Error ? e.message : String(e));
                  } finally {
                    setRequestingLock(false);
                    setRequestStatus(null);
                  }
                })();
              }}
            >
              {requestingLock ? "Requesting…" : "Request Edit Lock"}
            </Button>
          )}
          <div className="flex items-center gap-0.5">
            <button
              type="button"
              title="Scene"
              aria-label="Scene"
              aria-pressed={editorMode === "scene"}
              className={cn(
                "inline-flex h-7 w-7 items-center justify-center rounded-md transition-colors",
                editorMode === "scene"
                  ? "bg-ink-800 text-paper"
                  : "text-ink-600 hover:text-ink-900"
              )}
              onClick={() => {
                if (chapterEditRef.current) {
                  void commitChapterEdit({ confirmStructural: true });
                } else {
                  setEditorMode("scene");
                }
              }}
            >
              <Icon name="description" className="h-[22px] w-[22px]" />
            </button>
            <button
              type="button"
              title="Chapter"
              aria-label="Chapter"
              aria-pressed={editorMode === "chapter"}
              className={cn(
                "inline-flex h-7 w-7 items-center justify-center rounded-md transition-colors",
                editorMode === "chapter"
                  ? "bg-ink-800 text-paper"
                  : "text-ink-600 hover:text-ink-900"
              )}
              onClick={() => {
                const chapterId =
                  chapterEditRef.current?.chapter_id ||
                  (sceneId ? msIndex.sceneChapter.get(sceneId) : null);
                if (!chapterId) {
                  window.alert("Open a manuscript scene or chapter first.");
                  return;
                }
                setEditorMode("chapter");
                void enterChapterEdit(chapterId);
              }}
            >
              <Icon name="stacks" className="h-[22px] w-[22px]" />
            </button>
          </div>
          <span className="mx-0.5 h-5 w-px bg-ink-200" aria-hidden />
          <Button
            size="sm"
            variant="secondary"
            disabled={readOnly || saving}
            onClick={() =>
              void createRestorePoint("save").catch((e: Error) =>
                window.alert(e.message)
              )
            }
          >
            <Icon name="save" className="h-3.5 w-3.5" />
            Save
          </Button>
          <Button
            size="sm"
            variant="outline"
            onClick={() => setAppConfigOpen(true)}
          >
            App Config
          </Button>
          <ThemeToggle />
          <Button
            size="icon"
            variant="ghost"
            title="About RubyQuill"
            aria-label="About RubyQuill"
            onClick={() => setAboutOpen(true)}
          >
            <Icon name="info" className="h-[22px] w-[22px]" />
          </Button>
          <HelpButton topic="getting_started" title="Help (F1)" />
          <Button
            size="icon"
            variant="ghost"
            title={inspectorCollapsed ? "Show inspector" : "Hide inspector"}
            onClick={toggleInspector}
          >
            {inspectorCollapsed ? (
              <Icon name="right_panel_open" className="h-[22px] w-[22px]" />
            ) : (
              <Icon name="right_panel_close" className="h-[22px] w-[22px]" />
            )}
          </Button>
        </div>
      </header>

      {mode === "read_only" && (
        <div className="bg-quill-600/10 px-3 py-1.5 text-center text-xs text-quill-600">
          Another session holds the lock. Editing is disabled until you force
          acquire.
        </div>
      )}

      {cloudBackupBanner?.kind === "error" && (
        <div className="flex items-start gap-2 border-b border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">
          <div className="min-w-0 flex-1">
            <p className="font-medium">Cloud backup failed</p>
            {cloudBackupBanner.detail ? (
              <details className="mt-1 text-xs text-red-700">
                <summary className="cursor-pointer select-none">
                  Technical details
                </summary>
                <pre className="mt-1 max-h-32 overflow-auto whitespace-pre-wrap break-words font-mono text-[11px] text-red-900/90">
                  {cloudBackupBanner.detail}
                </pre>
              </details>
            ) : null}
          </div>
          <Button
            type="button"
            size="icon"
            variant="ghost"
            className="h-7 w-7 shrink-0 text-red-800 hover:bg-red-100 hover:text-red-900"
            title="Dismiss"
            onClick={() => setCloudBackupBanner(null)}
          >
            <Icon name="close" className="h-4 w-4" />
          </Button>
        </div>
      )}

      {cloudBackupBanner?.kind === "success" && (
        <div className="bg-ink-100 px-3 py-1.5 text-center text-xs text-ink-700">
          {cloudBackupBanner.message}
        </div>
      )}

      <PanelGroup
        direction="horizontal"
        className="min-h-0 flex-1"
        autoSaveId="rq-ide-panels"
        onLayout={(sizes) => {
          try {
            localStorage.setItem(LAYOUT_KEY, JSON.stringify(sizes));
          } catch {
            /* ignore */
          }
        }}
      >
        <Panel defaultSize={defaultLayout[0] ?? 22} minSize={14} order={1}>
          <Binder
            tree={tree}
            frontMatter={frontMatter}
            backMatter={backMatter}
            loreCards={loreCards}
            assetImages={assetImages}
            trashItems={trashItems}
            selectedSceneId={
              chapterEdit
                ? caretSceneId || sceneId
                : folderFocus
                  ? null
                  : sceneId
            }
            selectedLoreId={selectedLoreId}
            readOnly={readOnly}
            projectSlug={projectSlug}
            onSelectScene={(id) => void selectScene(id)}
            onSelectFolder={(focus) => void selectFolder(focus)}
            onSelectLore={(id) => {
              setSelectedLoreId(id);
              if (id && inspectorCollapsed) {
                inspectorRef.current?.expand();
                setInspectorCollapsed(false);
              }
            }}
            onInsertImage={(img) => {
              if (readOnly || !sceneId) return;
              sceneEditorRef.current?.insertImage({
                url: img.url,
                name: img.name,
              });
            }}
            canInsertImage={!readOnly && !!sceneId}
            onDeleteImage={async (img) => {
              if (readOnly) return;
              await api.deleteImage(projectSlug, img.name);
              await refreshImages();
              const trash = await api.listTrash(projectSlug);
              setTrashItems(trash.items);
            }}
            onImagesChanged={() => {
              void refreshImages().catch(console.error);
            }}
            rightsFiles={rightsFiles}
            onRightsChanged={() => {
              void refreshRights().catch(console.error);
            }}
            onDeleteRights={async (file) => {
              if (readOnly) return;
              await api.deleteRights(projectSlug, file.name);
              await refreshRights();
              const trash = await api.listTrash(projectSlug);
              setTrashItems(trash.items);
            }}
            onReorder={onReorder}
            onMoveNode={onMoveNode}
            onRenameNode={onRenameNode}
            onCreateNode={onCreateNode}
            onDeleteNode={onDeleteNode}
            onCombineScenes={onCombineScenes}
            onSplitScene={onSplitScene}
            onEditChapter={(chapterId) => {
              setEditorMode("chapter");
              void enterChapterEdit(chapterId);
            }}
            onRestoreTrash={onRestoreTrash}
            onEmptyTrash={onEmptyTrash}
            onSelectTrashScene={onSelectTrashScene}
            onCreateLore={async (category) => {
              await onCreateLore(category);
              if (inspectorCollapsed) {
                inspectorRef.current?.expand();
                setInspectorCollapsed(false);
              }
            }}
            onCreateFrontMatterFormat={async (format) => {
              if (readOnly) return;
              await api.createFrontMatterFormat(projectSlug, format);
              await refreshBinder();
            }}
            onDeleteFrontMatterFormat={async (format) => {
              if (readOnly) return;
              await api.deleteFrontMatterFormat(projectSlug, format);
              await refreshBinder();
            }}
            onSetChapterHeaderImage={async (folderRelpath, headerImage) => {
              if (readOnly) return;
              await onSaveFolderMeta(folderRelpath, {
                header_image: headerImage ?? undefined,
                clear_header_image: headerImage === null,
              });
            }}
            onOpenSettings={() => openSettings("general")}
            compileIncludeIds={compileIncludeIds}
            onCompileIncludeToggle={(nodeId, cascadeIds, include) => {
              setCompileIncludeIds((prev) => {
                const next = new Set(prev ?? []);
                const all = [nodeId, ...cascadeIds];
                if (include) {
                  for (const id of all) next.add(id);
                } else {
                  for (const id of all) next.delete(id);
                }
                return next;
              });
            }}
          />
        </Panel>
        <PanelResizeHandle className="w-1 bg-ink-200 transition-colors hover:bg-ink-400" />
        <Panel defaultSize={defaultLayout[1] ?? 50} minSize={30} order={2}>
          <div className={cn("flex h-full flex-col", readOnly && "opacity-90")}>
            {compareOpen && (
              <RevisionCompareBar
                points={comparePoints}
                tipId={compareTipId}
                baseId={compareBaseId}
                busy={fileBusy}
                changeCount={compareChangeCount}
                onSelectBase={(id) => void onSelectCompareBase(id)}
                onRestoreScene={() => void onRestoreSceneToBase()}
                onDone={exitRevisionCompare}
              />
            )}
            <div className="min-h-0 flex-1">
            {chapterEdit && (
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-ink-200 bg-ink-50 px-3 py-1.5 text-xs text-ink-700">
                <span>
                  Chapter Edit · {chapterEdit.chapter_title || "Chapter"}
                </span>
                <div className="flex gap-2">
                  <Button
                    type="button"
                    size="sm"
                    variant="secondary"
                    disabled={readOnly}
                    onClick={() =>
                      void commitChapterEdit({ confirmStructural: true })
                    }
                  >
                    Save & Exit
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    disabled={readOnly}
                    onClick={() => void discardChapterEdit()}
                  >
                    Discard
                  </Button>
                </div>
              </div>
            )}
            {trashPreview ? (
              <div className="flex h-full flex-col">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-ink-200 bg-ink-50 px-3 py-1.5 text-xs text-ink-700">
                  <span>
                    Trash · {trashPreview.title}
                    {trashPreview.deleted_at
                      ? ` · ${formatFriendlyTime(trashPreview.deleted_at)}`
                      : ""}{" "}
                    · Restore to edit
                  </span>
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    disabled={readOnly}
                    onClick={() => void onRestoreTrash(trashPreview.id)}
                  >
                    Restore
                  </Button>
                </div>
                <div className="min-h-0 flex-1">
                  <SceneEditor
                    key={`trash:${trashPreview.id}`}
                    html={trashPreview.body_html || "<p></p>"}
                    editable={false}
                    loreCards={loreCards}
                    projectSlug={projectSlug}
                    customStyles={customStyles}
                    projectFonts={projectFonts}
                    emojiFontColor={projectConfig?.emoji_font_color}
                    emojiFontMono={projectConfig?.emoji_font_mono}
                    majorBreakOrnament={projectConfig?.major_break_ornament}
                    projectTypography={projectConfig?.typography}
                    userTypography={userPreferences?.typography}
                    footnoteMarkerStyle={footnoteMarkerStyle}
                    onManageStyles={() => openSettings("styles")}
                    onHtmlChange={() => undefined}
                    onSteps={() => undefined}
                    onSave={() => undefined}
                  />
                </div>
              </div>
            ) : folderFocus && !chapterEdit ? (
              <FolderPlaceholder
                kind={folderFocus.kind}
                title={folderFocus.title}
                onOpenFirstScene={(() => {
                  const node = findTreeNode(tree, folderFocus.id);
                  const first = node ? firstSceneUnder(node) : null;
                  return first
                    ? () => {
                        void selectScene(first.id);
                      }
                    : undefined;
                })()}
              />
            ) : htmlSceneId !==
              (chapterEdit
                ? `chapter:${chapterEdit.chapter_id}`
                : sceneId) ? (
              <div className="flex h-full items-center justify-center bg-[var(--rq-page-bg)] text-sm text-ink-500">
                Loading scene…
              </div>
            ) : (
              <SceneEditor
                ref={sceneEditorRef}
                key={`${
                  chapterEdit
                    ? `chapter:${chapterEdit.chapter_id}`
                    : sceneId ?? "none"
                }:${JSON.stringify(
                  projectConfig?.typography || {}
                )}:${JSON.stringify(userPreferences?.typography || {})}`}
                html={html}
                htmlEpoch={htmlEpoch}
                editable={!readOnly}
                loreCards={loreCards}
                projectSlug={projectSlug}
                sceneId={
                  chapterEdit
                    ? caretSceneId || chapterEdit.first_scene_id
                    : sceneId ?? undefined
                }
                chapterMode={Boolean(chapterEdit)}
                chapterAnnotations={chapterEdit?.annotations}
                onInsertSceneBreak={() => void onInsertSceneBreak()}
                onInsertMajorBreak={() => void onInsertMajorBreak()}
                onInsertPageBreak={() => onInsertPageBreak()}
                onCaretSceneChange={setCaretSceneId}
                firstChapterSceneId={chapterEdit?.first_scene_id}
                scrollToChapterSceneId={scrollToChapterSceneId}
                customStyles={customStyles}
                projectFonts={projectFonts}
                emojiFontColor={projectConfig?.emoji_font_color}
                emojiFontMono={projectConfig?.emoji_font_mono}
                majorBreakOrnament={projectConfig?.major_break_ornament}
                projectTypography={projectConfig?.typography}
                userTypography={userPreferences?.typography}
                footnoteMarkerStyle={footnoteMarkerStyle}
                recoverySteps={recoverySteps}
                fileActions={fileActions}
                onManageStyles={() => openSettings("styles")}
                onRecoveryApplied={onRecoveryApplied}
                onHtmlChange={onHtmlChange}
                onSteps={onSteps}
                onSave={() => {
                  void createRestorePoint("save").catch((e: Error) =>
                    window.alert(e.message)
                  );
                }}
                compareBaseHtml={compareOpen ? compareBaseHtml : null}
                onCompareChangeCount={setCompareChangeCount}
                onLoreCreated={() => {
                  void refreshLore().then(() => refreshRelated());
                }}
                scrollToAnchor={scrollToAnchor}
              />
            )}
            </div>
            <CompileDialog
              open={compileOpen}
              onOpenChange={(next) => {
                setCompileOpen(next);
                if (!next) setCompileIncludeIds(null);
              }}
              projectSlug={projectSlug}
              projectConfig={projectConfig}
              projectFonts={projectFonts}
              includeIds={
                compileIncludeIds ? [...compileIncludeIds] : null
              }
              exportTemplatesPath={
                projectConfig?.path
                  ? `${projectConfig.path}/export/templates`
                  : undefined
              }
            />
            {projectConfig && (
              <ProjectSettingsDialog
                open={settingsOpen}
                onOpenChange={setSettingsOpen}
                projectSlug={projectSlug}
                config={projectConfig}
                styles={customStyles}
                projectFonts={projectFonts}
                initialTab={settingsTab}
                onTabChange={setSettingsTab}
                onSaved={onSettingsSaved}
                onStylesSaved={(s) => setCustomStyles(s)}
                onFontsChange={(f) => setProjectFonts(f)}
              />
            )}
          </div>
        </Panel>
        <PanelResizeHandle className="w-1 bg-ink-200 transition-colors hover:bg-ink-400" />
        <Panel
          ref={inspectorRef}
          defaultSize={defaultLayout[2] ?? 28}
          minSize={16}
          collapsible
          collapsedSize={0}
          order={3}
          onCollapse={() => {
            setInspectorCollapsed(true);
            try {
              localStorage.setItem(COLLAPSE_KEY, "1");
            } catch {
              /* ignore */
            }
          }}
          onExpand={() => {
            setInspectorCollapsed(false);
            try {
              localStorage.setItem(COLLAPSE_KEY, "0");
            } catch {
              /* ignore */
            }
          }}
        >
          <Inspector
            meta={
              chapterEdit
                ? scene?.meta ?? null
                : folderFocus
                  ? null
                  : scene?.meta ?? null
            }
            folderFocus={folderFocus}
            chapterEdit={Boolean(chapterEdit)}
            projectSlug={projectSlug}
            defaultChapterHeaderImage={
              projectConfig?.default_chapter_header_image ?? null
            }
            assetImages={assetImages}
            readOnly={readOnly}
            onSaveMeta={onSaveMeta}
            onSaveFolderMeta={onSaveFolderMeta}
            loreCards={loreCards}
            loreTrashed={loreTrashed}
            loreRelated={loreRelated}
            selectedLoreId={selectedLoreId}
            onSelectLore={setSelectedLoreId}
            onCreateLore={onCreateLore}
            onSaveLore={onSaveLore}
            onDeleteLore={onDeleteLore}
            onRestoreLore={onRestoreLore}
            onRefreshRelated={() => void refreshRelated()}
            anchors={
              chapterEdit
                ? anchorsInHtml(
                    html,
                    caretSceneId || chapterEdit.first_scene_id,
                    chapterEdit.chapter_title || "Chapter"
                  )
                : sceneId
                  ? anchorsInHtml(html, sceneId, scene?.title || "Scene")
                  : []
            }
            onJumpAnchor={(slug) => {
              const escaped = CSS.escape(slug);
              document
                .querySelector(`[data-rq-anchor="${escaped}"]`)
                ?.scrollIntoView({ block: "center" });
            }}
          />
        </Panel>
      </PanelGroup>

      <StatusBar
        scene={statusMetrics.scene}
        chapter={statusMetrics.chapter}
        manuscript={statusMetrics.manuscript}
        sceneTitle={
          chapterEdit
            ? chapterEdit.chapter_title || scene?.title || null
            : scene?.title ?? null
        }
        readOnly={readOnly}
        saving={saving}
      />

      <AppConfigDialog
        open={appConfigOpen}
        onOpenChange={setAppConfigOpen}
        onCloudBackupConfigChange={applyCloudBackupConfig}
      />
      <AboutDialog open={aboutOpen} onOpenChange={setAboutOpen} />

      {incomingLockReq && mode === "read_write" && (
        <div className="fixed inset-0 z-[60] flex items-center justify-center bg-ink-900/50 px-4">
          <div className="w-full max-w-md space-y-3 rounded-lg border border-ink-200 bg-paper p-4 shadow-lg">
            <h2 className="font-display text-lg text-ink-900">
              Lock requested
            </h2>
            <p className="text-sm text-ink-600">
              {incomingLockReq.requester_user} on{" "}
              {incomingLockReq.requester_machine} is requesting the edit lock.
              Auto-yield runs when you are idle.
            </p>
            <div className="flex justify-end gap-2">
              <Button
                size="sm"
                variant="outline"
                disabled={lockReqBusy}
                onClick={() => {
                  void (async () => {
                    setLockReqBusy(true);
                    try {
                      await api.respondLock(projectSlug, {
                        req_id: incomingLockReq.req_id,
                        action: "deny",
                        tab_id: callerTabId,
                      });
                      setIncomingLockReq(null);
                    } catch (e) {
                      window.alert(
                        e instanceof Error ? e.message : String(e)
                      );
                    } finally {
                      setLockReqBusy(false);
                    }
                  })();
                }}
              >
                Deny — Keep Writing
              </Button>
              <Button
                size="sm"
                disabled={lockReqBusy}
                onClick={() => {
                  void (async () => {
                    setLockReqBusy(true);
                    try {
                      if (chapterEditRef.current) {
                        const committed = await commitChapterEdit({
                          confirmStructural: true,
                        });
                        if (!committed && chapterEditRef.current) return;
                      }
                      await api.respondLock(projectSlug, {
                        req_id: incomingLockReq.req_id,
                        action: "yield",
                        tab_id: callerTabId,
                        scene_id: sceneIdRef.current || undefined,
                        body_html: dirtyRef.current
                          ? htmlRef.current
                          : undefined,
                        title: scene?.meta.title,
                      });
                      setMode("read_only");
                      setIncomingLockReq(null);
                    } catch (e) {
                      window.alert(
                        e instanceof Error ? e.message : String(e)
                      );
                    } finally {
                      setLockReqBusy(false);
                    }
                  })();
                }}
              >
                Save & Yield Now
              </Button>
            </div>
          </div>
        </div>
      )}

      {syncWarning && (
        <div className="fixed inset-0 z-[60] flex items-center justify-center bg-ink-900/50 px-4">
          <div className="w-full max-w-md space-y-3 rounded-lg border border-ink-200 bg-paper p-4 shadow-lg">
            <h2 className="font-display text-lg text-ink-900">
              Cloud sync warning
            </h2>
            <p className="text-sm text-ink-600">
              No response from {syncWarning.holderLabel}. That computer may be
              asleep, or your cloud drive may be paused. Verify sync before
              taking over the lock.
            </p>
            <div className="flex justify-end gap-2">
              <Button
                size="sm"
                variant="outline"
                onClick={() => setSyncWarning(null)}
              >
                Cancel
              </Button>
              <Button
                size="sm"
                variant="danger"
                onClick={() => {
                  void (async () => {
                    try {
                      await onForceAcquire();
                      setSyncWarning(null);
                    } catch (e) {
                      window.alert(
                        e instanceof Error ? e.message : String(e)
                      );
                    }
                  })();
                }}
              >
                I Verified Cloud Sync — Take Over Lock
              </Button>
            </div>
          </div>
        </div>
      )}

      {requestStatus && (
        <div className="pointer-events-none fixed bottom-14 left-1/2 z-40 -translate-x-1/2 rounded bg-ink-900/80 px-3 py-1.5 text-xs text-paper">
          {requestStatus}
        </div>
      )}
    </div>
  );
}

function reorderInTree(root: TreeNode, order: string[]): TreeNode {
  const apply = (node: TreeNode): TreeNode => {
    const kids = node.children ?? [];
    const ids = new Set(kids.map((k) => k.id));
    const isThisLevel =
      order.length === kids.length && order.every((id) => ids.has(id));
    if (isThisLevel) {
      const map = new Map(kids.map((k) => [k.id, k]));
      return {
        ...node,
        children: order.map((id) => map.get(id)!).filter(Boolean),
      };
    }
    return { ...node, children: kids.map(apply) };
  };
  return apply(root);
}

/** Insert ``node`` under the folder matching ``parentRelpath``, using ``parentOrder``. */
function insertNodeInTree(
  root: TreeNode,
  parentRelpath: string,
  node: TreeNode,
  parentOrder: string[]
): TreeNode {
  const parts = parentRelpath.split("/").filter(Boolean);
  const isManuscriptParent =
    parts.length === 1 && parts[0] === "manuscript";
  const targetId = isManuscriptParent ? null : parts[parts.length - 1]!;

  const apply = (n: TreeNode): TreeNode => {
    const match =
      (isManuscriptParent && n.type === "manuscript") ||
      (targetId !== null && n.id === targetId);
    if (match) {
      const map = new Map((n.children ?? []).map((k) => [k.id, k]));
      map.set(node.id, node);
      return {
        ...n,
        children: parentOrder.map((id) => map.get(id)!).filter(Boolean),
      };
    }
    return {
      ...n,
      children: (n.children ?? []).map(apply),
    };
  };
  return apply(root);
}
