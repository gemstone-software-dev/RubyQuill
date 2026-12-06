import { Extension, Node, mergeAttributes } from "@tiptap/core";
import { Plugin, PluginKey, TextSelection } from "@tiptap/pm/state";
import type { Node as PMNode } from "@tiptap/pm/model";
import {
  NodeViewContent,
  NodeViewWrapper,
  ReactNodeViewRenderer,
  type NodeViewProps,
} from "@tiptap/react";
import { useEffect, useState, type MouseEvent as ReactMouseEvent } from "react";
import {
  isValidFootnoteId,
  markerLabel,
  nextIntegerFootnoteId,
  type FootnoteMarkerStyle,
} from "@/lib/footnotes";
import { cn } from "@/lib/utils";

declare module "@tiptap/core" {
  interface Commands<ReturnType> {
    footnote: {
      insertFootnote: (id?: string) => ReturnType;
      renameFootnote: (oldId: string, newId: string) => ReturnType;
      focusFootnote: (id: string) => ReturnType;
      focusFootnoteRef: (id: string) => ReturnType;
      deleteFootnote: (id: string) => ReturnType;
      setFootnoteMarkerStyle: (style: FootnoteMarkerStyle) => ReturnType;
      setFootnotesCollapsed: (collapsed: boolean) => ReturnType;
    };
  }

  interface Storage {
    footnote: {
      markerStyle: FootnoteMarkerStyle;
      collapsed: boolean;
    };
  }
}

const housekeepingKey = new PluginKey("rqFootnoteHousekeeping");

type FootnoteStorage = {
  markerStyle: FootnoteMarkerStyle;
  collapsed: boolean;
};

function collectRefIds(doc: PMNode): string[] {
  const ids: string[] = [];
  doc.descendants((node) => {
    if (node.type.name === "footnoteRef" && node.attrs.id) {
      ids.push(node.attrs.id as string);
    }
  });
  return ids;
}

function uniqueIdsInOrder(ids: string[]): string[] {
  const seen = new Set<string>();
  const out: string[] = [];
  for (const id of ids) {
    if (!seen.has(id)) {
      seen.add(id);
      out.push(id);
    }
  }
  return out;
}

function findFootnotesPos(doc: PMNode): number | null {
  let found: number | null = null;
  doc.forEach((child, offset) => {
    if (child.type.name === "footnotes") found = offset;
  });
  return found;
}

function findFootnotePos(
  doc: PMNode,
  id: string
): { containerPos: number; footnotePos: number; footnoteNode: PMNode } | null {
  const containerPos = findFootnotesPos(doc);
  if (containerPos == null) return null;
  const container = doc.nodeAt(containerPos);
  if (!container) return null;
  let inner = 0;
  for (let i = 0; i < container.childCount; i++) {
    const child = container.child(i);
    if (child.type.name === "footnote" && child.attrs.id === id) {
      return {
        containerPos,
        footnotePos: containerPos + 1 + inner,
        footnoteNode: child,
      };
    }
    inner += child.nodeSize;
  }
  return null;
}

function findFirstRefPos(doc: PMNode, id: string): number | null {
  let found: number | null = null;
  doc.descendants((node, pos) => {
    if (found != null) return false;
    if (node.type.name === "footnoteRef" && node.attrs.id === id) {
      found = pos;
      return false;
    }
  });
  return found;
}

