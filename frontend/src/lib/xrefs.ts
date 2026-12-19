import type { TreeNode } from "@/api/types";

export type XrefKind = "chapter" | "scene" | "anchor";
export type XrefFormat = "number" | "title" | "both" | "label";

export type LineageRecord = {
  id: string;
  op: "combine" | "split" | "rewrite";
  inputs: string[];
  outputs: string[];
  undone: boolean;
  stale: boolean;
};

export type ChapterTarget = {
  id: string;
  title: string;
  sectionId: string;
  folderRelpath: string;
  meta: Record<string, unknown>;
  labelNumber: string;
  labelTitle: string;
  labelBoth: string;
};

export type SceneTarget = {
  id: string;
  title: string;
  chapterId: string | null;
};

export type AnchorTarget = {
  slug: string;
  sceneId: string;
  sceneTitle: string;
};

export type XrefIndex = {
  chapters: ChapterTarget[];
  scenes: SceneTarget[];
  anchors: AnchorTarget[];
  records: LineageRecord[];
};

export type ResolvedXref = {
  label: string;
  broken: boolean;
  known: boolean;
  sceneId?: string;
  chapterId?: string;
  anchorSlug?: string;
};

const GENERIC_CHAPTER = /^chapter\s+\d+\s*$/i;
const ANCHOR_RE = /data-rq-anchor="([A-Za-z0-9_-]+)"/g;

let ready = false;
let index: XrefIndex = {
  chapters: [],
  scenes: [],
  anchors: [],
  records: [],
};

export function xrefIndexReady(): boolean {
  return ready;
}

export function getXrefIndex(): XrefIndex {
  return index;
}

export function setXrefIndex(next: XrefIndex): void {
  index = next;
  ready = true;
  window.dispatchEvent(new Event("rq-xref-index"));
}

export function chapterLabels(
  title: string,
  chapterIndex: number
): { number: string; title: string; both: string } {
  const raw = title.trim() || `Chapter ${chapterIndex}`;
  const number = `Chapter ${chapterIndex}`;
  const generic = GENERIC_CHAPTER.test(raw);
  return {
    number,
    title: raw,
    both: generic ? raw : `${number}: ${raw}`,
  };
}

export function indexFromTrees(
  manuscript: TreeNode,
  front: TreeNode | null,
  back: TreeNode | null,
  records: LineageRecord[],
  anchors: AnchorTarget[]
): XrefIndex {
  const chapters: ChapterTarget[] = [];
  const scenes: SceneTarget[] = [];
  let n = 0;
  for (const section of manuscript.children ?? []) {
    if (section.type !== "section") continue;
    for (const chapter of section.children ?? []) {
      if (chapter.type !== "chapter") continue;
      n += 1;
      const labels = chapterLabels(chapter.title || "", n);
      chapters.push({
        id: chapter.id,
        title: chapter.title,
        sectionId: section.id,
        folderRelpath: `manuscript/${section.id}/${chapter.id}`,
        meta: chapter.meta ?? {},
        labelNumber: labels.number,
        labelTitle: labels.title,
        labelBoth: labels.both,
      });
      for (const child of chapter.children ?? []) {
        if (child.type !== "scene") continue;
        scenes.push({
          id: child.id,
          title: child.title || "Scene",
          chapterId: chapter.id,
        });
      }
    }
  }
  const addMatter = (node: TreeNode | null) => {
    for (const child of node?.children ?? []) {
      if (child.type !== "scene") continue;
      scenes.push({
        id: child.id,
        title: child.title || "Scene",
        chapterId: null,
      });
    }
  };
  addMatter(front);
  addMatter(back);
  return { chapters, scenes, anchors, records };
}

/** Active ops map inputs to the first output. Undone ops map outputs to the first input. */
export function resolveSceneId(
  records: LineageRecord[],
  sceneId: string
): string {
  let current = sceneId;
  const seen = new Set([current]);
  for (const rec of records) {
    const inputs = rec.inputs || [];
    const outputs = rec.outputs || [];
    let nxt: string | null = null;
    if (rec.undone) {
      if (outputs.includes(current) && inputs.length) nxt = inputs[0];
    } else if (inputs.includes(current) && outputs.length) {
      nxt = outputs[0];
    }
    if (!nxt || nxt === current) continue;
    if (seen.has(nxt)) break;
    seen.add(nxt);
    current = nxt;
  }
  return current;
}

export function anchorsInHtml(
  html: string,
  sceneId: string,
  sceneTitle: string
): AnchorTarget[] {
  const found: AnchorTarget[] = [];
  const seen = new Set<string>();
  for (const match of html.matchAll(ANCHOR_RE)) {
    const slug = match[1];
    if (!slug || seen.has(slug)) continue;
    seen.add(slug);
    found.push({ slug, sceneId, sceneTitle });
  }
  return found;
}

export function resolveXref(
  kind: string,
  target: string,
  format: string,
  storedLabel: string
): ResolvedXref {
  if (!ready) {
    return { label: storedLabel || "…", broken: false, known: false };
  }
  if (kind === "chapter") {
    const chapter = index.chapters.find((item) => item.id === target);
    if (!chapter) {
      return {
        label: storedLabel || "missing reference",
        broken: true,
        known: true,
      };
    }
    const label =
      format === "number"
        ? chapter.labelNumber
        : format === "title"
          ? chapter.labelTitle
          : chapter.labelBoth;
    return { label, broken: false, known: true, chapterId: chapter.id };
  }
  if (kind === "anchor") {
    const anchor = index.anchors.find((item) => item.slug === target);
    if (!anchor) {
      return {
        label: storedLabel || target || "missing reference",
        broken: true,
        known: true,
        anchorSlug: target,
      };
    }
    return {
      label: anchor.slug,
      broken: false,
      known: true,
      sceneId: anchor.sceneId,
      anchorSlug: anchor.slug,
    };
  }
  const resolved = resolveSceneId(index.records, target);
  const scene = index.scenes.find((item) => item.id === resolved);
  if (!scene) {
    return {
      label: storedLabel || "missing reference",
      broken: true,
      known: true,
    };
  }
  return {
    label: scene.title,
    broken: false,
    known: true,
    sceneId: scene.id,
  };
}
