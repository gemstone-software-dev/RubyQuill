import {
  forwardRef,
  useEffect,
  useImperativeHandle,
  useMemo,
  useRef,
  useState,
  type CSSProperties,
} from "react";
import { EditorContent, useEditor, type Editor } from "@tiptap/react";
import { BubbleMenu } from "@tiptap/react/menus";
import StarterKit from "@tiptap/starter-kit";
import { Code } from "@tiptap/extension-code";
import Typography from "@tiptap/extension-typography";
import Underline from "@tiptap/extension-underline";
import TextAlign from "@tiptap/extension-text-align";
import {
  Table,
  TableRow,
  TableCell,
  TableHeader,
} from "@tiptap/extension-table";
import { Placeholder } from "@tiptap/extensions";
import type {
  CustomStyles,
  LoreCard,
  ProjectFont,
  TypographyPreferences,
} from "@/api/types";
import { encodeSlug } from "@/api/client";
import { projectFontFaceCss } from "@/fonts/core";
import {
  migrateLegacyFootnotesHtml,
  type FootnoteMarkerStyle,
} from "@/lib/footnotes";
import { SceneBreak } from "./extensions/sceneBreak";
import { SceneDivider, sceneIdAtPos } from "./extensions/sceneDivider";
import { footnoteExtensions } from "./extensions/footnote";
import { AnnotationHighlight } from "./extensions/annotationHighlight";
import {
  LoreHighlight,
  refreshLoreHighlight,
} from "./extensions/loreHighlight";
import {
  SpellcheckHighlight,
  refreshSpellcheckHighlight,
} from "./extensions/spellcheckHighlight";
import { loadSceneAnnotations } from "@/lib/annotations";
import {
  reattachAnnotations,
  setAnnotationHighlights,
  getAnnotationHighlights,
} from "./extensions/annotationHighlight";
import {
  RevisionDiff,
  setRevisionDiff,
  clearRevisionDiff,
} from "./extensions/revisionDiff";
import {
  DOMParser as PMDOMParser,
  DOMSerializer,
} from "@tiptap/pm/model";
import { diffDocuments } from "@/lib/revisionDiff";
import { ParagraphStyle } from "./extensions/paragraphStyle";
import { CharacterStyle } from "./extensions/characterStyle";
import { FontColor } from "./extensions/fontColor";
import { ListStyle } from "./extensions/listStyle";
import {
  Figure,
  figureSelection,
  resolveEditorFigureSrc,
  type FigureAttrs,
} from "./extensions/figure";
import { FigurePropertiesDialog } from "./FigurePropertiesDialog";
import { imageDisplayUrl, imageNameFromRef, useImageDisplayMtimes } from "@/lib/imageDisplay";
import { TemplateVar } from "./extensions/templateVar";
import { CrossRef } from "./extensions/crossRef";
import { RqAnchor } from "./extensions/anchorMark";
import { XrefDialog } from "./XrefDialog";
import { LinkDialog } from "./LinkDialog";
import { isValidFootnoteId } from "@/lib/footnotes";
import {
  applyManuscriptLink,
  canOpenManuscriptLinkDialog,
  isAllowedManuscriptHref,
  isManuscriptLinkActive,
  manuscriptLinkHrefAt,
  openManuscriptHref,
  readManuscriptLinkDraft,
  unlinkManuscriptLink,
  type ManuscriptLinkDraft,
} from "@/lib/manuscriptLinks";
import { CustomSubstitutions } from "./extensions/customSubstitutions";
import { SmartApostrophe } from "./extensions/smartApostrophe";
import { AltX } from "./extensions/altX";
import { FontColorPicker } from "./FontColorPicker";
import {
  normalizeFontColor,
  type FontColorValue,
} from "@/lib/fontColors";
import { EditorContextMenu } from "./EditorContextMenu";
import { CommentHoverOverlay } from "./CommentHoverOverlay";
import { LoreHoverOverlay } from "./LoreHoverOverlay";
import { EditorToolbar, type ProjectTabActions } from "./EditorToolbar";
import { AssetPicker } from "./AssetPicker";
import {
  buildCustomFontColorCss,
  buildStylesheet,
  collectCustomFontColors,
} from "./styleCss";
import { replayWalSteps } from "@/lib/walReplay";
import { readImageDragData } from "@/lib/binderImageDnD";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import {
  resolveTypography,
  TYPOGRAPHY_BUILTIN_KEYS,
} from "@/lib/typographyPrefs";