function FootnoteRefView({ node, editor, selected }: NodeViewProps) {
  const id = (node.attrs.id as string) || "";
  const storage = editor.storage.footnote as FootnoteStorage;
  const ordered = uniqueIdsInOrder(collectRefIds(editor.state.doc));
  const label = markerLabel(storage?.markerStyle ?? "ordinal", id, ordered);

  return (
    <NodeViewWrapper
      as="sup"
      className={cn("rq-footnote", selected && "is-selected")}
      data-rq-fn-ref={id}
      onClick={(e: ReactMouseEvent) => {
        e.preventDefault();
        e.stopPropagation();
        editor.commands.focusFootnote(id);
      }}
      onDoubleClick={(e: ReactMouseEvent) => {
        e.preventDefault();
        e.stopPropagation();
        const next = window.prompt("Footnote id", id);
        if (next == null) return;
        const trimmed = next.trim();
        if (!trimmed || trimmed === id) return;
        if (!isValidFootnoteId(trimmed)) {
          window.alert(
            "Ids may only contain letters, digits, underscores, and hyphens."
          );
          return;
        }
        editor.commands.renameFootnote(id, trimmed);
      }}
    >
      <a
        href={`#fn-${id}`}
        role="doc-noteref"
        className="rq-footnote-link"
        onClick={(e) => e.preventDefault()}
      >
        [{label}]
      </a>
    </NodeViewWrapper>
  );
}

function FootnoteView({ node, editor, selected }: NodeViewProps) {
  const id = (node.attrs.id as string) || "";

  return (
    <NodeViewWrapper
      as="aside"
      id={`fn-${id}`}
      data-rq-fn-id={id}
      role="doc-footnote"
      className={cn("rq-footnote-aside", selected && "is-selected")}
    >
      <div className="rq-footnote-aside-chrome" contentEditable={false}>
        <label className="rq-footnote-id-label">
          <span className="sr-only">Footnote id</span>
          <input
            className="rq-footnote-id-input"
            defaultValue={id}
            key={id}
            onBlur={(e) => {
              const v = e.target.value.trim();
              if (!v || !isValidFootnoteId(v)) {
                e.target.value = id;
                return;
              }
              if (v !== id) editor.commands.renameFootnote(id, v);
            }}
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                e.preventDefault();
                (e.target as HTMLInputElement).blur();
              }
            }}
          />
        </label>
        <button
          type="button"
          className="rq-footnote-jump"
          title="Jump to reference"
          onClick={() => editor.commands.focusFootnoteRef(id)}
        >
          ↑
        </button>
        <button
          type="button"
          className="rq-footnote-delete"
          title="Delete footnote"
          onClick={() => editor.commands.deleteFootnote(id)}
        >
          ×
        </button>
      </div>
      <NodeViewContent className="rq-footnote-aside-body" />
    </NodeViewWrapper>
  );
}

function FootnotesView({ editor, selected }: NodeViewProps) {
  const [collapsed, setCollapsed] = useState(
    () => (editor.storage.footnote as FootnoteStorage)?.collapsed ?? false
  );

  useEffect(() => {
    const sync = () => {
      setCollapsed(
        !!(editor.storage.footnote as FootnoteStorage)?.collapsed
      );
    };
    editor.on("transaction", sync);
    return () => {
      editor.off("transaction", sync);
    };
  }, [editor]);

  return (
    <NodeViewWrapper
      className={cn(
        "rq-footnotes-panel",
        collapsed && "is-collapsed",
        selected && "is-selected"
      )}
      data-rq-footnotes="true"
    >
      <div className="rq-footnotes-header" contentEditable={false}>
        <button
          type="button"
          className="rq-footnotes-toggle"
          onClick={() => editor.commands.setFootnotesCollapsed(!collapsed)}
        >
          <span className="rq-footnotes-chevron" aria-hidden>
            {collapsed ? "▸" : "▾"}
          </span>
          Footnotes
        </button>
      </div>
      {/* Always mount content — unmounting NodeViewContent can drop PM nodes. */}
      <NodeViewContent
        className={cn(
          "rq-footnotes-content",
          collapsed && "rq-footnotes-content-collapsed"
        )}
      />
    </NodeViewWrapper>
  );
}

