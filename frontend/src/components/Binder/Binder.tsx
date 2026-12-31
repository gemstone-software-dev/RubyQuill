import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  DndContext,
  PointerSensor,
  closestCenter,
  useDroppable,
  useSensor,
  useSensors,
  type CollisionDetection,
  type DragEndEvent,
} from "@dnd-kit/core";
import {
  SortableContext,
  arrayMove,
  useSortable,
  verticalListSortingStrategy,
} from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";
import * as ContextMenu from "@radix-ui/react-context-menu";
import { Icon, type IconName } from "@/components/ui/Icon";
import { api } from "@/api/client";
import type {
  AssetImage,
  LoreCard,
  LoreCategory,
  RightsFile,
  TrashItem,
  TreeNode,
} from "@/api/types";
import { AssetPicker } from "@/components/Editor/AssetPicker";
import { ImageNameCollisionDialog } from "@/components/Editor/ImageNameCollisionDialog";
import { ImageUploadControls } from "@/components/Editor/ImageUploadControls";
import { deletedAtMs, trashItemLabel } from "@/lib/friendlyTime";
import { ScrollArea } from "@/components/ui/scroll-area";
import { setImageDragData } from "@/lib/binderImageDnD";
import {
  existingImageName,
  imageSuffixesCompatible,
  readOptimizePref,
  REPLACE_CONFIRM,
  replaceProjectImage,
  uploadProjectImage,
} from "@/lib/imageUpload";
import { cn } from "@/lib/utils";
import { ImagePreviewDialog } from "./ImagePreviewDialog";
import { QuillIcon } from "./QuillIcon";
import { RightsFileDialog } from "./RightsFileDialog";
import { downloadRightsFile } from "@/lib/desktopDialogs";

type NodeKind = "section" | "chapter" | "scene" | "break";

const OPTIONAL_FRONT_FORMATS = ["html", "epub", "print"] as const;
type OptionalFrontFormat = (typeof OPTIONAL_FRONT_FORMATS)[number];

function isFormatFolder(node: TreeNode): boolean {
  return node.type === "front_matter_format" || node.type === "front_matter_epub";
}

function formatOfFolder(node: TreeNode): string | null {
  const raw = node.meta?.format;
  if (typeof raw === "string" && raw.trim()) return raw.trim();
  if (node.type === "front_matter_epub") return "epub";
  const title = (node.title || "").trim().toLowerCase();
  if (title === "default" || title === "html" || title === "epub" || title === "print") {
    return title;
  }
  return null;
}

function formatRelpath(fmt: string): string {
  return `front_matter/variations/${fmt}`;
}

function isFormatRelpath(relpath: string | undefined): boolean {
  if (!relpath) return false;
  return (
    relpath.startsWith("front_matter/variations/") || relpath === "front_matter/epub"
  );
}

/** Tint binder icons; on selected rows inherit paper color instead. */
function tintIcon(tint: string, selected?: boolean) {
  return cn("h-3.5 w-3.5 shrink-0", !selected && tint);
}

/** White quill on blue chip for binder major breaks. */
function BreakBinderIcon() {
  return (
    <span className="inline-flex h-4 w-4 shrink-0 items-center justify-center rounded-sm bg-blue-600 text-white">
      <QuillIcon className="h-2.5 w-2.5" />
    </span>
  );
}

const SECTION_DROP_PREFIX = "drop:section:";

/** Exclude the active sortable (and its drop: twin) so cross-list drops resolve. */
const manuscriptCollision: CollisionDetection = (args) => {
  const activeId = String(args.active.id);
  const dropTwin = `drop:${activeId}`;
  return closestCenter({
    ...args,
    droppableContainers: args.droppableContainers.filter((c) => {
      const id = String(c.id);
      return id !== activeId && id !== dropTwin;
    }),
  });
};

function SectionDropTarget({
  sectionId,
  disabled,
  className,
  children,
  ...rest
}: {
  sectionId: string;
  disabled?: boolean;
  className?: string;
  children: React.ReactNode;
} & React.HTMLAttributes<HTMLDivElement>) {
  const { setNodeRef, isOver } = useDroppable({
    id: `${SECTION_DROP_PREFIX}${sectionId}`,
    disabled,
  });
  return (
    <div
      ref={setNodeRef}
      className={cn(className, isOver && "ring-1 ring-ink-400")}
      {...rest}
    >
      {children}
    </div>
  );
}

const LORE_CATEGORY_ICONS: Record<
  LoreCategory,
  { name: IconName; tint: string }
> = {
  character: { name: "person", tint: "rq-tint-rose" },
  location: { name: "apartment", tint: "rq-tint-sky" },
  lore: { name: "public", tint: "rq-tint-violet" },
};

export type CreateNodeRequest = {
  kind: NodeKind;
  parentRelpath: string;
  afterId: string | null;
};

export type CreateNodeResult = {
  node: TreeNode;
  parentOrder: string[];
};

export type MoveNodeRequest = {
  kind: NodeKind;
  id: string;
  fromParentRelpath: string;
  toParentRelpath: string;
  afterId: string | null;
};

export type DeleteNodeRequest =
  | { kind: "scene"; id: string }
  | { kind: "break"; id: string }
  | { kind: "chapter"; id: string; sectionId: string }
  | { kind: "section"; id: string }
  | { kind: "lore"; id: string };

type BinderSelection =
  | {
      kind: NodeKind;
      id: string;
      parentRelpath: string;
      renameRelpath: string;
      sectionId?: string;
    }
  | { kind: "lore_category"; category: LoreCategory }
  | { kind: "lore_card"; id: string; category: LoreCategory }
  | { kind: "matter"; region: "front_matter" | "back_matter" }
  | { kind: "image"; path: string }
  | { kind: "rights"; name: string }
  | { kind: "trash_root" }
  | { kind: "trash_item"; id: string; trashType: TrashItem["trash_type"] };

type Props = {
  tree: TreeNode;
  frontMatter: TreeNode;
  backMatter: TreeNode;
  loreCards: LoreCard[];
  assetImages: AssetImage[];
  trashItems: TrashItem[];
  selectedSceneId: string | null;
  selectedLoreId: string | null;
  readOnly?: boolean;
  projectSlug?: string;
  onSelectScene: (sceneId: string) => void;
  /** Chapter/section focus for metadata UI (clears when a scene is selected). */
  onSelectFolder?: (
    focus: {
      kind: "section" | "chapter";
      id: string;
      folderRelpath: string;
      title: string;
      meta: Record<string, unknown>;
    } | null
  ) => void;
  onSelectLore: (cardId: string | null) => void;
  onInsertImage?: (image: AssetImage) => void;
  onDeleteImage?: (image: AssetImage) => Promise<void>;
  /** False when no open scene or read-only — disables Insert menu items. */
  canInsertImage?: boolean;
  onImagesChanged?: () => void;
  /** Files under `rights/` (licenses, releases, receipts); never compiled. */
  rightsFiles?: RightsFile[];
  onRightsChanged?: () => void;
  onDeleteRights?: (file: RightsFile) => Promise<void>;
  onReorder: (folderRelpath: string, order: string[]) => Promise<void>;
  onMoveNode: (req: MoveNodeRequest) => Promise<void>;
  onRenameNode: (
    kind: NodeKind,
    id: string,
    folderRelpath: string,
    title: string
  ) => Promise<void>;
  onCreateNode: (req: CreateNodeRequest) => Promise<CreateNodeResult>;
  onDeleteNode: (req: DeleteNodeRequest) => Promise<void>;
  onCombineScenes?: (sceneAId: string, sceneBId: string) => Promise<void>;
  onSplitScene?: (sceneId: string) => Promise<void>;
  onEditChapter?: (chapterId: string) => void;
  onRestoreTrash: (itemId: string) => Promise<void>;
  onEmptyTrash: () => Promise<void>;
  /** Open a trashed scene read-only in the center pane. */
  onSelectTrashScene?: (item: TrashItem) => void;
  onCreateLore: (category: LoreCategory) => Promise<void>;
  onCreateFrontMatterFormat?: (
    format: "html" | "epub" | "print"
  ) => Promise<void>;
  onDeleteFrontMatterFormat?: (
    format: "html" | "epub" | "print"
  ) => Promise<void>;
  onSetChapterHeaderImage?: (
    folderRelpath: string,
    headerImage: string | null
  ) => Promise<void>;
  onOpenSettings?: () => void;
  /** When set, binder shows compile-include checkboxes (session selection). */
  compileIncludeIds?: Set<string> | null;
  onCompileIncludeToggle?: (
    nodeId: string,
    cascadeIds: string[],
    include: boolean
  ) => void;
};

function CompileIncludeCheck({
  nodeId,
  cascadeIds,
  includeIds,
  onToggle,
}: {
  nodeId: string;
  cascadeIds: string[];
  includeIds: Set<string>;
  onToggle: (nodeId: string, cascadeIds: string[], include: boolean) => void;
}) {
  const checked = includeIds.has(nodeId);
  return (
    <input
      type="checkbox"
      className="h-3.5 w-3.5 shrink-0 accent-ink-800"
      checked={checked}
      title={checked ? "Include in compile" : "Exclude from compile"}
      onClick={(e) => e.stopPropagation()}
      onChange={(e) => {
        e.stopPropagation();
        onToggle(nodeId, cascadeIds, e.target.checked);
      }}
    />
  );
}

type Editing = {
  kind: NodeKind;
  id: string;
  folderRelpath: string;
  draft: string;
};

function menuItemClass() {
  return cn(
    "relative flex cursor-default select-none items-center rounded-sm px-2 py-1.5 text-sm outline-none",
    "data-[highlighted]:bg-ink-100 data-[disabled]:pointer-events-none data-[disabled]:opacity-40"
  );
}

function RenameInput({
  value,
  onChange,
  onCommit,
  onCancel,
}: {
  value: string;
  onChange: (v: string) => void;
  onCommit: () => void;
  onCancel: () => void;
}) {
  const ref = useRef<HTMLInputElement>(null);
  useEffect(() => {
    ref.current?.focus();
    ref.current?.select();
  }, []);
  return (
    <input
      ref={ref}
      value={value}
      onChange={(e) => onChange(e.target.value)}
      onClick={(e) => e.stopPropagation()}
      onPointerDown={(e) => e.stopPropagation()}
      onKeyDown={(e) => {
        e.stopPropagation();
        if (e.key === "Enter") {
          e.preventDefault();
          onCommit();
        } else if (e.key === "Escape") {
          e.preventDefault();
          onCancel();
        }
      }}
      onBlur={() => onCommit()}
      className="min-w-0 flex-1 rounded border border-ink-300 bg-paper px-1 py-0.5 text-sm text-ink-900 outline-none focus:border-ink-500"
    />
  );
}

