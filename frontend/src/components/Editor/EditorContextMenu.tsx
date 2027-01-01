import { useRef, useState, type ReactNode } from "react";
import type { Editor } from "@tiptap/react";
import * as ContextMenu from "@radix-ui/react-context-menu";
import { api } from "@/api/client";
import type { LoreCategory } from "@/api/types";
import {
  createCommentFromSelection,
  removeCommentAtSelection,
} from "@/lib/annotations";
import { getMarkRange } from "@tiptap/core";
import { isManuscriptLinkActive } from "@/lib/manuscriptLinks";
import { refreshSpellcheckHighlight } from "./extensions/spellcheckHighlight";
import { cn } from "@/lib/utils";

type Props = {
  editor: Editor;
  editable: boolean;
  projectSlug?: string;
  sceneId?: string;
  onLoreCreated?: () => void;
  onInsertImage?: () => void;
  onImageProperties?: () => void;
  onInsertCrossRef?: () => void;
  onInsertAnchor?: () => void;
  onInsertLink?: () => void;
  onUnlink?: () => void;
  onInsertSceneBreak?: () => void;
  onInsertMajorBreak?: () => void;
  onInsertPageBreak?: () => void;
  children: ReactNode;
};

type WordHit = { word: string; from: number; to: number };

function wordRangeAtPos(editor: Editor, pos: number): WordHit | null {
  const $pos = editor.state.doc.resolve(pos);
  if (!$pos.parent.isTextblock) return null;
  const parentStart = $pos.start();
  const text = $pos.parent.textContent;
  let offset = Math.min(Math.max($pos.parentOffset, 0), text.length);
  // If clicked just after a word (on space/punct), prefer the preceding word char.
  if (
    offset > 0 &&
    (offset === text.length || !/[A-Za-z'\u2019-]/.test(text[offset]!)) &&
    /[A-Za-z'\u2019-]/.test(text[offset - 1]!)
  ) {
    offset -= 1;
  }
  let start = offset;
  let end = offset;
  while (start > 0 && /[A-Za-z'\u2019-]/.test(text[start - 1]!)) start -= 1;
  while (end < text.length && /[A-Za-z'\u2019-]/.test(text[end]!)) end += 1;
  const word = text.slice(start, end).trim();
  if (!word) return null;
  return { word, from: parentStart + start, to: parentStart + end };
}

/** Word under pointer — does not move the editor selection/caret. */
function wordAtCoords(
  editor: Editor,
  clientX: number,
  clientY: number
): WordHit | null {
  const coords = editor.view.posAtCoords({ left: clientX, top: clientY });
  if (!coords) return null;
  return wordRangeAtPos(editor, coords.pos);
}

export function EditorContextMenu({
  editor,
  editable,
  projectSlug,
  sceneId,
  onLoreCreated,
  onInsertImage,
  onImageProperties,
  onInsertCrossRef,
  onInsertAnchor,
  onInsertLink,
  onUnlink,
  onInsertSceneBreak,
  onInsertMajorBreak,
  onInsertPageBreak,
  children,
}: Props) {
  const [suggestions, setSuggestions] = useState<string[]>([]);
  const [activeWord, setActiveWord] = useState("");
  const [misspelled, setMisspelled] = useState(false);
  const [linkActive, setLinkActive] = useState(false);
  const clickRef = useRef<{ x: number; y: number } | null>(null);
  const activeRangeRef = useRef<{ from: number; to: number } | null>(null);

  const item = (
    label: string,
    action: () => void,
    disabled = false
  ) => (
    <ContextMenu.Item
      disabled={disabled || !editable}
      onSelect={action}
      className={cn(
        "relative flex cursor-default select-none items-center rounded-sm px-2 py-1.5 text-sm outline-none",
        "data-[highlighted]:bg-ink-100 data-[disabled]:pointer-events-none data-[disabled]:opacity-40"
      )}
    >
      {label}
    </ContextMenu.Item>
  );

  const replaceWord = (replacement: string) => {
    const range = activeRangeRef.current;
    if (range) {
      editor
        .chain()
        .focus()
        .insertContentAt({ from: range.from, to: range.to }, replacement)
        .run();
      refreshSpellcheckHighlight(editor);
      return;
    }
    const { empty, from } = editor.state.selection;
    if (!empty) {
      editor.chain().focus().insertContent(replacement).run();
      return;
    }
    const hit = wordRangeAtPos(editor, from);
    if (!hit) return;
    editor
      .chain()
      .focus()
      .insertContentAt({ from: hit.from, to: hit.to }, replacement)
      .run();
  };

  const onOpenChange = (open: boolean) => {
    if (!open) {
      setSuggestions([]);
      setActiveWord("");
      setMisspelled(false);
      setLinkActive(false);
      activeRangeRef.current = null;
      return;
    }
    const click = clickRef.current;
    if (click) {
      const coords = editor.view.posAtCoords({
        left: click.x,
        top: click.y,
      });
      if (coords) {
        const node = editor.state.doc.nodeAt(coords.pos);
        const before = editor.state.doc.resolve(coords.pos).nodeBefore;
        if (node?.type.name === "figure") {
          editor.commands.setNodeSelection(coords.pos);
        } else if (before?.type.name === "figure") {
          editor.commands.setNodeSelection(coords.pos - before.nodeSize);
        } else if (editor.schema.marks.link) {
          const $pos = editor.state.doc.resolve(coords.pos);
          const range = getMarkRange($pos, editor.schema.marks.link);
          if (
            range &&
            $pos.parent.type.name !== "crossRef" &&
            $pos.parent.type.name !== "footnoteRef"
          ) {
            editor.commands.setTextSelection(range);
          }
        }
      }
    }
    setLinkActive(isManuscriptLinkActive(editor));
    if (!projectSlug) {
      setSuggestions([]);
      setActiveWord("");
      setMisspelled(false);
      activeRangeRef.current = null;
      return;
    }
    const hit =
      click != null ? wordAtCoords(editor, click.x, click.y) : null;
    const word = hit?.word ?? "";
    activeRangeRef.current = hit ? { from: hit.from, to: hit.to } : null;
    setActiveWord(word);
    if (!word) {
      setSuggestions([]);
      setMisspelled(false);
      return;
    }
    void api
      .spellcheck(projectSlug, [word.replace(/\u2019/g, "'").replace(/'s$/i, "")])
      .then((res) => {
        const miss = res.misspelled[0];
        if (miss) {
          setMisspelled(true);
          setSuggestions(miss.suggestions);
        } else {
          setMisspelled(false);
          setSuggestions([]);
        }
      })
      .catch(() => {
        setMisspelled(false);
        setSuggestions([]);
      });
  };

  return (
    <ContextMenu.Root onOpenChange={onOpenChange}>
      <ContextMenu.Trigger asChild>
        <div
          className="h-full"
          onContextMenu={(e) => {
            clickRef.current = { x: e.clientX, y: e.clientY };
          }}
        >
          {children}
        </div>
      </ContextMenu.Trigger>
      <ContextMenu.Portal>
        <ContextMenu.Content
          className="z-50 min-w-[12rem] rounded-md border border-ink-200 bg-paper p-1 shadow-md"
          onCloseAutoFocus={(e) => e.preventDefault()}
        >
          {item("Cut", () => document.execCommand("cut"))}
          {item("Copy", () => document.execCommand("copy"), false)}
          {item("Paste", () => document.execCommand("paste"))}
          <ContextMenu.Separator className="my-1 h-px bg-ink-200" />
          {misspelled &&
            suggestions.map((s) =>
              item(s, () => replaceWord(s), !editable)
            )}
          {misspelled && activeWord && projectSlug && (
            <>
              {item(
                `Add “${activeWord}” to Dictionary`,
                () => {
                  void api
                    .addToDictionary(
                      projectSlug,
                      activeWord.replace(/['’]s$/i, "")
                    )
                    .then(() => refreshSpellcheckHighlight(editor))
                    .catch(console.error);
                },
                !editable
              )}
              <ContextMenu.Separator className="my-1 h-px bg-ink-200" />
            </>
          )}
          {item(
            "Create Lore Card from Selection",
            () => {
              if (!projectSlug) return;
              const name = editor.state.doc
                .textBetween(
                  editor.state.selection.from,
                  editor.state.selection.to,
                  " "
                )
                .trim();
              if (!name) return;
              const raw =
                window.prompt(
                  "Category (character | location | lore)",
                  "character"
                ) ?? "character";
              const category = (
                ["character", "location", "lore"].includes(raw)
                  ? raw
                  : "character"
              ) as LoreCategory;
              void api
                .createLore(projectSlug, { category, name })
                .then(() => onLoreCreated?.())
                .catch(console.error);
            },
            !editable || !projectSlug
          )}
          <ContextMenu.Separator className="my-1 h-px bg-ink-200" />
          {item("Insert Scene Break", () => onInsertSceneBreak?.())}
          {item("Insert Major Break", () => onInsertMajorBreak?.())}
          {item("Insert Page Break", () => onInsertPageBreak?.())}
          {item("Insert Footnote", () => {
            editor.chain().focus().insertFootnote().run();
          })}
          {item("Insert Cross-reference", () => onInsertCrossRef?.())}
          {item("Insert Anchor", () => onInsertAnchor?.())}
          {item(
            linkActive ? "Edit Link…" : "Insert Link…",
            () => onInsertLink?.(),
            !onInsertLink
          )}
          {item("Remove Link", () => onUnlink?.(), !onUnlink || !linkActive)}
          {item(
            "Mark as Comment",
            () => {
              if (!projectSlug || !sceneId) {
                window.alert("Open a scene before adding a comment.");
                return;
              }
              if (editor.state.selection.empty) {
                window.alert(
                  "Select the text you want to annotate, then choose Mark as Comment again."
                );
                return;
              }
              const note = window.prompt("Comment note", "note");
              if (note == null) return;
              void createCommentFromSelection(
                editor,
                projectSlug,
                sceneId,
                note.trim() || "note"
              ).catch((e: Error) => window.alert(e.message));
            },
            !editable || !projectSlug || !sceneId
          )}
          {item(
            "Remove Comment",
            () => {
              if (!projectSlug) return;
              void removeCommentAtSelection(editor, projectSlug)
                .then((ok) => {
                  if (!ok) {
                    window.alert(
                      "Place the caret in a highlighted comment to remove it."
                    );
                  }
                })
                .catch((e: Error) => window.alert(e.message));
            },
            !editable || !projectSlug
          )}
          {item("Insert Image…", () => onInsertImage?.(), !onInsertImage)}
          {item(
            "Image properties…",
            () => onImageProperties?.(),
            !onImageProperties || !editor.isActive("figure")
          )}
          {item("Insert Table", () =>
            editor
              .chain()
              .focus()
              .insertTable({ rows: 3, cols: 3, withHeaderRow: true })
              .run()
          )}
        </ContextMenu.Content>
      </ContextMenu.Portal>
    </ContextMenu.Root>
  );
}