/** Inline reference: <sup data-rq-fn-ref><a href="#fn-…">[id]</a></sup> */
export const FootnoteRef = Node.create({
  name: "footnoteRef",
  group: "inline",
  inline: true,
  atom: true,
  selectable: true,
  draggable: true,

  addAttributes() {
    return {
      id: {
        default: "1",
        parseHTML: (el) =>
          el.getAttribute("data-rq-fn-ref") ||
          el.getAttribute("data-rq-footnote-id") ||
          "1",
        renderHTML: (attrs) => ({ "data-rq-fn-ref": attrs.id }),
      },
    };
  },

  parseHTML() {
    return [
      { tag: "sup[data-rq-fn-ref]" },
      { tag: "sup[data-rq-footnote-id]" },
    ];
  },

  renderHTML({ node, HTMLAttributes }) {
    const id = (node.attrs.id as string) || "1";
    return [
      "sup",
      mergeAttributes(HTMLAttributes, {
        "data-rq-fn-ref": id,
        class: "rq-footnote",
      }),
      ["a", { href: `#fn-${id}`, role: "doc-noteref" }, `[${id}]`],
    ];
  },

  addNodeView() {
    return ReactNodeViewRenderer(FootnoteRefView);
  },
});

/** Single note body: <aside id="fn-…" data-rq-fn-id> */
export const Footnote = Node.create({
  name: "footnote",
  content: "block+",
  defining: true,
  isolating: true,

  addAttributes() {
    return {
      id: {
        default: "1",
        parseHTML: (el) => el.getAttribute("data-rq-fn-id") || "1",
        renderHTML: (attrs) => ({
          "data-rq-fn-id": attrs.id,
          id: `fn-${attrs.id}`,
          role: "doc-footnote",
        }),
      },
    };
  },

  parseHTML() {
    return [{ tag: "aside[data-rq-fn-id]" }];
  },

  renderHTML({ HTMLAttributes }) {
    return [
      "aside",
      mergeAttributes(HTMLAttributes, { class: "rq-footnote-aside" }),
      0,
    ];
  },

  addNodeView() {
    return ReactNodeViewRenderer(FootnoteView);
  },
});

/** Scene-end container: <div class="rq-footnotes" data-rq-footnotes> */
export const Footnotes = Node.create({
  name: "footnotes",
  content: "footnote*",
  defining: true,
  isolating: true,

  parseHTML() {
    return [{ tag: "div[data-rq-footnotes]" }];
  },

  renderHTML({ HTMLAttributes }) {
    return [
      "div",
      mergeAttributes(HTMLAttributes, {
        class: "rq-footnotes",
        "data-rq-footnotes": "true",
      }),
      0,
    ];
  },

  addNodeView() {
    return ReactNodeViewRenderer(FootnotesView);
  },
});

/** Doc content: prose blocks, optional footnotes container last. */
export const FootnoteDocument = Node.create({
  name: "doc",
  topNode: true,
  content: "block+ footnotes?",
});

/**
 * Commands + storage + housekeeping plugin.
 * Register alongside FootnoteDocument, FootnoteRef, Footnote, Footnotes.
 */