function FolderHeader({
  id,
  label,
  icon,
  open,
  selected,
  onToggle,
  onSelect,
  depth = 0,
  menu,
  leading,
}: {
  id: string;
  label: string;
  icon: React.ReactNode;
  open: boolean;
  selected?: boolean;
  onToggle: () => void;
  onSelect?: () => void;
  depth?: number;
  menu?: React.ReactNode;
  leading?: React.ReactNode;
}) {
  const body = (
    <div
      role="button"
      tabIndex={0}
      className={cn(
        "flex w-full cursor-pointer items-center gap-1 rounded-md px-2 py-1 text-left text-sm font-medium",
        selected ? "bg-ink-800 text-paper" : "text-ink-800 hover:bg-ink-100"
      )}
      style={{ paddingLeft: 8 + depth * 14 }}
      onClick={() => {
        onSelect?.();
        onToggle();
      }}
      onKeyDown={(e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          onSelect?.();
          onToggle();
        }
      }}
    >
      {leading}
      {open ? (
        <Icon name="expand_more" className="h-3.5 w-3.5 shrink-0" />
      ) : (
        <Icon name="chevron_right" className="h-3.5 w-3.5 shrink-0" />
      )}
      <span className="shrink-0">{icon}</span>
      <span className="truncate">{label}</span>
    </div>
  );
  if (!menu) return <div key={id}>{body}</div>;
  return (
    <ContextMenu.Root>
      <ContextMenu.Trigger asChild>{body}</ContextMenu.Trigger>
      <ContextMenu.Portal>
        <ContextMenu.Content
          className="z-50 min-w-[10rem] rounded-md border border-ink-200 bg-paper p-1 shadow-md"
          onCloseAutoFocus={(e) => e.preventDefault()}
        >
          {menu}
        </ContextMenu.Content>
      </ContextMenu.Portal>
    </ContextMenu.Root>
  );
}

function SortableRow({
  id,
  depth,
  label,
  icon,
  selected,
  onClick,
  leading,
  trailing,
  kind,
  editing,
  draft,
  onDraftChange,
  onCommit,
  onCancel,
  onStartRename,
  onAddSibling,
  onAddChild,
  onAddBreak,
  onCombineWithNext,
  onSplitAtCaret,
  onEditChapter,
  onDelete,
  onSetHeaderImage,
  onClearHeaderImage,
  disabled,
  droppable,
}: {
  id: string;
  depth: number;
  label: string;
  icon: React.ReactNode;
  selected?: boolean;
  onClick?: () => void;
  leading?: React.ReactNode;
  trailing?: React.ReactNode;
  kind: "chapter" | "scene" | "break";
  editing: boolean;
  draft: string;
  onDraftChange: (v: string) => void;
  onCommit: () => void;
  onCancel: () => void;
  onStartRename: () => void;
  onAddSibling?: () => void;
  onAddChild?: () => void;
  onAddBreak?: () => void;
  onCombineWithNext?: () => void;
  onSplitAtCaret?: () => void;
  onEditChapter?: () => void;
  onDelete?: () => void;
  onSetHeaderImage?: () => void;
  onClearHeaderImage?: () => void;
  disabled?: boolean;
  droppable?: boolean;
}) {
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } =
    useSortable({ id, disabled: editing || disabled });
  const { setNodeRef: setDropRef, isOver } = useDroppable({
    id: `drop:${id}`,
    disabled: !droppable || disabled,
  });

  const ref = (node: HTMLDivElement | null) => {
    setNodeRef(node);
    if (droppable) setDropRef(node);
  };

  return (
    <ContextMenu.Root>
      <ContextMenu.Trigger asChild disabled={disabled}>
        <div
          ref={ref}
          style={{
            transform: CSS.Transform.toString(transform),
            transition,
            paddingLeft: 8 + depth * 14,
          }}
          className={cn(
            "group flex cursor-pointer items-center gap-1.5 rounded-md px-2 py-1 text-sm",
            selected ? "bg-ink-800 text-paper" : "text-ink-800 hover:bg-ink-100",
            isDragging && "opacity-60",
            isOver && "ring-1 ring-ink-400"
          )}
          onClick={editing ? undefined : onClick}
          onDoubleClick={(e) => {
            e.stopPropagation();
            e.preventDefault();
            if (!editing && !disabled) onStartRename();
          }}
          {...attributes}
          {...(editing ? {} : listeners)}
        >
          {leading}
          {trailing}
          <span className="shrink-0">{icon}</span>
          {editing ? (
            <RenameInput
              value={draft}
              onChange={onDraftChange}
              onCommit={onCommit}
              onCancel={onCancel}
            />
          ) : (
            <span className="truncate">{label}</span>
          )}
        </div>
      </ContextMenu.Trigger>
      <ContextMenu.Portal>
        <ContextMenu.Content
          className="z-50 min-w-[10rem] rounded-md border border-ink-200 bg-paper p-1 shadow-md"
          onCloseAutoFocus={(e) => e.preventDefault()}
        >
          <ContextMenu.Item
            disabled={disabled}
            className={menuItemClass()}
            onSelect={() => onStartRename()}
          >
            Rename
          </ContextMenu.Item>
          {onAddSibling && (
            <ContextMenu.Item
              disabled={disabled}
              className={menuItemClass()}
              onSelect={() => onAddSibling()}
            >
              {kind === "chapter"
                ? "Add Chapter"
                : kind === "break"
                  ? "Add Scene"
                  : "Add Scene"}
            </ContextMenu.Item>
          )}
          {kind === "chapter" && onEditChapter && (
            <ContextMenu.Item
              disabled={disabled}
              className={menuItemClass()}
              onSelect={() => onEditChapter()}
            >
              Edit Chapter
            </ContextMenu.Item>
          )}
          {kind === "chapter" && onAddChild && (
            <ContextMenu.Item
              disabled={disabled}
              className={menuItemClass()}
              onSelect={() => onAddChild()}
            >
              Add Scene
            </ContextMenu.Item>
          )}
          {(kind === "chapter" || kind === "scene" || kind === "break") &&
            onAddBreak && (
              <ContextMenu.Item
                disabled={disabled}
                className={menuItemClass()}
                onSelect={() => onAddBreak()}
              >
                Add Major Break
              </ContextMenu.Item>
            )}
          {kind === "scene" && onCombineWithNext && (
            <ContextMenu.Item
              disabled={disabled}
              className={menuItemClass()}
              onSelect={() => onCombineWithNext()}
            >
              Combine with Next Scene
            </ContextMenu.Item>
          )}
          {kind === "scene" && onSplitAtCaret && (
            <ContextMenu.Item
              disabled={disabled}
              className={menuItemClass()}
              onSelect={() => onSplitAtCaret()}
            >
              Split at Caret
            </ContextMenu.Item>
          )}
          {onDelete && (
            <ContextMenu.Item
              disabled={disabled}
              className={menuItemClass()}
              onSelect={() => onDelete()}
            >
              Delete
            </ContextMenu.Item>
          )}
          {kind === "chapter" && onSetHeaderImage && (
            <ContextMenu.Item
              disabled={disabled}
              className={menuItemClass()}
              onSelect={() => onSetHeaderImage()}
            >
              Set header image…
            </ContextMenu.Item>
          )}
          {kind === "chapter" && onClearHeaderImage && (
            <ContextMenu.Item
              disabled={disabled}
              className={menuItemClass()}
              onSelect={() => onClearHeaderImage()}
            >
              Clear header image
            </ContextMenu.Item>
          )}
        </ContextMenu.Content>
      </ContextMenu.Portal>
    </ContextMenu.Root>
  );
}

function findSceneParent(
  tree: TreeNode,
  sceneId: string
): { sectionId: string; chapterId: string; chapterPath: string } | null {
  for (const section of tree.children ?? []) {
    if (section.type !== "section") continue;
    for (const chapter of section.children ?? []) {
      if (chapter.type !== "chapter") continue;
      if ((chapter.children ?? []).some((s) => s.id === sceneId)) {
        return {
          sectionId: section.id,
          chapterId: chapter.id,
          chapterPath: `manuscript/${section.id}/${chapter.id}`,
        };
      }
    }
  }
  return null;
}

const LORE_FOLDERS: { category: LoreCategory; label: string }[] = [
  { category: "character", label: "Characters" },
  { category: "location", label: "Locations" },
  { category: "lore", label: "Lore" },
];