export type SceneSplitPayload = {
  beforeHtml: string;
  afterHtml: string;
  cutPos: number;
};

export type SceneEditorHandle = {
  /** Insert a project image as a figure at the caret (or optional doc pos). */
  insertImage: (
    image: { url: string; name: string },
    opts?: { pos?: number }
  ) => boolean;
  /** Split the open doc at the caret; null if either half would be empty. */
  getSplitPayload: () => SceneSplitPayload | null;
  /** True when TipTap history can undo. */
  canUndo: () => boolean;
  /** True when TipTap history can redo. */
  canRedo: () => boolean;
  /** Clear TipTap undo/redo stacks after a structural op. */
  clearHistory: () => void;
  getHTML: () => string;
  insertSceneDivider: (kind?: "normal" | "major") => boolean;
  insertPageBreak: () => boolean;
  toggleDividerKind: () => boolean;
  getActiveSceneId: (firstSceneId: string) => string;
  getLiveAnnotations: () => import("./extensions/annotationHighlight").AnnotationHighlightItem[];
};

type Props = {
  html: string;
  /** Increments only when the parent intentionally replaces document HTML. */
  htmlEpoch?: number;
  editable: boolean;
  loreCards?: LoreCard[];
  projectSlug?: string;
  sceneId?: string;
  customStyles?: CustomStyles;
  projectFonts?: ProjectFont[];
  emojiFontColor?: string;
  emojiFontMono?: string;
  /** Project-relative assets/images path, or null for stock triple-quill. */
  majorBreakOrnament?: string | null;
  projectTypography?: TypographyPreferences;
  userTypography?: TypographyPreferences;
  footnoteMarkerStyle?: FootnoteMarkerStyle;
  recoverySteps?: unknown[];
  fileActions?: ProjectTabActions;
  onManageStyles?: () => void;
  onHtmlChange: (html: string) => void;
  onRecoveryApplied?: () => void;
  onSteps: (steps: unknown[]) => void;
  onSave: (opts?: { gitCommit?: boolean }) => void;
  onLoreCreated?: () => void;
  /** When set, paint revision compare decorations vs this older body HTML. */
  compareBaseHtml?: string | null;
  /** Scroll the named anchor into view after the scene loads. */
  scrollToAnchor?: string | null;
  onCompareChangeCount?: (n: number) => void;
  chapterMode?: boolean;
  chapterAnnotations?: import("@/api/types").Annotation[];
  onInsertSceneBreak?: () => void;
  onInsertMajorBreak?: () => void;
  onInsertPageBreak?: () => void;
  onCaretSceneChange?: (sceneId: string) => void;
  firstChapterSceneId?: string;
  scrollToChapterSceneId?: string | null;
};

function insertAnchor(editor: Editor | null) {
  if (!editor) return;
  const slug = window.prompt("Anchor name (letters, numbers, _ or -)", "");
  if (slug == null) return;
  const cleaned = slug.trim();
  if (!isValidFootnoteId(cleaned)) {
    window.alert("Use letters, numbers, _ or -.");
    return;
  }
  const ok = editor.chain().focus().insertAnchor(cleaned).run();
  if (!ok) {
    window.alert("That anchor name is already used in this project.");
  }
}