export const FootnoteKit = Extension.create({
  name: "footnote",

  addOptions() {
    return {
      markerStyle: "ordinal" as FootnoteMarkerStyle,
    };
  },

  addStorage() {
    return {
      markerStyle: "ordinal" as FootnoteMarkerStyle,
      collapsed: false,
    } satisfies FootnoteStorage;
  },

  onCreate() {
    this.storage.markerStyle = this.options.markerStyle;
  },

  addCommands() {
    return {
      setFootnoteMarkerStyle:
        (style) =>
        ({ editor }) => {
          (editor.storage.footnote as FootnoteStorage).markerStyle = style;
          editor.view.dispatch(editor.state.tr.setMeta("rqFootnoteStyle", style));
          return true;
        },

      setFootnotesCollapsed:
        (collapsed) =>
        ({ editor }) => {
          (editor.storage.footnote as FootnoteStorage).collapsed = collapsed;
          editor.view.dispatch(
            editor.state.tr.setMeta("rqFootnotesCollapsed", collapsed)
          );
          return true;
        },

      insertFootnote:
        (id) =>
        ({ editor, state, dispatch, tr }) => {
          const { schema } = state;
          const refType = schema.nodes.footnoteRef;
          const footnoteType = schema.nodes.footnote;
          const footnotesType = schema.nodes.footnotes;
          if (!refType || !footnoteType || !footnotesType) return false;

          const used = uniqueIdsInOrder(collectRefIds(state.doc));
          const containerPos = findFootnotesPos(state.doc);
          if (containerPos != null) {
            const container = state.doc.nodeAt(containerPos);
            container?.forEach((child) => {
              if (child.type.name === "footnote" && child.attrs.id) {
                if (!used.includes(child.attrs.id)) used.push(child.attrs.id);
              }
            });
          }

          if (id && !isValidFootnoteId(id)) return false;
          const fnId =
            id && isValidFootnoteId(id) ? id : nextIntegerFootnoteId(used);

          const refNode = refType.create({ id: fnId });
          let transaction = tr.replaceSelectionWith(refNode);

          const asideExists = !!findFootnotePos(transaction.doc, fnId);
          if (!asideExists) {
            const emptyPara = schema.nodes.paragraph.create();
            const footnoteNode = footnoteType.create({ id: fnId }, emptyPara);
            const cPos = findFootnotesPos(transaction.doc);
            if (cPos == null) {
              const container = footnotesType.create(null, footnoteNode);
              transaction = transaction.insert(
                transaction.doc.content.size,
                container
              );
            } else {
              const container = transaction.doc.nodeAt(cPos);
              if (!container) return false;
              const end = cPos + container.nodeSize - 1;
              transaction = transaction.insert(end, footnoteNode);
            }
          }

          (editor.storage.footnote as FootnoteStorage).collapsed = false;

          if (dispatch) {
            dispatch(transaction.scrollIntoView());
            queueMicrotask(() => {
              editor.commands.focusFootnote(fnId);
            });
          }
          return true;
        },

      renameFootnote:
        (oldId, newId) =>
        ({ state, dispatch, tr, editor }) => {
          if (!isValidFootnoteId(newId) || oldId === newId) return false;
          const collision = findFootnotePos(state.doc, newId);
          if (collision) {
            const oldPos = findFootnotePos(state.doc, oldId);
            if (oldPos && oldPos.footnotePos !== collision.footnotePos) {
              window.alert(`Footnote id "${newId}" is already in use.`);
              return false;
            }
          }

          let transaction = tr;
          state.doc.descendants((node, pos) => {
            if (node.type.name === "footnoteRef" && node.attrs.id === oldId) {
              transaction = transaction.setNodeMarkup(pos, undefined, {
                ...node.attrs,
                id: newId,
              });
            }
            if (node.type.name === "footnote" && node.attrs.id === oldId) {
              transaction = transaction.setNodeMarkup(pos, undefined, {
                ...node.attrs,
                id: newId,
              });
            }
          });

          if (dispatch) {
            dispatch(transaction);
            queueMicrotask(() => editor.commands.focusFootnote(newId));
          }
          return true;
        },

      focusFootnote:
        (id) =>
        ({ editor, state, dispatch, tr }) => {
          (editor.storage.footnote as FootnoteStorage).collapsed = false;
          const found = findFootnotePos(state.doc, id);
          if (!found) return false;
          const $pos = state.doc.resolve(found.footnotePos + 1);
          let sel;
          try {
            sel = TextSelection.near($pos, 1);
          } catch {
            return false;
          }
          if (dispatch) {
            dispatch(
              tr
                .setSelection(sel)
                .setMeta("rqFootnotesCollapsed", false)
                .scrollIntoView()
            );
            editor.view.focus();
          }
          return true;
        },

      focusFootnoteRef:
        (id) =>
        ({ editor, state, dispatch, tr }) => {
          const pos = findFirstRefPos(state.doc, id);
          if (pos == null) return false;
          const sel = TextSelection.create(state.doc, pos, pos + 1);
          if (dispatch) {
            dispatch(tr.setSelection(sel).scrollIntoView());
            editor.view.focus();
          }
          return true;
        },

      deleteFootnote:
        (id) =>
        ({ state, dispatch, tr }) => {
          let transaction = tr;
          const positions: number[] = [];
          state.doc.descendants((node, pos) => {
            if (
              (node.type.name === "footnoteRef" ||
                node.type.name === "footnote") &&
              node.attrs.id === id
            ) {
              positions.push(pos);
            }
          });
          positions
            .sort((a, b) => b - a)
            .forEach((pos) => {
              const node = transaction.doc.nodeAt(pos);
              if (node) {
                transaction = transaction.delete(pos, pos + node.nodeSize);
              }
            });
          const cPos = findFootnotesPos(transaction.doc);
          if (cPos != null) {
            const container = transaction.doc.nodeAt(cPos);
            if (container && container.childCount === 0) {
              transaction = transaction.delete(cPos, cPos + container.nodeSize);
            }
          }
          if (dispatch) dispatch(transaction);
          return true;
        },
    };
  },

  addProseMirrorPlugins() {
    return [
      new Plugin({
        key: housekeepingKey,
        appendTransaction(transactions, _oldState, newState) {
          if (!transactions.some((t) => t.docChanged)) return null;

          let tr = newState.tr;
          let modified = false;
          const doc = newState.doc;

          const refIds = new Set<string>();
          doc.descendants((node) => {
            if (node.type.name === "footnoteRef" && node.attrs.id) {
              refIds.add(node.attrs.id as string);
            }
          });

          const asidesToRemove: number[] = [];
          doc.descendants((node, pos) => {
            if (
              node.type.name === "footnote" &&
              node.attrs.id &&
              !refIds.has(node.attrs.id as string)
            ) {
              asidesToRemove.push(pos);
            }
          });
          asidesToRemove
            .sort((a, b) => b - a)
            .forEach((pos) => {
              const node = tr.doc.nodeAt(pos);
              if (node) {
                tr = tr.delete(pos, pos + node.nodeSize);
                modified = true;
              }
            });

          const liveAsides = new Set<string>();
          tr.doc.descendants((node) => {
            if (node.type.name === "footnote" && node.attrs.id) {
              liveAsides.add(node.attrs.id as string);
            }
          });
          const refsDead: number[] = [];
          tr.doc.descendants((node, pos) => {
            if (
              node.type.name === "footnoteRef" &&
              node.attrs.id &&
              !liveAsides.has(node.attrs.id as string)
            ) {
              refsDead.push(pos);
            }
          });
          refsDead
            .sort((a, b) => b - a)
            .forEach((pos) => {
              const node = tr.doc.nodeAt(pos);
              if (node) {
                tr = tr.delete(pos, pos + node.nodeSize);
                modified = true;
              }
            });

          const cPos = findFootnotesPos(tr.doc);
          if (cPos != null) {
            const container = tr.doc.nodeAt(cPos);
            if (container && container.childCount === 0) {
              tr = tr.delete(cPos, cPos + container.nodeSize);
              modified = true;
            } else if (container) {
              const lastNode = tr.doc.child(tr.doc.childCount - 1);
              if (lastNode.type.name !== "footnotes") {
                const slice = container.copy(container.content);
                tr = tr.delete(cPos, cPos + container.nodeSize);
                tr = tr.insert(tr.doc.content.size, slice);
                modified = true;
              }
            }
          }

          return modified ? tr : null;
        },
      }),
    ];
  },
});

/** Convenience bundle for SceneEditor. */
export function footnoteExtensions(
  markerStyle: FootnoteMarkerStyle = "ordinal"
) {
  return [
    FootnoteDocument,
    FootnoteRef,
    Footnote,
    Footnotes,
    FootnoteKit.configure({ markerStyle }),
  ];
}