export function Binder({
  tree,
  frontMatter,
  backMatter,
  loreCards,
  assetImages,
  trashItems,
  selectedSceneId,
  selectedLoreId,
  readOnly = false,
  projectSlug,
  onSelectScene,
  onSelectFolder,
  onSelectLore,
  onInsertImage,
  onDeleteImage,
  canInsertImage = false,
  onImagesChanged,
  rightsFiles = [],
  onRightsChanged,
  onDeleteRights,
  onReorder,
  onMoveNode,
  onRenameNode,
  onCreateNode,
  onDeleteNode,
  onCombineScenes,
  onSplitScene,
  onEditChapter,
  onRestoreTrash,
  onEmptyTrash,
  onSelectTrashScene,
  onCreateLore,
  onCreateFrontMatterFormat,
  onDeleteFrontMatterFormat,
  onSetChapterHeaderImage,
  onOpenSettings,
  compileIncludeIds = null,
  onCompileIncludeToggle,
}: Props) {
  const includeMode =
    compileIncludeIds != null && typeof onCompileIncludeToggle === "function";
  const rootRef = useRef<HTMLDivElement>(null);
  const imageUploadRef = useRef<HTMLInputElement>(null);
  const [open, setOpen] = useState<Record<string, boolean>>({
    "region:front_matter": false,
    "region:back_matter": false,
    "region:lore": false,
    "region:images": false,
    "region:rights": false,
    "region:trash": false,
  });
  const [editing, setEditing] = useState<Editing | null>(null);
  const [headerPickerPath, setHeaderPickerPath] = useState<string | null>(null);
  const [previewImage, setPreviewImage] = useState<AssetImage | null>(null);
  const imageReplaceRef = useRef<HTMLInputElement>(null);
  const replaceTargetRef = useRef<AssetImage | null>(null);
  const [pendingUpload, setPendingUpload] = useState<File | null>(null);
  const [uploadCollision, setUploadCollision] = useState<string | null>(null);
  const rightsUploadRef = useRef<HTMLInputElement>(null);
  const [rightsDialogFile, setRightsDialogFile] = useState<RightsFile | null>(
    null
  );
  const [selection, setSelection] = useState<BinderSelection | null>(null);
  const [creating, setCreating] = useState(false);
  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 6 } })
  );

  const isOpen = (id: string, fallback = true) =>
    open[id] === undefined ? fallback : open[id];

  const toggle = (id: string) =>
    setOpen((prev) => ({ ...prev, [id]: !isOpen(id) }));

  const ensureOpen = (id: string) =>
    setOpen((prev) => ({ ...prev, [id]: true }));

  const sections = useMemo(
    () => (tree.children ?? []).filter((n) => n.type === "section"),
    [tree]
  );

  const chapterParentMap = useMemo(() => {
    const map = new Map<string, { sectionId: string; sectionPath: string }>();
    for (const section of sections) {
      for (const chapter of section.children ?? []) {
        if (chapter.type === "chapter") {
          map.set(chapter.id, {
            sectionId: section.id,
            sectionPath: `manuscript/${section.id}`,
          });
        }
      }
    }
    return map;
  }, [sections]);

  const sceneParentMap = useMemo(() => {
    const map = new Map<
      string,
      {
        chapterPath: string;
        sectionId: string;
        chapterId: string;
        kind: "scene" | "break";
      }
    >();
    for (const section of sections) {
      for (const chapter of section.children ?? []) {
        if (chapter.type !== "chapter") continue;
        const chapterPath = `manuscript/${section.id}/${chapter.id}`;
        for (const leaf of chapter.children ?? []) {
          if (leaf.type === "scene" || leaf.type === "break") {
            map.set(leaf.id, {
              chapterPath,
              sectionId: section.id,
              chapterId: chapter.id,
              kind: leaf.type,
            });
          }
        }
      }
    }
    return map;
  }, [sections]);

  useEffect(() => {
    if (!selectedSceneId) return;
    const parent = findSceneParent(tree, selectedSceneId);
    if (parent) {
      setSelection({
        kind: "scene",
        id: selectedSceneId,
        parentRelpath: parent.chapterPath,
        renameRelpath: parent.chapterPath,
        sectionId: parent.sectionId,
      });
      return;
    }
    const formatFolder = (frontMatter.children ?? []).find(
      (c) =>
        isFormatFolder(c) &&
        (c.children ?? []).some((s) => s.id === selectedSceneId)
    );
    if (formatFolder) {
      const fmt = formatOfFolder(formatFolder) || "default";
      const rel = formatRelpath(fmt);
      setSelection({
        kind: "scene",
        id: selectedSceneId,
        parentRelpath: rel,
        renameRelpath: rel,
      });
      return;
    }
    for (const region of [frontMatter, backMatter]) {
      if ((region.children ?? []).some((s) => s.type === "scene" && s.id === selectedSceneId)) {
        const rel =
          region.type === "front_matter"
            ? "front_matter/default"
            : "back_matter/default";
        setSelection({
          kind: "scene",
          id: selectedSceneId,
          parentRelpath: rel,
          renameRelpath: rel,
        });
      }
    }
  }, [selectedSceneId, tree, frontMatter, backMatter]);

  const startRename = (
    kind: NodeKind,
    id: string,
    folderRelpath: string,
    title: string
  ) => {
    if (readOnly) return;
    setEditing({ kind, id, folderRelpath, draft: title });
  };

  const cancelRename = () => setEditing(null);

  const commitRename = async () => {
    if (!editing) return;
    const next = editing.draft.trim();
    const current = editing;
    setEditing(null);
    if (!next) return;
    await onRenameNode(current.kind, current.id, current.folderRelpath, next);
  };

  const isEditing = (kind: NodeKind, id: string) =>
    editing?.kind === kind && editing.id === id;

  const isSelected = (kind: string, id: string) => {
    if (!selection) return false;
    if (selection.kind === "lore_card") return kind === "lore_card" && selection.id === id;
    if (selection.kind === "trash_item") return kind === "trash_item" && selection.id === id;
    if ("id" in selection) return selection.kind === kind && selection.id === id;
    return false;
  };

  const createAndRename = async (req: CreateNodeRequest) => {
    if (readOnly || creating) return;
    setCreating(true);
    try {
      const result = await onCreateNode(req);
      const node = result.node;
      const kind = node.type as NodeKind;
      if (kind === "section") {
        setSelection({
          kind: "section",
          id: node.id,
          parentRelpath: "manuscript",
          renameRelpath: `manuscript/${node.id}`,
        });
        onSelectFolder?.({
          kind: "section",
          id: node.id,
          folderRelpath: `manuscript/${node.id}`,
          title: node.title,
          meta: (node.meta as Record<string, unknown>) ?? {},
        });
        startRename("section", node.id, `manuscript/${node.id}`, node.title);
      } else if (kind === "chapter") {
        const sectionId = req.parentRelpath.split("/")[1];
        if (sectionId) ensureOpen(sectionId);
        setSelection({
          kind: "chapter",
          id: node.id,
          parentRelpath: req.parentRelpath,
          renameRelpath: `${req.parentRelpath}/${node.id}`,
          sectionId,
        });
        onSelectFolder?.({
          kind: "chapter",
          id: node.id,
          folderRelpath: `${req.parentRelpath}/${node.id}`,
          title: node.title,
          meta: (node.meta as Record<string, unknown>) ?? {},
        });
        startRename(
          "chapter",
          node.id,
          `${req.parentRelpath}/${node.id}`,
          node.title
        );
      } else if (kind === "break") {
        const parts = req.parentRelpath.split("/");
        if (parts[0] === "manuscript") {
          if (parts[1]) ensureOpen(parts[1]);
          if (parts[2]) ensureOpen(parts[2]);
        } else {
          ensureOpen(`region:${parts[0]}`);
        }
        setSelection({
          kind: "break",
          id: node.id,
          parentRelpath: req.parentRelpath,
          renameRelpath: req.parentRelpath,
        });
        startRename("break", node.id, req.parentRelpath, node.title);
      } else {
        const parts = req.parentRelpath.split("/");
        if (parts[0] === "manuscript") {
          if (parts[1]) ensureOpen(parts[1]);
          if (parts[2]) ensureOpen(parts[2]);
        } else {
          ensureOpen(`region:${parts[0]}`);
        }
        setSelection({
          kind: "scene",
          id: node.id,
          parentRelpath: req.parentRelpath,
          renameRelpath: req.parentRelpath,
        });
        onSelectScene(node.id);
        startRename("scene", node.id, req.parentRelpath, node.title);
      }
    } finally {
      setCreating(false);
    }
  };

  const handlePlus = () => {
    if (readOnly || creating) return;
    if (!selection) {
      void createAndRename({
        kind: "section",
        parentRelpath: "manuscript",
        afterId: null,
      });
      return;
    }
    if (selection.kind === "lore_category") {
      void onCreateLore(selection.category);
      return;
    }
    if (selection.kind === "matter") {
      const rel =
        selection.region === "front_matter"
          ? "front_matter/default"
          : "back_matter/default";
      void createAndRename({
        kind: "scene",
        parentRelpath: rel,
        afterId: null,
      });
      return;
    }
    if (selection.kind === "scene" || selection.kind === "break") {
      if (isFormatRelpath(selection.parentRelpath)) return;
      void createAndRename({
        kind: "scene",
        parentRelpath: selection.parentRelpath,
        afterId: selection.id,
      });
      return;
    }
    if (selection.kind === "section" || selection.kind === "chapter") {
      void createAndRename({
        kind: selection.kind,
        parentRelpath: selection.parentRelpath,
        afterId: selection.id,
      });
    }
  };

  const handleDeleteSelection = useCallback(async () => {
    if (readOnly || editing || !selection) return;
    if (selection.kind === "scene") {
      if (isFormatRelpath(selection.parentRelpath)) return;
      await onDeleteNode({ kind: "scene", id: selection.id });
    } else if (selection.kind === "break") {
      await onDeleteNode({ kind: "break", id: selection.id });
    } else if (selection.kind === "chapter" && selection.sectionId) {
      await onDeleteNode({
        kind: "chapter",
        id: selection.id,
        sectionId: selection.sectionId,
      });
    } else if (selection.kind === "section") {
      await onDeleteNode({ kind: "section", id: selection.id });
    } else if (selection.kind === "lore_card") {
      await onDeleteNode({ kind: "lore", id: selection.id });
    } else if (selection.kind === "image" && onDeleteImage) {
      const img = assetImages.find((i) => i.path === selection.path);
      if (img) {
        setPreviewImage((prev) => (prev?.path === img.path ? null : prev));
        await onDeleteImage(img);
        setSelection(null);
      }
    } else if (selection.kind === "rights" && onDeleteRights) {
      const file = rightsFiles.find((f) => f.name === selection.name);
      if (file) {
        setRightsDialogFile((prev) => (prev?.name === file.name ? null : prev));
        await onDeleteRights(file);
        setSelection(null);
      }
    }
  }, [
    readOnly,
    editing,
    selection,
    onDeleteNode,
    onDeleteImage,
    assetImages,
    onDeleteRights,
    rightsFiles,
  ]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Delete" && e.key !== "Backspace") return;
      // Backspace only for file soft-delete (avoid browser history on other rows)
      if (
        e.key === "Backspace" &&
        selection?.kind !== "image" &&
        selection?.kind !== "rights"
      ) {
        return;
      }
      const target = e.target as HTMLElement | null;
      if (
        target &&
        (target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.isContentEditable)
      ) {
        return;
      }
      if (!rootRef.current) return;
      const focusInBinder =
        rootRef.current === document.activeElement ||
        rootRef.current.contains(document.activeElement);
      if (!focusInBinder) return;
      if (editing) return;
      e.preventDefault();
      void handleDeleteSelection();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [editing, handleDeleteSelection, selection?.kind]);

  const handleManuscriptDragEnd = async (event: DragEndEvent) => {
    const { active, over } = event;
    if (!over) return;
    const activeId = String(active.id);
    const overRaw = String(over.id);
    const overSectionId = overRaw.startsWith(SECTION_DROP_PREFIX)
      ? overRaw.slice(SECTION_DROP_PREFIX.length)
      : null;
    const overId = overSectionId
      ? ""
      : overRaw.startsWith("drop:")
        ? overRaw.slice(5)
        : overRaw;
    if (!overSectionId && activeId === overId) return;

    if (chapterParentMap.has(activeId)) {
      const source = chapterParentMap.get(activeId)!;
      let targetSectionPath: string | null = null;
      let afterId: string | null = null;
      if (overSectionId) {
        targetSectionPath = `manuscript/${overSectionId}`;
        afterId = null;
      } else {
        const overChapter = chapterParentMap.get(overId);
        if (overChapter) {
          targetSectionPath = overChapter.sectionPath;
          afterId = overId;
        } else {
          const overScene = sceneParentMap.get(overId);
          if (overScene) {
            targetSectionPath = `manuscript/${overScene.sectionId}`;
            afterId = overScene.chapterId;
          }
        }
      }
      if (targetSectionPath && targetSectionPath !== source.sectionPath) {
        await onMoveNode({
          kind: "chapter",
          id: activeId,
          fromParentRelpath: source.sectionPath,
          toParentRelpath: targetSectionPath,
          afterId,
        });
        return;
      }
      const overChapter = overId ? chapterParentMap.get(overId) : undefined;
      if (overChapter && overChapter.sectionPath === source.sectionPath) {
        const section = sections.find((s) => s.id === source.sectionId);
        if (!section) return;
        const ids = (section.children ?? [])
          .filter((c) => c.type === "chapter")
          .map((c) => c.id);
        const oldIndex = ids.indexOf(activeId);
        const newIndex = ids.indexOf(overId);
        if (oldIndex < 0 || newIndex < 0 || oldIndex === newIndex) return;
        await onReorder(source.sectionPath, arrayMove(ids, oldIndex, newIndex));
      }
      return;
    }

    if (sceneParentMap.has(activeId)) {
      const source = sceneParentMap.get(activeId)!;
      if (overSectionId) {
        const section = sections.find((s) => s.id === overSectionId);
        const firstChapter = (section?.children ?? []).find(
          (c) => c.type === "chapter"
        );
        if (!firstChapter) return;
        const toPath = `manuscript/${overSectionId}/${firstChapter.id}`;
        if (toPath === source.chapterPath) return;
        await onMoveNode({
          kind: source.kind,
          id: activeId,
          fromParentRelpath: source.chapterPath,
          toParentRelpath: toPath,
          afterId: null,
        });
        return;
      }
      const overScene = sceneParentMap.get(overId);
      if (overScene && overScene.chapterPath !== source.chapterPath) {
        await onMoveNode({
          kind: source.kind,
          id: activeId,
          fromParentRelpath: source.chapterPath,
          toParentRelpath: overScene.chapterPath,
          afterId: overId,
        });
        return;
      }
      const overChapter = chapterParentMap.get(overId);
      if (overChapter) {
        const toPath = `manuscript/${overChapter.sectionId}/${overId}`;
        if (toPath !== source.chapterPath) {
          await onMoveNode({
            kind: source.kind,
            id: activeId,
            fromParentRelpath: source.chapterPath,
            toParentRelpath: toPath,
            afterId: null,
          });
          return;
        }
      }
      if (overScene && overScene.chapterPath === source.chapterPath) {
        const section = sections.find((s) => s.id === source.sectionId);
        const chapter = section?.children?.find(
          (c) => c.type === "chapter" && c.id === source.chapterId
        );
        if (!chapter) return;
        const ids = (chapter.children ?? [])
          .filter((s) => s.type === "scene" || s.type === "break")
          .map((s) => s.id);
        const oldIndex = ids.indexOf(activeId);
        const newIndex = ids.indexOf(overId);
        if (oldIndex < 0 || newIndex < 0 || oldIndex === newIndex) return;
        await onReorder(source.chapterPath, arrayMove(ids, oldIndex, newIndex));
      }
    }
  };

  const handleMatterSceneDragEnd = async (
    event: DragEndEvent,
    parentRelpath: string,
    parent: TreeNode
  ) => {
    const { active, over } = event;
    if (!over || active.id === over.id) return;
    const kids = (parent.children ?? []).filter(
      (s) => s.type === "scene" || s.type === "break"
    );
    const ids = kids.map((k) => k.id);
    const oldIndex = ids.indexOf(String(active.id));
    const newIndex = ids.indexOf(String(over.id));
    if (oldIndex < 0 || newIndex < 0) return;
    await onReorder(parentRelpath, arrayMove(ids, oldIndex, newIndex));
  };

  const trashGroups = useMemo(() => {
    const groups = new Map<string, TrashItem[]>();
    for (const item of trashItems) {
      const key = item.original_parent_title || "Unknown";
      const list = groups.get(key) ?? [];
      list.push(item);
      groups.set(key, list);
    }
    const entries = [...groups.entries()].map(([title, items]) => {
      const sorted = [...items].sort(
        (a, b) => deletedAtMs(b.deleted_at) - deletedAtMs(a.deleted_at)
      );
      const newest = sorted.reduce(
        (max, it) => Math.max(max, deletedAtMs(it.deleted_at)),
        0
      );
      return { title, items: sorted, newest };
    });
    entries.sort((a, b) => b.newest - a.newest);
    return entries.map((e) => [e.title, e.items] as [string, TrashItem[]]);
  }, [trashItems]);

  const renderMatter = (
    region: "front_matter" | "back_matter",
    node: TreeNode,
    icon: React.ReactNode
  ) => {
    const regionKey = `region:${region}`;
    const relpath =
      region === "front_matter" ? "front_matter/default" : "back_matter/default";
    const scenes = (node.children ?? []).filter((s) => s.type === "scene");
    const formatFolders =
      region === "front_matter"
        ? (node.children ?? []).filter((c) => isFormatFolder(c))
        : [];
    const presentFormats = new Set(
      formatFolders
        .map((folder) => formatOfFolder(folder))
        .filter((fmt): fmt is string => Boolean(fmt))
    );
    return (
      <div>
        <FolderHeader
          id={regionKey}
          label={node.title || (region === "front_matter" ? "Front Matter" : "Back Matter")}
          icon={icon}
          open={isOpen(regionKey, false)}
          selected={
            selection?.kind === "matter" && selection.region === region
          }
          onToggle={() => toggle(regionKey)}
          onSelect={() => setSelection({ kind: "matter", region })}
          leading={
            includeMode && compileIncludeIds && scenes.length > 0 ? (
              <CompileIncludeCheck
                nodeId={scenes[0].id}
                cascadeIds={scenes.map((s) => s.id)}
                includeIds={
                  scenes.every((s) => compileIncludeIds.has(s.id))
                    ? compileIncludeIds
                    : new Set<string>()
                }
                onToggle={(_id, cascade, include) =>
                  onCompileIncludeToggle!(cascade[0], cascade, include)
                }
              />
            ) : undefined
          }
          menu={
            !readOnly ? (
              <>
                <ContextMenu.Item
                  className={menuItemClass()}
                  onSelect={() =>
                    void createAndRename({
                      kind: "scene",
                      parentRelpath: relpath,
                      afterId: null,
                    })
                  }
                >
                  Add Scene
                </ContextMenu.Item>
                {region === "front_matter" &&
                  OPTIONAL_FRONT_FORMATS.filter(
                    (fmt) => !presentFormats.has(fmt)
                  ).map((fmt) => (
                    <ContextMenu.Item
                      key={fmt}
                      className={menuItemClass()}
                      onSelect={() => void onCreateFrontMatterFormat?.(fmt)}
                    >
                      Add {fmt === "html" ? "HTML" : fmt === "epub" ? "EPUB" : "Print"}{" "}
                      front matter
                    </ContextMenu.Item>
                  ))}
              </>
            ) : null
          }
        />
        {isOpen(regionKey, false) && (
          <>
            <DndContext
              sensors={sensors}
              collisionDetection={closestCenter}
              onDragEnd={(e) =>
                void handleMatterSceneDragEnd(e, relpath, {
                  ...node,
                  children: scenes,
                })
              }
            >
              <SortableContext
                items={scenes.map((s) => s.id)}
                strategy={verticalListSortingStrategy}
              >
                {scenes.map((scene, sceneIndex) => (
                  <SortableRow
                    key={scene.id}
                    id={scene.id}
                    depth={1}
                    label={scene.title}
                    kind="scene"
                    disabled={readOnly}
                    icon={<Icon name="description" className="h-3.5 w-3.5" />}
                    leading={
                      includeMode && compileIncludeIds ? (
                        <CompileIncludeCheck
                          nodeId={scene.id}
                          cascadeIds={[]}
                          includeIds={compileIncludeIds}
                          onToggle={onCompileIncludeToggle!}
                        />
                      ) : undefined
                    }
                    selected={
                      selectedSceneId === scene.id ||
                      isSelected("scene", scene.id)
                    }
                    onClick={() => {
                      setSelection({
                        kind: "scene",
                        id: scene.id,
                        parentRelpath: relpath,
                        renameRelpath: relpath,
                      });
                      onSelectScene(scene.id);
                    }}
                    editing={isEditing("scene", scene.id)}
                    draft={
                      isEditing("scene", scene.id) && editing
                        ? editing.draft
                        : scene.title
                    }
                    onDraftChange={(v) =>
                      setEditing((prev) =>
                        prev ? { ...prev, draft: v } : prev
                      )
                    }
                    onCommit={() => void commitRename()}
                    onCancel={cancelRename}
                    onStartRename={() =>
                      startRename("scene", scene.id, relpath, scene.title)
                    }
                    onAddSibling={() =>
                      void createAndRename({
                        kind: "scene",
                        parentRelpath: relpath,
                        afterId: scene.id,
                      })
                    }
                    onCombineWithNext={
                      onCombineScenes && scenes[sceneIndex + 1]
                        ? () =>
                            void onCombineScenes(
                              scene.id,
                              scenes[sceneIndex + 1]!.id
                            )
                        : undefined
                    }
                    onSplitAtCaret={
                      onSplitScene && selectedSceneId === scene.id
                        ? () => void onSplitScene(scene.id)
                        : undefined
                    }
                    onDelete={() =>
                      void onDeleteNode({ kind: "scene", id: scene.id })
                    }
                  />
                ))}
              </SortableContext>
            </DndContext>
            {formatFolders.map((formatFolder) => {
              const fmt = formatOfFolder(formatFolder) || "default";
              const fmtRel = formatRelpath(fmt);
              const fmtScenes = (formatFolder.children ?? []).filter(
                (s) => s.type === "scene"
              );
              const fmtKey = `region:front_matter_format:${fmt}`;
              const optional = OPTIONAL_FRONT_FORMATS.includes(
                fmt as OptionalFrontFormat
              );
              return (
                <div key={formatFolder.id}>
                  <FolderHeader
                    id={fmtKey}
                    depth={1}
                    label={formatFolder.title || fmt}
                    icon={
                      <Icon
                        name="bookmark"
                        className={tintIcon(
                          "rq-tint-teal",
                          selection?.kind === "scene" &&
                            fmtScenes.some((s) => s.id === selection.id)
                        )}
                      />
                    }
                    open={isOpen(fmtKey, true)}
                    onToggle={() => toggle(fmtKey)}
                    menu={
                      !readOnly && optional ? (
                        <ContextMenu.Item
                          className={menuItemClass()}
                          onSelect={() => {
                            if (
                              window.confirm(
                                `Remove ${formatFolder.title || fmt} front matter? Compile will fall back to Default.`
                              )
                            ) {
                              void onDeleteFrontMatterFormat?.(
                                fmt as OptionalFrontFormat
                              );
                            }
                          }}
                        >
                          Remove {formatFolder.title || fmt} front matter
                        </ContextMenu.Item>
                      ) : null
                    }
                  />
                  {isOpen(fmtKey, true) &&
                    fmtScenes.map((scene) => {
                      const selected =
                        selectedSceneId === scene.id ||
                        isSelected("scene", scene.id);
                      const renaming = isEditing("scene", scene.id);
                      return (
                        <div
                          key={scene.id}
                          role="button"
                          tabIndex={0}
                          style={{ paddingLeft: 8 + 2 * 14 }}
                          className={cn(
                            "flex cursor-pointer items-center gap-1.5 rounded-md px-2 py-1 text-sm",
                            selected
                              ? "bg-ink-800 text-paper"
                              : "text-ink-800 hover:bg-ink-100"
                          )}
                          onClick={() => {
                            if (renaming) return;
                            setSelection({
                              kind: "scene",
                              id: scene.id,
                              parentRelpath: fmtRel,
                              renameRelpath: fmtRel,
                            });
                            onSelectScene(scene.id);
                          }}
                          onKeyDown={(e) => {
                            if (e.key === "Enter" || e.key === " ") {
                              e.preventDefault();
                              setSelection({
                                kind: "scene",
                                id: scene.id,
                                parentRelpath: fmtRel,
                                renameRelpath: fmtRel,
                              });
                              onSelectScene(scene.id);
                            }
                          }}
                          onDoubleClick={(e) => {
                            e.stopPropagation();
                            e.preventDefault();
                            if (!readOnly) {
                              startRename(
                                "scene",
                                scene.id,
                                fmtRel,
                                scene.title
                              );
                            }
                          }}
                        >
                          <span className="shrink-0">
                            <Icon name="description" className="h-3.5 w-3.5" />
                          </span>
                          {renaming && editing ? (
                            <RenameInput
                              value={editing.draft}
                              onChange={(v) =>
                                setEditing((prev) =>
                                  prev ? { ...prev, draft: v } : prev
                                )
                              }
                              onCommit={() => void commitRename()}
                              onCancel={cancelRename}
                            />
                          ) : (
                            <span className="truncate">{scene.title}</span>
                          )}
                        </div>
                      );
                    })}
                </div>
              );
            })}
          </>
        )}
      </div>
    );
  };

  return (
    <div
      ref={rootRef}
      tabIndex={0}
      className="flex h-full flex-col bg-ink-50 outline-none"
    >
      <div className="border-b border-ink-200 px-3 py-2">
        <div className="flex items-center justify-between gap-2">
          <p className="font-sans text-xs font-semibold uppercase tracking-wide text-ink-500">
            Binder
          </p>
          <button
            type="button"
            title="New item"
            disabled={readOnly || creating}
            onClick={handlePlus}
            className={cn(
              "rounded p-0.5 text-ink-600 hover:bg-ink-100 hover:text-ink-900",
              "disabled:pointer-events-none disabled:opacity-40"
            )}
          >
            <Icon name="add" className="h-4 w-4" />
          </button>
        </div>
        <p className="truncate font-display text-base text-ink-900">
          {tree.title}
        </p>
      </div>
      <ScrollArea className="flex-1">
        <div className="space-y-1 p-2">
          <DndContext
            sensors={sensors}
            collisionDetection={manuscriptCollision}
            onDragEnd={(e) => void handleManuscriptDragEnd(e)}
          >
          {sections.map((section) => {
            const sectionPath = `manuscript/${section.id}`;
            const sectionEditing = isEditing("section", section.id);
            return (
              <div key={section.id}>
                <ContextMenu.Root>
                  <ContextMenu.Trigger asChild disabled={readOnly}>
                    <SectionDropTarget
                      sectionId={section.id}
                      disabled={readOnly}
                      role="button"
                      tabIndex={0}
                      className={cn(
                        "flex w-full cursor-pointer items-center gap-1 rounded-md px-2 py-1 text-left text-sm font-medium",
                        isSelected("section", section.id)
                          ? "bg-ink-800 text-paper"
                          : "text-ink-800 hover:bg-ink-100"
                      )}
                      style={{ paddingLeft: 8 }}
                      onClick={() => {
                        setSelection({
                          kind: "section",
                          id: section.id,
                          parentRelpath: "manuscript",
                          renameRelpath: sectionPath,
                        });
                        onSelectFolder?.({
                          kind: "section",
                          id: section.id,
                          folderRelpath: sectionPath,
                          title: section.title,
                          meta: (section.meta as Record<string, unknown>) ?? {},
                        });
                        if (!sectionEditing) toggle(section.id);
                      }}
                      onDoubleClick={(e) => {
                        e.stopPropagation();
                        e.preventDefault();
                        startRename(
                          "section",
                          section.id,
                          sectionPath,
                          section.title
                        );
                      }}
                    >
                      {includeMode && compileIncludeIds ? (
                        <CompileIncludeCheck
                          nodeId={section.id}
                          cascadeIds={(section.children ?? []).flatMap((ch) =>
                            ch.type === "chapter"
                              ? [
                                  ch.id,
                                  ...(ch.children ?? [])
                                    .filter((s) => s.type === "scene")
                                    .map((s) => s.id),
                                ]
                              : []
                          )}
                          includeIds={compileIncludeIds}
                          onToggle={onCompileIncludeToggle!}
                        />
                      ) : null}
                      {isOpen(section.id) ? (
                        <Icon name="expand_more" className="h-3.5 w-3.5 shrink-0" />
                      ) : (
                        <Icon name="chevron_right" className="h-3.5 w-3.5 shrink-0" />
                      )}
                      <Icon
                        name="folder"
                        className={tintIcon(
                          "rq-tint-amber",
                          isSelected("section", section.id)
                        )}
                      />
                      {sectionEditing && editing ? (
                        <RenameInput
                          value={editing.draft}
                          onChange={(v) =>
                            setEditing((prev) =>
                              prev ? { ...prev, draft: v } : prev
                            )
                          }
                          onCommit={() => void commitRename()}
                          onCancel={cancelRename}
                        />
                      ) : (
                        <span className="truncate">{section.title}</span>
                      )}
                    </SectionDropTarget>
                  </ContextMenu.Trigger>
                  <ContextMenu.Portal>
                    <ContextMenu.Content
                      className="z-50 min-w-[10rem] rounded-md border border-ink-200 bg-paper p-1 shadow-md"
                      onCloseAutoFocus={(e) => e.preventDefault()}
                    >
                      <ContextMenu.Item
                        disabled={readOnly}
                        className={menuItemClass()}
                        onSelect={() =>
                          startRename(
                            "section",
                            section.id,
                            sectionPath,
                            section.title
                          )
                        }
                      >
                        Rename
                      </ContextMenu.Item>
                      <ContextMenu.Item
                        disabled={readOnly || creating}
                        className={menuItemClass()}
                        onSelect={() =>
                          void createAndRename({
                            kind: "section",
                            parentRelpath: "manuscript",
                            afterId: section.id,
                          })
                        }
                      >
                        Add Section
                      </ContextMenu.Item>
                      <ContextMenu.Item
                        disabled={readOnly || creating}
                        className={menuItemClass()}
                        onSelect={() =>
                          void createAndRename({
                            kind: "chapter",
                            parentRelpath: sectionPath,
                            afterId: null,
                          })
                        }
                      >
                        Add Chapter
                      </ContextMenu.Item>
                      <ContextMenu.Item
                        disabled={readOnly}
                        className={menuItemClass()}
                        onSelect={() =>
                          void onDeleteNode({
                            kind: "section",
                            id: section.id,
                          })
                        }
                      >
                        Delete
                      </ContextMenu.Item>
                    </ContextMenu.Content>
                  </ContextMenu.Portal>
                </ContextMenu.Root>
                {isOpen(section.id) && (
                    <SortableContext
                      items={(section.children ?? [])
                        .filter((c) => c.type === "chapter")
                        .map((c) => c.id)}
                      strategy={verticalListSortingStrategy}
                    >
                      {(section.children ?? [])
                        .filter((c) => c.type === "chapter")
                        .map((chapter) => {
                          const chapterPath = `${sectionPath}/${chapter.id}`;
                          return (
                            <div key={chapter.id}>
                              <SortableRow
                                id={chapter.id}
                                depth={1}
                                label={chapter.title}
                                kind="chapter"
                                icon={
                                  <Icon
                                    name="folder_copy"
                                    className={tintIcon(
                                      "rq-tint-amber",
                                      isSelected("chapter", chapter.id)
                                    )}
                                  />
                                }
                                disabled={readOnly}
                                droppable
                                leading={
                                  includeMode && compileIncludeIds ? (
                                    <CompileIncludeCheck
                                      nodeId={chapter.id}
                                      cascadeIds={(chapter.children ?? [])
                                        .filter((s) => s.type === "scene")
                                        .map((s) => s.id)}
                                      includeIds={compileIncludeIds}
                                      onToggle={onCompileIncludeToggle!}
                                    />
                                  ) : undefined
                                }
                                selected={isSelected("chapter", chapter.id)}
                                onClick={() => {
                                  setSelection({
                                    kind: "chapter",
                                    id: chapter.id,
                                    parentRelpath: sectionPath,
                                    renameRelpath: chapterPath,
                                    sectionId: section.id,
                                  });
                                  onSelectFolder?.({
                                    kind: "chapter",
                                    id: chapter.id,
                                    folderRelpath: chapterPath,
                                    title: chapter.title,
                                    meta:
                                      (chapter.meta as Record<string, unknown>) ??
                                      {},
                                  });
                                }}
                                editing={isEditing("chapter", chapter.id)}
                                draft={
                                  isEditing("chapter", chapter.id) && editing
                                    ? editing.draft
                                    : chapter.title
                                }
                                onDraftChange={(v) =>
                                  setEditing((prev) =>
                                    prev ? { ...prev, draft: v } : prev
                                  )
                                }
                                onCommit={() => void commitRename()}
                                onCancel={cancelRename}
                                onStartRename={() =>
                                  startRename(
                                    "chapter",
                                    chapter.id,
                                    chapterPath,
                                    chapter.title
                                  )
                                }
                                onAddSibling={() =>
                                  void createAndRename({
                                    kind: "chapter",
                                    parentRelpath: sectionPath,
                                    afterId: chapter.id,
                                  })
                                }
                                onEditChapter={
                                  onEditChapter
                                    ? () => onEditChapter(chapter.id)
                                    : undefined
                                }
                                onAddChild={() =>
                                  void createAndRename({
                                    kind: "scene",
                                    parentRelpath: chapterPath,
                                    afterId: null,
                                  })
                                }
                                onAddBreak={() =>
                                  void createAndRename({
                                    kind: "break",
                                    parentRelpath: chapterPath,
                                    afterId: null,
                                  })
                                }
                                onDelete={() =>
                                  void onDeleteNode({
                                    kind: "chapter",
                                    id: chapter.id,
                                    sectionId: section.id,
                                  })
                                }
                                onSetHeaderImage={
                                  projectSlug && onSetChapterHeaderImage
                                    ? () => setHeaderPickerPath(chapterPath)
                                    : undefined
                                }
                                onClearHeaderImage={
                                  onSetChapterHeaderImage
                                    ? () =>
                                        void onSetChapterHeaderImage(
                                          chapterPath,
                                          null
                                        )
                                    : undefined
                                }
                                trailing={
                                  <button
                                    type="button"
                                    className="shrink-0"
                                    onClick={(e) => {
                                      e.stopPropagation();
                                      toggle(chapter.id);
                                    }}
                                  >
                                    {isOpen(chapter.id) ? (
                                      <Icon name="expand_more" className="h-3 w-3" />
                                    ) : (
                                      <Icon name="chevron_right" className="h-3 w-3" />
                                    )}
                                  </button>
                                }
                              />
                              {isOpen(chapter.id) && (
                                  <SortableContext
                                    items={(chapter.children ?? [])
                                      .filter(
                                        (s) =>
                                          s.type === "scene" || s.type === "break"
                                      )
                                      .map((s) => s.id)}
                                    strategy={verticalListSortingStrategy}
                                  >
                                    {(chapter.children ?? [])
                                      .filter(
                                        (s) =>
                                          s.type === "scene" || s.type === "break"
                                      )
                                      .map((leaf, leafIndex, leaves) =>
                                        leaf.type === "break" ? (
                                          <SortableRow
                                            key={leaf.id}
                                            id={leaf.id}
                                            depth={2}
                                            label={leaf.title}
                                            kind="break"
                                            disabled={readOnly}
                                            droppable
                                            icon={<BreakBinderIcon />}
                                            selected={isSelected(
                                              "break",
                                              leaf.id
                                            )}
                                            onClick={() => {
                                              setSelection({
                                                kind: "break",
                                                id: leaf.id,
                                                parentRelpath: chapterPath,
                                                renameRelpath: chapterPath,
                                                sectionId: section.id,
                                              });
                                            }}
                                            editing={isEditing(
                                              "break",
                                              leaf.id
                                            )}
                                            draft={
                                              isEditing("break", leaf.id) &&
                                              editing
                                                ? editing.draft
                                                : leaf.title
                                            }
                                            onDraftChange={(v) =>
                                              setEditing((prev) =>
                                                prev
                                                  ? { ...prev, draft: v }
                                                  : prev
                                              )
                                            }
                                            onCommit={() => void commitRename()}
                                            onCancel={cancelRename}
                                            onStartRename={() =>
                                              startRename(
                                                "break",
                                                leaf.id,
                                                chapterPath,
                                                leaf.title
                                              )
                                            }
                                            onAddSibling={() =>
                                              void createAndRename({
                                                kind: "scene",
                                                parentRelpath: chapterPath,
                                                afterId: leaf.id,
                                              })
                                            }
                                            onAddBreak={() =>
                                              void createAndRename({
                                                kind: "break",
                                                parentRelpath: chapterPath,
                                                afterId: leaf.id,
                                              })
                                            }
                                            onDelete={() =>
                                              void onDeleteNode({
                                                kind: "break",
                                                id: leaf.id,
                                              })
                                            }
                                          />
                                        ) : (
                                          <SortableRow
                                            key={leaf.id}
                                            id={leaf.id}
                                            depth={2}
                                            label={leaf.title}
                                            kind="scene"
                                            disabled={readOnly}
                                            droppable
                                            leading={
                                              includeMode &&
                                              compileIncludeIds ? (
                                                <CompileIncludeCheck
                                                  nodeId={leaf.id}
                                                  cascadeIds={[]}
                                                  includeIds={
                                                    compileIncludeIds
                                                  }
                                                  onToggle={
                                                    onCompileIncludeToggle!
                                                  }
                                                />
                                              ) : undefined
                                            }
                                            icon={
                                              <Icon name="description" className="h-3.5 w-3.5" />
                                            }
                                            selected={
                                              selectedSceneId === leaf.id ||
                                              isSelected("scene", leaf.id)
                                            }
                                            onClick={() => {
                                              setSelection({
                                                kind: "scene",
                                                id: leaf.id,
                                                parentRelpath: chapterPath,
                                                renameRelpath: chapterPath,
                                                sectionId: section.id,
                                              });
                                              onSelectScene(leaf.id);
                                            }}
                                            editing={isEditing(
                                              "scene",
                                              leaf.id
                                            )}
                                            draft={
                                              isEditing("scene", leaf.id) &&
                                              editing
                                                ? editing.draft
                                                : leaf.title
                                            }
                                            onDraftChange={(v) =>
                                              setEditing((prev) =>
                                                prev
                                                  ? { ...prev, draft: v }
                                                  : prev
                                              )
                                            }
                                            onCommit={() => void commitRename()}
                                            onCancel={cancelRename}
                                            onStartRename={() =>
                                              startRename(
                                                "scene",
                                                leaf.id,
                                                chapterPath,
                                                leaf.title
                                              )
                                            }
                                            onAddSibling={() =>
                                              void createAndRename({
                                                kind: "scene",
                                                parentRelpath: chapterPath,
                                                afterId: leaf.id,
                                              })
                                            }
                                            onAddBreak={() =>
                                              void createAndRename({
                                                kind: "break",
                                                parentRelpath: chapterPath,
                                                afterId: leaf.id,
                                              })
                                            }
                                            onCombineWithNext={
                                              onCombineScenes &&
                                              leaves[leafIndex + 1]?.type ===
                                                "scene"
                                                ? () =>
                                                    void onCombineScenes(
                                                      leaf.id,
                                                      leaves[leafIndex + 1]!.id
                                                    )
                                                : undefined
                                            }
                                            onSplitAtCaret={
                                              onSplitScene &&
                                              selectedSceneId === leaf.id
                                                ? () =>
                                                    void onSplitScene(leaf.id)
                                                : undefined
                                            }
                                            onDelete={() =>
                                              void onDeleteNode({
                                                kind: "scene",
                                                id: leaf.id,
                                              })
                                            }
                                          />
                                        )
                                      )}
                                  </SortableContext>
                              )}
                            </div>
                          );
                        })}
                    </SortableContext>
                )}
              </div>
            );
          })}
          </DndContext>

          <div className="my-2 border-t border-ink-200" />

          {renderMatter(
            "front_matter",
            frontMatter,
            <Icon
              name="menu_book"
              className={tintIcon(
                "rq-tint-teal",
                selection?.kind === "matter" && selection.region === "front_matter"
              )}
            />
          )}
          {renderMatter(
            "back_matter",
            backMatter,
            <Icon
              name="bookmark"
              className={tintIcon(
                "rq-tint-orange",
                selection?.kind === "matter" && selection.region === "back_matter"
              )}
            />
          )}

          <div>
            <FolderHeader
              id="region:lore"
              label="Lore"
              icon={<Icon name="local_library" className={tintIcon("rq-tint-indigo")} />}
              open={isOpen("region:lore", false)}
              onToggle={() => toggle("region:lore")}
            />
            {isOpen("region:lore", false) &&
              LORE_FOLDERS.map(({ category, label }) => {
                const folderKey = `lore:${category}`;
                const cards = loreCards.filter((c) => c.category === category);
                const { name, tint } = LORE_CATEGORY_ICONS[category];
                const loreCatSelected =
                  selection?.kind === "lore_category" &&
                  selection.category === category;
                return (
                  <div key={category}>
                    <FolderHeader
                      id={folderKey}
                      label={label}
                      icon={<Icon name={name} className={tintIcon(tint, loreCatSelected)} />}
                      open={isOpen(folderKey, false)}
                      depth={1}
                      selected={loreCatSelected}
                      onToggle={() => toggle(folderKey)}
                      onSelect={() =>
                        setSelection({ kind: "lore_category", category })
                      }
                      menu={
                        !readOnly ? (
                          <ContextMenu.Item
                            className={menuItemClass()}
                            onSelect={() => void onCreateLore(category)}
                          >
                            Add {label.replace(/s$/, "")}
                          </ContextMenu.Item>
                        ) : null
                      }
                    />
                    {isOpen(folderKey, false) &&
                      cards.map((card) => (
                        <ContextMenu.Root key={card.id}>
                          <ContextMenu.Trigger asChild>
                            <div
                              role="button"
                              tabIndex={0}
                              className={cn(
                                "flex cursor-pointer items-center gap-1.5 rounded-md px-2 py-1 text-sm",
                                selectedLoreId === card.id ||
                                  isSelected("lore_card", card.id)
                                  ? "bg-ink-800 text-paper"
                                  : "text-ink-800 hover:bg-ink-100"
                              )}
                              style={{ paddingLeft: 8 + 2 * 14 }}
                              onClick={() => {
                                setSelection({
                                  kind: "lore_card",
                                  id: card.id,
                                  category,
                                });
                                onSelectLore(card.id);
                              }}
                            >
                              <Icon name="description" className="h-3.5 w-3.5 shrink-0 opacity-70" />
                              <span className="truncate">{card.name}</span>
                            </div>
                          </ContextMenu.Trigger>
                          <ContextMenu.Portal>
                            <ContextMenu.Content
                              className="z-50 min-w-[10rem] rounded-md border border-ink-200 bg-paper p-1 shadow-md"
                              onCloseAutoFocus={(e) => e.preventDefault()}
                            >
                              <ContextMenu.Item
                                disabled={readOnly}
                                className={menuItemClass()}
                                onSelect={() =>
                                  void onDeleteNode({
                                    kind: "lore",
                                    id: card.id,
                                  })
                                }
                              >
                                Delete
                              </ContextMenu.Item>
                            </ContextMenu.Content>
                          </ContextMenu.Portal>
                        </ContextMenu.Root>
                      ))}
                  </div>
                );
              })}
          </div>

          <div>
            <FolderHeader
              id="region:images"
              label="Images"
              icon={
                <Icon
                  name="image"
                  className={tintIcon(
                    "rq-tint-sky",
                    selection?.kind === "image"
                  )}
                />
              }
              open={isOpen("region:images", false)}
              onToggle={() => toggle("region:images")}
              menu={
                !readOnly && projectSlug ? (
                  <ContextMenu.Item
                    className={menuItemClass()}
                    onSelect={() => imageUploadRef.current?.click()}
                  >
                    Upload image
                  </ContextMenu.Item>
                ) : null
              }
            />
            {projectSlug && (
              <input
                ref={imageUploadRef}
                type="file"
                accept="image/*"
                className="hidden"
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  e.target.value = "";
                  if (!file || readOnly) return;
                  const hit = existingImageName(
                    file.name,
                    assetImages.map((img) => img.name)
                  );
                  if (hit) {
                    setPendingUpload(file);
                    setUploadCollision(hit);
                    return;
                  }
                  void uploadProjectImage(
                    projectSlug,
                    file,
                    readOptimizePref(true),
                    () => undefined
                  )
                    .then(() => onImagesChanged?.())
                    .catch(console.error);
                }}
              />
            )}
            {projectSlug && (
              <input
                ref={imageReplaceRef}
                type="file"
                accept="image/*"
                className="hidden"
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  e.target.value = "";
                  const target = replaceTargetRef.current;
                  replaceTargetRef.current = null;
                  if (!file || !target || readOnly) return;
                  if (!imageSuffixesCompatible(file.name, target.name)) {
                    window.alert(
                      `Choose a ${target.name.split(".").pop()} file to replace ${target.name}.`
                    );
                    return;
                  }
                  if (
                    !window.confirm(
                      `Replace ${target.name}? ${REPLACE_CONFIRM}`
                    )
                  ) {
                    return;
                  }
                  void replaceProjectImage(
                    projectSlug,
                    target.name,
                    file,
                    readOptimizePref(true),
                    () => undefined
                  )
                    .then(() => onImagesChanged?.())
                    .catch((err) =>
                      window.alert(String(err?.message || err))
                    );
                }}
              />
            )}
            {isOpen("region:images", false) && projectSlug && !readOnly && (
              <div className="px-2 py-1" style={{ paddingLeft: 8 + 1 * 14 }}>
                <ImageUploadControls
                  projectSlug={projectSlug}
                  compact
                  existingNames={assetImages.map((img) => img.name)}
                  onUploaded={() => onImagesChanged?.()}
                />
              </div>
            )}
            {isOpen("region:images", false) &&
              assetImages.map((img) => {
                const selected =
                  selection?.kind === "image" && selection.path === img.path;
                const row = (
                  <div
                    role="button"
                    tabIndex={0}
                    draggable={!readOnly}
                    className={cn(
                      "flex cursor-pointer items-center gap-1.5 rounded-md px-2 py-1 text-sm",
                      selected
                        ? "bg-ink-800 text-paper"
                        : "text-ink-800 hover:bg-ink-100"
                    )}
                    style={{ paddingLeft: 8 + 1 * 14 }}
                    onDragStart={(e) => {
                      if (readOnly) {
                        e.preventDefault();
                        return;
                      }
                      setImageDragData(e.dataTransfer, {
                        url: img.url,
                        name: img.name,
                        path: img.path,
                      });
                    }}
                    onClick={() => {
                      setSelection({ kind: "image", path: img.path });
                    }}
                    onDoubleClick={() => {
                      setSelection({ kind: "image", path: img.path });
                      setPreviewImage(img);
                    }}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") {
                        e.preventDefault();
                        setSelection({ kind: "image", path: img.path });
                        setPreviewImage(img);
                      } else if (e.key === " ") {
                        e.preventDefault();
                        setSelection({ kind: "image", path: img.path });
                      }
                    }}
                  >
                    <Icon name="image" className="h-3.5 w-3.5 shrink-0 opacity-70" />
                    <span className="truncate">{img.name}</span>
                  </div>
                );
                return (
                  <ContextMenu.Root key={img.path}>
                    <ContextMenu.Trigger asChild>{row}</ContextMenu.Trigger>
                    <ContextMenu.Portal>
                      <ContextMenu.Content
                        className="z-50 min-w-[10rem] rounded-md border border-ink-200 bg-paper p-1 shadow-md"
                        onCloseAutoFocus={(e) => e.preventDefault()}
                      >
                        <ContextMenu.Item
                          disabled={readOnly || !canInsertImage}
                          className={menuItemClass()}
                          onSelect={() => onInsertImage?.(img)}
                        >
                          Insert into scene
                        </ContextMenu.Item>
                        <ContextMenu.Item
                          className={menuItemClass()}
                          onSelect={() => {
                            setSelection({ kind: "image", path: img.path });
                            setPreviewImage(img);
                          }}
                        >
                          Preview…
                        </ContextMenu.Item>
                        {!readOnly && (
                          <ContextMenu.Item
                            className={menuItemClass()}
                            onSelect={() => {
                              replaceTargetRef.current = img;
                              imageReplaceRef.current?.click();
                            }}
                          >
                            Replace…
                          </ContextMenu.Item>
                        )}
                        {!readOnly && (
                          <ContextMenu.Item
                            className={menuItemClass()}
                            onSelect={() => {
                              void onDeleteImage?.(img).then(() => {
                                setPreviewImage((prev) =>
                                  prev?.path === img.path ? null : prev
                                );
                                setSelection((prev) =>
                                  prev?.kind === "image" &&
                                  prev.path === img.path
                                    ? null
                                    : prev
                                );
                              });
                            }}
                          >
                            Move to Trash
                          </ContextMenu.Item>
                        )}
                      </ContextMenu.Content>
                    </ContextMenu.Portal>
                  </ContextMenu.Root>
                );
              })}
            {isOpen("region:images", false) && assetImages.length === 0 && (
              <p
                className="px-2 py-1 text-xs text-ink-500"
                style={{ paddingLeft: 8 + 1 * 14 }}
              >
                No images yet
              </p>
            )}
          </div>

          <div>
            <FolderHeader
              id="region:rights"
              label="Rights & Permissions"
              icon={
                <Icon
                  name="document_bookmark"
                  className={tintIcon(
                    "rq-tint-orange",
                    selection?.kind === "rights"
                  )}
                />
              }
              open={isOpen("region:rights", false)}
              onToggle={() => toggle("region:rights")}
              menu={
                !readOnly && projectSlug ? (
                  <ContextMenu.Item
                    className={menuItemClass()}
                    onSelect={() => rightsUploadRef.current?.click()}
                  >
                    Add file…
                  </ContextMenu.Item>
                ) : null
              }
            />
            {projectSlug && (
              <input
                ref={rightsUploadRef}
                type="file"
                accept=".pdf,.png,.jpg,.jpeg,.webp,.gif,.heic,.txt,.md,.rtf,.doc,.docx,.odt,.eml,.msg,.zip,.html,.htm,.xhtml"
                className="hidden"
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  e.target.value = "";
                  if (!file || readOnly) return;
                  void api
                    .uploadRights(projectSlug, file)
                    .then((res) => {
                      ensureOpen("region:rights");
                      setSelection({ kind: "rights", name: res.file.name });
                      setRightsDialogFile(res.file);
                      onRightsChanged?.();
                    })
                    .catch((err) =>
                      window.alert(String(err?.message || err))
                    );
                }}
              />
            )}
            {isOpen("region:rights", false) && projectSlug && !readOnly && (
              <div className="px-2 py-1" style={{ paddingLeft: 8 + 1 * 14 }}>
                <button
                  type="button"
                  className="rounded-md border border-ink-200 px-2 py-1 text-xs text-ink-700 hover:bg-ink-100"
                  onClick={() => rightsUploadRef.current?.click()}
                >
                  Add file…
                </button>
                <p className="mt-1 text-xs text-ink-500">
                  HTML pages are stored as zip files.
                </p>
              </div>
            )}
            {isOpen("region:rights", false) &&
              projectSlug &&
              rightsFiles.map((file) => {
                const selected =
                  selection?.kind === "rights" && selection.name === file.name;
                const row = (
                  <div
                    role="button"
                    tabIndex={0}
                    title={file.note || undefined}
                    className={cn(
                      "flex cursor-pointer items-center gap-1.5 rounded-md px-2 py-1 text-sm",
                      selected
                        ? "bg-ink-800 text-paper"
                        : "text-ink-800 hover:bg-ink-100"
                    )}
                    style={{ paddingLeft: 8 + 1 * 14 }}
                    onClick={() => {
                      setSelection({ kind: "rights", name: file.name });
                    }}
                    onDoubleClick={() => {
                      setSelection({ kind: "rights", name: file.name });
                      setRightsDialogFile(file);
                    }}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") {
                        e.preventDefault();
                        setSelection({ kind: "rights", name: file.name });
                        setRightsDialogFile(file);
                      } else if (e.key === " ") {
                        e.preventDefault();
                        setSelection({ kind: "rights", name: file.name });
                      }
                    }}
                  >
                    <Icon
                      name="description"
                      className="h-3.5 w-3.5 shrink-0 opacity-70"
                    />
                    <span className="flex min-w-0 flex-col">
                      <span className="truncate">{file.name}</span>
                      {file.note && (
                        <span
                          className={cn(
                            "truncate text-xs",
                            selected ? "opacity-70" : "text-ink-500"
                          )}
                        >
                          {file.note}
                        </span>
                      )}
                    </span>
                  </div>
                );
                return (
                  <ContextMenu.Root key={file.path}>
                    <ContextMenu.Trigger asChild>{row}</ContextMenu.Trigger>
                    <ContextMenu.Portal>
                      <ContextMenu.Content
                        className="z-50 min-w-[10rem] rounded-md border border-ink-200 bg-paper p-1 shadow-md"
                        onCloseAutoFocus={(e) => e.preventDefault()}
                      >
                        <ContextMenu.Item
                          className={menuItemClass()}
                          onSelect={() => {
                            window.open(
                              api.rightsUrl(projectSlug, file.name),
                              "_blank",
                              "noopener,noreferrer"
                            );
                          }}
                        >
                          Open
                        </ContextMenu.Item>
                        <ContextMenu.Item
                          className={menuItemClass()}
                          onSelect={() => {
                            void downloadRightsFile(
                              api.rightsUrl(projectSlug, file.name, true),
                              file.name
                            ).catch((e: Error) => window.alert(e.message));
                          }}
                        >
                          Download
                        </ContextMenu.Item>
                        <ContextMenu.Item
                          className={menuItemClass()}
                          onSelect={() => {
                            setSelection({ kind: "rights", name: file.name });
                            setRightsDialogFile(file);
                          }}
                        >
                          {readOnly ? "Details…" : "Edit note…"}
                        </ContextMenu.Item>
                        {!readOnly && (
                          <ContextMenu.Item
                            className={menuItemClass()}
                            onSelect={() => {
                              void onDeleteRights?.(file).then(() => {
                                setRightsDialogFile((prev) =>
                                  prev?.name === file.name ? null : prev
                                );
                                setSelection((prev) =>
                                  prev?.kind === "rights" &&
                                  prev.name === file.name
                                    ? null
                                    : prev
                                );
                              });
                            }}
                          >
                            Move to Trash
                          </ContextMenu.Item>
                        )}
                      </ContextMenu.Content>
                    </ContextMenu.Portal>
                  </ContextMenu.Root>
                );
              })}
            {isOpen("region:rights", false) && rightsFiles.length === 0 && (
              <p
                className="px-2 py-1 text-xs text-ink-500"
                style={{ paddingLeft: 8 + 1 * 14 }}
              >
                No files yet
              </p>
            )}
          </div>

          <div>
            <FolderHeader
              id="region:trash"
              label="Trash"
              icon={
                <Icon
                  name="delete"
                  className={tintIcon(
                    "text-ink-500",
                    selection?.kind === "trash_root"
                  )}
                />
              }
              open={isOpen("region:trash", false)}
              selected={selection?.kind === "trash_root"}
              onToggle={() => toggle("region:trash")}
              onSelect={() => setSelection({ kind: "trash_root" })}
              menu={
                !readOnly ? (
                  <ContextMenu.Item
                    className={menuItemClass()}
                    onSelect={() => {
                      if (
                        window.confirm(
                          "Permanently delete all items in Trash? This cannot be undone."
                        )
                      ) {
                        void onEmptyTrash();
                      }
                    }}
                  >
                    Empty Trash…
                  </ContextMenu.Item>
                ) : null
              }
            />
            {isOpen("region:trash", false) &&
              trashGroups.map(([groupTitle, items]) => {
                const groupKey = `trash-group:${groupTitle}`;
                return (
                  <div key={groupTitle}>
                    <FolderHeader
                      id={groupKey}
                      label={groupTitle}
                      icon={<Icon name="folder" className={tintIcon("rq-tint-amber")} />}
                      open={isOpen(groupKey, true)}
                      depth={1}
                      onToggle={() => toggle(groupKey)}
                    />
                    {isOpen(groupKey, true) &&
                      items.map((item) => (
                        <ContextMenu.Root key={`${item.trash_type}:${item.id}`}>
                          <ContextMenu.Trigger asChild>
                            <div
                              role="button"
                              tabIndex={0}
                              className={cn(
                                "flex cursor-pointer items-center gap-1.5 rounded-md px-2 py-1 text-sm",
                                isSelected("trash_item", item.id)
                                  ? "bg-ink-800 text-paper"
                                  : "text-ink-800 hover:bg-ink-100"
                              )}
                              style={{ paddingLeft: 8 + 2 * 14 }}
                              onClick={() => {
                                setSelection({
                                  kind: "trash_item",
                                  id: item.id,
                                  trashType: item.trash_type,
                                });
                                if (
                                  item.trash_type === "scene" &&
                                  onSelectTrashScene
                                ) {
                                  onSelectTrashScene(item);
                                }
                              }}
                            >
                              {item.trash_type === "image" ? (
                                <Icon name="image" className="h-3.5 w-3.5 shrink-0 opacity-70" />
                              ) : item.trash_type === "rights" ? (
                                <Icon name="document_bookmark" className="h-3.5 w-3.5 shrink-0 opacity-70" />
                              ) : (
                                <Icon name="description" className="h-3.5 w-3.5 shrink-0 opacity-70" />
                              )}
                              <span className="truncate">
                                {trashItemLabel(item.title, item.deleted_at)}
                              </span>
                            </div>
                          </ContextMenu.Trigger>
                          <ContextMenu.Portal>
                            <ContextMenu.Content
                              className="z-50 min-w-[10rem] rounded-md border border-ink-200 bg-paper p-1 shadow-md"
                              onCloseAutoFocus={(e) => e.preventDefault()}
                            >
                              <ContextMenu.Item
                                disabled={readOnly}
                                className={menuItemClass()}
                                onSelect={() => void onRestoreTrash(item.id)}
                              >
                                Restore
                              </ContextMenu.Item>
                            </ContextMenu.Content>
                          </ContextMenu.Portal>
                        </ContextMenu.Root>
                      ))}
                  </div>
                );
              })}
          </div>
        </div>
      </ScrollArea>
      <ImagePreviewDialog
        image={previewImage}
        open={!!previewImage}
        onOpenChange={(o) => {
          if (!o) setPreviewImage(null);
        }}
        readOnly={readOnly}
        canInsert={canInsertImage}
        onInsert={() => {
          if (previewImage) onInsertImage?.(previewImage);
        }}
        onReplace={() => {
          if (!previewImage || readOnly) return;
          replaceTargetRef.current = previewImage;
          imageReplaceRef.current?.click();
        }}
        onTrash={() => {
          if (previewImage && onDeleteImage) {
            const img = previewImage;
            void onDeleteImage(img).then(() => {
              setSelection((prev) =>
                prev?.kind === "image" && prev.path === img.path ? null : prev
              );
            });
          }
        }}
      />
      {projectSlug && (
        <RightsFileDialog
          file={rightsDialogFile}
          projectSlug={projectSlug}
          open={!!rightsDialogFile}
          onOpenChange={(o) => {
            if (!o) setRightsDialogFile(null);
          }}
          readOnly={readOnly}
          onSaved={(file) => {
            setRightsDialogFile(file);
            onRightsChanged?.();
          }}
          onTrash={() => {
            if (rightsDialogFile && onDeleteRights) {
              const file = rightsDialogFile;
              void onDeleteRights(file).then(() => {
                setSelection((prev) =>
                  prev?.kind === "rights" && prev.name === file.name
                    ? null
                    : prev
                );
              });
            }
          }}
        />
      )}
      <ImageNameCollisionDialog
        open={Boolean(uploadCollision && pendingUpload)}
        name={uploadCollision || ""}
        onReplace={() => {
          const file = pendingUpload;
          const name = uploadCollision;
          setPendingUpload(null);
          setUploadCollision(null);
          if (!file || !name || !projectSlug || readOnly) return;
          if (!imageSuffixesCompatible(file.name, name)) {
            window.alert(
              `Choose a ${name.split(".").pop()} file to replace ${name}.`
            );
            return;
          }
          void replaceProjectImage(
            projectSlug,
            name,
            file,
            readOptimizePref(true),
            () => undefined
          )
            .then(() => onImagesChanged?.())
            .catch((err) => window.alert(String(err?.message || err)));
        }}
        onKeepBoth={() => {
          const file = pendingUpload;
          setPendingUpload(null);
          setUploadCollision(null);
          if (!file || !projectSlug || readOnly) return;
          void uploadProjectImage(
            projectSlug,
            file,
            readOptimizePref(true),
            () => undefined
          )
            .then(() => onImagesChanged?.())
            .catch(console.error);
        }}
        onCancel={() => {
          setPendingUpload(null);
          setUploadCollision(null);
        }}
      />
      {onOpenSettings && (
        <div className="flex shrink-0 items-center border-t border-ink-200 px-2 py-1.5">
          <button
            type="button"
            title="Project settings…"
            onClick={onOpenSettings}
            className="rounded p-1.5 text-ink-600 hover:bg-ink-100 hover:text-ink-900"
          >
            <Icon name="settings" className="h-4 w-4" />
          </button>
        </div>
      )}
      {projectSlug && (
        <AssetPicker
          open={!!headerPickerPath}
          onOpenChange={(o) => {
            if (!o) setHeaderPickerPath(null);
          }}
          projectSlug={projectSlug}
          onSelect={(img) => {
            if (headerPickerPath && onSetChapterHeaderImage) {
              void onSetChapterHeaderImage(headerPickerPath, img.path);
            }
            setHeaderPickerPath(null);
          }}
        />
      )}
    </div>
  );
}