export const SceneEditor = forwardRef<SceneEditorHandle, Props>(function SceneEditor(
  {
    html,
    htmlEpoch = 0,
    editable,
    loreCards = [],
    projectSlug,
    sceneId,
    customStyles,
    projectFonts = [],
    emojiFontColor,
    emojiFontMono,
    majorBreakOrnament = null,
    projectTypography,
    userTypography,
    footnoteMarkerStyle = "ordinal",
    recoverySteps = [],
    fileActions,
    onManageStyles,
    onHtmlChange,
    onRecoveryApplied,
    onSteps,
    onSave,
    onLoreCreated,
    compareBaseHtml = null,
    onCompareChangeCount,
    scrollToAnchor = null,
    chapterMode = false,
    chapterAnnotations,
    onInsertSceneBreak,
    onInsertMajorBreak,
    onInsertPageBreak,
    onCaretSceneChange,
    firstChapterSceneId,
    scrollToChapterSceneId = null,
  },
  ref
) {
  const applyingExternal = useRef(false);
  const [xrefOpen, setXrefOpen] = useState(false);
  const [linkOpen, setLinkOpen] = useState(false);
  const [linkDraft, setLinkDraft] = useState<ManuscriptLinkDraft>({
    href: "",
    text: "",
    editing: false,
  });
  const openLinkDialogRef = useRef<() => void>(() => {});
  const initialHtml = migrateLegacyFootnotesHtml(html || "<p></p>");
  const lastHtml = useRef(initialHtml);
  const appliedHtmlEpoch = useRef<number | null>(null);
  const pendingRecovery = useRef<unknown[]>(recoverySteps);
  const [pickerOpen, setPickerOpen] = useState(false);
  const [figureEdit, setFigureEdit] = useState<{
    pos: number;
    attrs: FigureAttrs;
  } | null>(null);
  const figureEditRef = useRef<(pos: number) => void>(() => {});
  const [styles, setStyles] = useState<CustomStyles | undefined>(customStyles);
  const [fonts, setFonts] = useState<ProjectFont[]>(projectFonts);
  const [docVersion, setDocVersion] = useState(0);
  const appliedChapterScroll = useRef<string | null>(null);
  const imageMtimes = useImageDisplayMtimes();

  useEffect(() => {
    pendingRecovery.current = recoverySteps;
  }, [recoverySteps]);

  useEffect(() => {
    setStyles(customStyles);
  }, [customStyles]);

  useEffect(() => {
    setFonts(projectFonts);
  }, [projectFonts]);

  const effectiveTypography = useMemo(
    () => resolveTypography(userTypography, projectTypography),
    [userTypography, projectTypography]
  );

  const typographyOptions = useMemo(() => {
    const opts: Record<string, false> = {};
    for (const key of TYPOGRAPHY_BUILTIN_KEYS) {
      if (!effectiveTypography.builtin[key]) opts[key] = false;
    }
    return opts;
  }, [effectiveTypography]);

  const editor = useEditor({
    extensions: [
      StarterKit.configure({
        document: false,
        heading: { levels: [1, 2, 3] },
        code: false,
        link: {
          openOnClick: false,
          defaultProtocol: "https",
          protocols: [
            { scheme: "tel", optionalSlashes: true },
            { scheme: "sms", optionalSlashes: true },
          ],
          HTMLAttributes: {
            target: null,
            rel: null,
          },
          isAllowedUri: (url) => isAllowedManuscriptHref(url),
        },
      }),
      Code.extend({
        // Default Code excludes every mark, which stripped Code character style.
        excludes: "code",
        parseHTML() {
          return [
            {
              tag: "code",
              getAttrs: (element) =>
                element.parentElement?.tagName.toLowerCase() === "pre"
                  ? false
                  : {},
            },
          ];
        },
      }),
      ...footnoteExtensions(footnoteMarkerStyle),
      Typography.configure(typographyOptions),
      SmartApostrophe.configure({
        enabled:
          effectiveTypography.builtin.openSingleQuote &&
          effectiveTypography.builtin.closeSingleQuote,
      }),
      CustomSubstitutions.configure({ rules: effectiveTypography.custom }),
      AltX,
      Underline,
      TextAlign.configure({
        types: ["heading", "paragraph", "blockquote"],
      }),
      Table.configure({ resizable: true }),
      TableRow,
      TableHeader,
      TableCell,
      Placeholder.configure({
        placeholder: "Begin the scene…",
      }),
      SceneBreak,
      ...(chapterMode ? [SceneDivider] : []),
      AnnotationHighlight,
      LoreHighlight,
      SpellcheckHighlight.configure({ projectSlug: projectSlug || "" }),
      RevisionDiff,
      ParagraphStyle,
      CharacterStyle,
      FontColor,
      ListStyle,
      Figure.configure({
        projectSlug: projectSlug || "",
        onRequestEdit: (pos) => figureEditRef.current(pos),
      }),
      TemplateVar,
      CrossRef,
      RqAnchor,
    ],
    content: initialHtml,
    editable,
    editorProps: {
      attributes: {
        class: cn(
          "prose-editor min-h-[60vh] max-w-none px-8 py-6 outline-none",
          "font-prose text-[1.125rem] leading-[1.75]",
          "bg-[var(--rq-page-bg)] text-[var(--rq-page-fg)]"
        ),
        // Browser spellcheck ignores lore/project dictionaries; RubyQuill
        // spellcheck is handled via the context menu + backend API.
        spellcheck: "false",
      },
      handleDrop: (view, event, _slice, moved) => {
        // Internal node moves (figures/footnotes) keep default behavior.
        if (moved || !editable) return false;
        const dt = event.dataTransfer;
        if (!dt) return false;
        const payload = readImageDragData(dt);
        if (!payload) return false;
        const coords = view.posAtCoords({
          left: event.clientX,
          top: event.clientY,
        });
        const pos = coords?.pos ?? view.state.selection.from;
        const type = view.state.schema.nodes.figure;
        if (!type) return false;
        const node = type.create({
          src: payload.url,
          alt: payload.name,
          caption: "",
          align: "center",
          width: "90%",
        });
        view.dispatch(view.state.tr.insert(pos, node));
        return true;
      },
      handleClick: (view, pos, event) => {
        if (!(event.ctrlKey || event.metaKey) || event.button !== 0) {
          return false;
        }
        const href = manuscriptLinkHrefAt(view.state, pos);
        if (!href) return false;
        openManuscriptHref(href);
        return true;
      },
      handleDOMEvents: {
        // Do not preventDefault: Radix ContextMenu skips open when
        // defaultPrevented is already true (composeEventHandlers).
        // Radix preventDefaults itself when opening.
        contextmenu: () => false,
      },
    },
    onTransaction: ({ editor: ed, transaction }) => {
      if (!transaction.docChanged) return;
      setDocVersion((v) => v + 1);
      if (applyingExternal.current) return;
      const steps = transaction.steps.map((s) => s.toJSON());
      if (steps.length) onSteps(steps);
      const next = ed.getHTML();
      lastHtml.current = next;
      onHtmlChange(next);
    },
  });

  useImperativeHandle(
    ref,
    () => ({
      insertImage: (image, opts) => {
        if (!editor || !editable) return false;
        const attrs = {
          src: image.url,
          alt: image.name,
          caption: "",
          align: "center" as const,
          width: "90%",
        };
        if (opts?.pos != null) {
          return editor
            .chain()
            .focus()
            .insertContentAt(opts.pos, { type: "figure", attrs })
            .run();
        }
        return editor.chain().focus().insertFigure(attrs).run();
      },
      getSplitPayload: () => {
        if (!editor) return null;
        const cutPos = editor.state.selection.from;
        const doc = editor.state.doc;
        if (cutPos <= 1 || cutPos >= doc.content.size) return null;
        const beforeNode = doc.cut(0, cutPos);
        const afterNode = doc.cut(cutPos, doc.content.size);
        if (beforeNode.content.size < 2 || afterNode.content.size < 2) {
          return null;
        }
        const serializer = DOMSerializer.fromSchema(editor.schema);
        const toHtml = (node: typeof beforeNode) => {
          const el = document.createElement("div");
          el.appendChild(serializer.serializeFragment(node.content));
          return el.innerHTML.trim();
        };
        const beforeHtml = toHtml(beforeNode);
        const afterHtml = toHtml(afterNode);
        if (!beforeHtml || !afterHtml) return null;
        return { beforeHtml, afterHtml, cutPos };
      },
      canUndo: () => Boolean(editor?.can().undo()),
      canRedo: () => Boolean(editor?.can().redo()),
      clearHistory: () => {
        // Scene switches remount the editor (fresh history). No-op when staying put.
      },
      getHTML: () => editor?.getHTML() ?? "",
      insertSceneDivider: (kind = "normal") =>
        Boolean(
          editor
            ?.chain()
            .focus()
            .insertSceneDivider({ breakKind: kind })
            .run()
        ),
      insertPageBreak: () =>
        Boolean(editor?.chain().focus().insertSceneBreak("page").run()),
      toggleDividerKind: () =>
        Boolean(editor?.chain().focus().toggleSceneDividerKind().run()),
      getActiveSceneId: (firstSceneId: string) => {
        if (!editor) return firstSceneId;
        return sceneIdAtPos(editor, editor.state.selection.from, firstSceneId);
      },
      getLiveAnnotations: () => getAnnotationHighlights(editor!),
    }),
    [editor, editable]
  );

  useEffect(() => {
    if (!editor) return;
    editor.setEditable(editable);
  }, [editor, editable]);

  useEffect(() => {
    if (!editor || !scrollToAnchor) return;
    const escaped =
      typeof CSS !== "undefined" && CSS.escape
        ? CSS.escape(scrollToAnchor)
        : scrollToAnchor.replace(/"/g, "");
    const el = editor.view.dom.querySelector(
      `[data-rq-anchor="${escaped}"]`
    );
    el?.scrollIntoView({ block: "center" });
  }, [editor, scrollToAnchor, html]);

  useEffect(() => {
    if (!editor) return;
    editor.commands.setFootnoteMarkerStyle(footnoteMarkerStyle);
  }, [editor, footnoteMarkerStyle]);

  // Persist migrated HTML once after mount if legacy footnotes were rewritten.
  useEffect(() => {
    if (!editor) return;
    if (initialHtml !== (html || "<p></p>")) {
      const next = editor.getHTML();
      lastHtml.current = next;
      onHtmlChange(next);
    }
    // intentionally once on mount for this scene key
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [editor]);

  useEffect(() => {
    if (!editor) return;
    const hasRecovery = (pendingRecovery.current?.length ?? 0) > 0;
    const incoming = migrateLegacyFootnotesHtml(html || "<p></p>");
    const epochChanged =
      appliedHtmlEpoch.current === null ||
      appliedHtmlEpoch.current !== htmlEpoch;
    if (!hasRecovery && !epochChanged) return;
    appliedHtmlEpoch.current = htmlEpoch;
    if (incoming === lastHtml.current && !hasRecovery) return;
    applyingExternal.current = true;
    editor
      .chain()
      .setMeta("addToHistory", false)
      .setContent(incoming, { emitUpdate: false })
      .run();
    if (hasRecovery) {
      const steps = pendingRecovery.current;
      pendingRecovery.current = [];
      replayWalSteps(editor, steps);
      const next = editor.getHTML();
      lastHtml.current = next;
      onHtmlChange(next);
      onRecoveryApplied?.();
    } else {
      lastHtml.current = incoming;
      if (incoming !== (html || "<p></p>")) onHtmlChange(incoming);
    }
    applyingExternal.current = false;
  }, [editor, html, htmlEpoch, onHtmlChange, onRecoveryApplied]);

  useEffect(() => {
    if (!editor) return;
    refreshLoreHighlight(editor, loreCards);
    refreshSpellcheckHighlight(editor, projectSlug || "");
  }, [editor, loreCards, projectSlug]);

  useEffect(() => {
    if (!editor) return;
    if (chapterMode && chapterAnnotations) {
      const items = reattachAnnotations(editor.state.doc, chapterAnnotations);
      setAnnotationHighlights(editor, items);
      return;
    }
    if (!projectSlug || !sceneId) return;
    void loadSceneAnnotations(editor, projectSlug, sceneId).catch(
      console.error
    );
  }, [editor, projectSlug, sceneId, chapterMode, chapterAnnotations]);

  useEffect(() => {
    if (!editor || !chapterMode || !firstChapterSceneId) return;
    const emit = () => {
      onCaretSceneChange?.(
        sceneIdAtPos(editor, editor.state.selection.from, firstChapterSceneId)
      );
    };
    editor.on("selectionUpdate", emit);
    emit();
    return () => {
      editor.off("selectionUpdate", emit);
    };
  }, [editor, chapterMode, firstChapterSceneId, onCaretSceneChange]);

  useEffect(() => {
    if (!chapterMode) {
      appliedChapterScroll.current = null;
      return;
    }
    if (!editor || !scrollToChapterSceneId) return;
    if (appliedChapterScroll.current === scrollToChapterSceneId) return;
    appliedChapterScroll.current = scrollToChapterSceneId;
    if (scrollToChapterSceneId === firstChapterSceneId) {
      editor.view.dom.scrollIntoView({ block: "start" });
      editor.commands.focus();
      return;
    }
    const el = editor.view.dom.querySelector(
      `[data-rq-next-scene="${CSS.escape(scrollToChapterSceneId)}"]`
    );
    el?.scrollIntoView({ block: "center" });
  }, [editor, chapterMode, firstChapterSceneId, scrollToChapterSceneId]);

  useEffect(() => {
    if (!editor) return;
    if (!compareBaseHtml) {
      clearRevisionDiff(editor);
      onCompareChangeCount?.(0);
      return;
    }
    const wrap = document.createElement("div");
    wrap.innerHTML = migrateLegacyFootnotesHtml(compareBaseHtml || "<p></p>");
    const baseDoc = PMDOMParser.fromSchema(editor.schema).parse(wrap);
    const changes = diffDocuments(baseDoc, editor.state.doc);
    setRevisionDiff(editor, changes, true);
    onCompareChangeCount?.(changes.length);
  }, [
    editor,
    compareBaseHtml,
    html,
    docVersion,
    onCompareChangeCount,
  ]);

  const openLinkDialog = () => {
    if (!editor || !editable) return;
    if (!canOpenManuscriptLinkDialog(editor)) return;
    setLinkDraft(readManuscriptLinkDraft(editor));
    setLinkOpen(true);
  };
  openLinkDialogRef.current = openLinkDialog;

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "s") {
        e.preventDefault();
        if (editable) onSave({ gitCommit: true });
      }
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        if (!editable || !editor) return;
        const dom = editor.view.dom;
        const focused =
          editor.isFocused ||
          document.activeElement === dom ||
          dom.contains(document.activeElement);
        if (!focused) return;
        e.preventDefault();
        openLinkDialogRef.current();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [editable, onSave, editor]);

  const styleCss = useMemo(
    () =>
      buildStylesheet(styles, {
        emojiFontColor,
        emojiFontMono,
      }),
    [styles, emojiFontColor, emojiFontMono]
  );
  const customColorCss = useMemo(() => {
    if (!editor) return "";
    return buildCustomFontColorCss(collectCustomFontColors(editor));
    // Recompute when marks change (docVersion) or editor mounts.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [editor, docVersion]);
  const projectFontCss = useMemo(() => {
    if (!projectSlug || !fonts.length) return "";
    return projectFontFaceCss(encodeSlug(projectSlug), fonts);
  }, [projectSlug, fonts]);

  figureEditRef.current = (pos: number) => {
    if (!editor) return;
    const node = editor.state.doc.nodeAt(pos);
    if (!node || node.type.name !== "figure") return;
    editor.commands.setNodeSelection(pos);
    setFigureEdit({ pos, attrs: node.attrs as FigureAttrs });
  };

  if (!editor) return null;

  return (
    <EditorContextMenu
      editor={editor}
      editable={editable}
      projectSlug={projectSlug}
      sceneId={sceneId}
      onLoreCreated={onLoreCreated}
      onInsertImage={() => setPickerOpen(true)}
      onImageProperties={() => {
        const selected = figureSelection(editor);
        if (selected) setFigureEdit(selected);
      }}
      onInsertCrossRef={() => setXrefOpen(true)}
      onInsertAnchor={() => insertAnchor(editor)}
      onInsertLink={openLinkDialog}
      onUnlink={() => {
        unlinkManuscriptLink(editor);
      }}
      onInsertSceneBreak={onInsertSceneBreak}
      onInsertMajorBreak={onInsertMajorBreak}
      onInsertPageBreak={onInsertPageBreak}
    >
      <div className="flex h-full flex-col bg-paper">
        <style>{styleCss}</style>
        {customColorCss ? <style>{customColorCss}</style> : null}
        {projectFontCss ? <style>{projectFontCss}</style> : null}
        {projectSlug && (
          <EditorToolbar
            editor={editor}
            editable={editable}
            styles={styles}
            fileActions={fileActions}
            projectSlug={projectSlug}
            sceneId={sceneId}
            onManageStyles={() => onManageStyles?.()}
            onInsertImage={() => setPickerOpen(true)}
            onInsertCrossRef={() => setXrefOpen(true)}
            onInsertAnchor={() => insertAnchor(editor)}
            onInsertLink={openLinkDialog}
            onInsertSceneBreak={onInsertSceneBreak}
            onInsertMajorBreak={onInsertMajorBreak}
            onInsertPageBreak={onInsertPageBreak}
          />
        )}
        <div
          className="relative min-h-0 flex-1 overflow-y-auto bg-[var(--rq-page-bg)]"
          style={
            majorBreakOrnament && projectSlug
              ? ({
                  ["--rq-major-break-ornament" as string]: `url("${imageDisplayUrl(
                    `/api/projects/${encodeSlug(projectSlug)}/assets/images/${encodeURIComponent(
                      majorBreakOrnament.split("/").pop() || ""
                    )}`,
                    imageMtimes[imageNameFromRef(majorBreakOrnament)],
                    imageNameFromRef(majorBreakOrnament)
                  )}")`,
                } as CSSProperties)
              : undefined
          }
        >
          {editor && (
            <BubbleMenu
              editor={editor}
              options={{ placement: "top" }}
              className="flex gap-0.5 rounded-md border border-ink-200 bg-paper p-0.5 shadow-md"
            >
              <Button
                size="sm"
                variant="ghost"
                className="h-7 px-2 text-xs"
                onClick={() => editor.chain().focus().toggleBold().run()}
              >
                B
              </Button>
              <Button
                size="sm"
                variant="ghost"
                className="h-7 px-2 text-xs italic"
                onClick={() => editor.chain().focus().toggleItalic().run()}
              >
                I
              </Button>
              <Button
                size="sm"
                variant="ghost"
                className="h-7 px-2 text-xs underline"
                onClick={() => editor.chain().focus().toggleUnderline().run()}
              >
                U
              </Button>
              <Button
                size="sm"
                variant="ghost"
                className="h-7 px-2 text-xs line-through"
                onClick={() => editor.chain().focus().toggleStrike().run()}
              >
                S
              </Button>
              <Button
                size="sm"
                variant="ghost"
                className="h-7 px-2 text-xs"
                title={
                  isManuscriptLinkActive(editor) ? "Edit link" : "Insert link"
                }
                onMouseDown={(e) => e.preventDefault()}
                onClick={openLinkDialog}
              >
                Link
              </Button>
              <FontColorPicker
                value={
                  (normalizeFontColor(
                    editor.getAttributes("fontColor").value
                  ) as FontColorValue | null) ?? null
                }
                onChange={(v) => {
                  if (v) editor.chain().focus().setFontColor(v).run();
                  else editor.chain().focus().unsetFontColor().run();
                }}
              />
              <Button
                size="sm"
                variant="ghost"
                className="h-7 px-2 text-xs"
                onClick={() =>
                  editor
                    .chain()
                    .focus()
                    .unsetFontColor()
                    .unsetAllMarks()
                    .run()
                }
              >
                Clear
              </Button>
            </BubbleMenu>
          )}
          <EditorContent editor={editor} />
          <LoreHoverOverlay editor={editor} cards={loreCards} />
          <CommentHoverOverlay editor={editor} />
        </div>
        {projectSlug && (
          <AssetPicker
            open={pickerOpen}
            onOpenChange={setPickerOpen}
            projectSlug={projectSlug}
            onSelect={(img) => {
              const src = img.url;
              editor
                .chain()
                .focus()
                .insertFigure({
                  src,
                  alt: img.name,
                  caption: "",
                  align: "center",
                  width: "90%",
                })
                .run();
            }}
          />
        )}
      </div>
      <XrefDialog
        open={xrefOpen}
        onOpenChange={setXrefOpen}
        onInsert={(attrs) => {
          editor.chain().focus().insertCrossRef(attrs).run();
        }}
      />
      <LinkDialog
        open={linkOpen}
        onOpenChange={setLinkOpen}
        href={linkDraft.href}
        text={linkDraft.text}
        editing={linkDraft.editing}
        readOnly={!editable}
        onApply={(href, text) => applyManuscriptLink(editor, href, text)}
        onUnlink={() => {
          unlinkManuscriptLink(editor);
        }}
      />
      <FigurePropertiesDialog
        open={figureEdit != null}
        onOpenChange={(open) => {
          if (!open) setFigureEdit(null);
        }}
        attrs={figureEdit?.attrs ?? null}
        previewSrc={
          figureEdit
            ? imageDisplayUrl(
                resolveEditorFigureSrc(figureEdit.attrs.src, projectSlug || ""),
                imageMtimes[imageNameFromRef(figureEdit.attrs.src)],
                imageNameFromRef(figureEdit.attrs.src)
              )
            : ""
        }
        readOnly={!editable}
        onApply={(next) => {
          if (!figureEdit) return;
          editor
            .chain()
            .focus()
            .updateFigureAt(figureEdit.pos, next)
            .run();
        }}
      />
    </EditorContextMenu>
  );
});
