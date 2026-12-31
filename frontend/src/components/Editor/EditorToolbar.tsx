import { useState } from "react";
import { useEditorState, type Editor } from "@tiptap/react";
import type { CustomStyles } from "@/api/types";
import { Button } from "@/components/ui/button";
import { Icon, type IconName } from "@/components/ui/Icon";
import { normalizeFontColor } from "@/lib/fontColors";
import { cn } from "@/lib/utils";
import { FontColorPicker } from "./FontColorPicker";
import {
  ORDERED_STYLES,
  UNORDERED_STYLES,
  type ListStyleId,
} from "./extensions/listStyle";
import { TEMPLATE_VARS } from "@/lib/templateVars";
import { createCommentFromSelection } from "@/lib/annotations";

type TabId = "project" | "home" | "lists" | "table" | "insert";

/** @deprecated Use ProjectTabActions */
export type FileTabActions = ProjectTabActions;

export type ProjectTabActions = {
  onNew: () => void;
  onOpen: () => void;
  onClose: () => void;
  onSave: () => void;
  onBackup: () => void;
  /** Always provided when Project ribbon is shown; may be a no-op when disabled. */
  onCloudBackup?: () => void;
  /** When false, Cloud backup control is visible but disabled. */
  cloudBackupEnabled?: boolean;
  onRestore: () => void;
  onRename: () => void;
  onDelete: () => void;
  onCompile?: () => void;
  onRevisionCompare?: () => void;
  disabled?: boolean;
};

type Props = {
  editor: Editor;
  editable: boolean;
  styles: CustomStyles | undefined;
  onManageStyles: () => void;
  onInsertImage: () => void;
  onInsertCrossRef?: () => void;
  onInsertAnchor?: () => void;
  onInsertLink?: () => void;
  onInsertSceneBreak?: () => void;
  onInsertMajorBreak?: () => void;
  onInsertPageBreak?: () => void;
  fileActions?: ProjectTabActions;
  projectSlug?: string;
  sceneId?: string;
};

const TABS: { id: TabId; label: string }[] = [
  { id: "project", label: "Project" },
  { id: "home", label: "Home" },
  { id: "lists", label: "Lists" },
  { id: "table", label: "Table" },
  { id: "insert", label: "Insert" },
];

function ToolBtn({
  title,
  active,
  disabled,
  onClick,
  onMouseDown,
  icon,
}: {
  title: string;
  active?: boolean;
  disabled?: boolean;
  onClick: () => void;
  onMouseDown?: (e: React.MouseEvent<HTMLButtonElement>) => void;
  icon: IconName;
}) {
  return (
    <Button
      type="button"
      size="icon"
      variant="ghost"
      title={title}
      aria-label={title}
      disabled={disabled}
      className={cn("h-7 w-7", active && "bg-ink-100 text-ink-900")}
      onMouseDown={onMouseDown}
      onClick={onClick}
    >
      <Icon name={icon} className="h-[22px] w-[22px]" />
    </Button>
  );
}

function Sep() {
  return <span className="mx-0.5 h-5 w-px bg-ink-200" aria-hidden />;
}

function currentParaStyle(editor: Editor): string {
  return (
    editor.getAttributes("paragraph").rqStyle ||
    editor.getAttributes("heading").rqStyle ||
    editor.getAttributes("blockquote").rqStyle ||
    editor.getAttributes("codeBlock").rqStyle ||
    (editor.isActive("heading", { level: 1 })
      ? "heading_1"
      : editor.isActive("heading", { level: 2 })
        ? "heading_2"
        : editor.isActive("heading", { level: 3 })
          ? "heading_3"
          : editor.isActive("blockquote")
            ? "block_quote"
            : editor.isActive("codeBlock")
              ? "typewriter"
              : "normal")
  );
}

export function EditorToolbar({
  editor,
  editable,
  styles,
  onManageStyles,
  onInsertImage,
  onInsertCrossRef,
  onInsertAnchor,
  onInsertLink,
  onInsertSceneBreak,
  onInsertMajorBreak,
  onInsertPageBreak,
  fileActions,
  projectSlug,
  sceneId,
}: Props) {
  const [tab, setTab] = useState<TabId>("home");

  const editorUi = useEditorState({
    editor,
    selector: ({ editor: ed }) => ({
      bold: ed?.isActive("bold"),
      italic: ed?.isActive("italic"),
      underline: ed?.isActive("underline"),
      strike: ed?.isActive("strike"),
      fontColor: normalizeFontColor(
        ed?.getAttributes("fontColor")?.value
      ),
      bullet: ed?.isActive("bulletList"),
      ordered: ed?.isActive("orderedList"),
      quote: ed?.isActive("blockquote"),
      table: ed?.isActive("table"),
      canMergeCells: Boolean(ed?.can().mergeCells()),
      canSplitCell: Boolean(ed?.can().splitCell()),
      link: Boolean(ed?.isActive("link")),
      align: ["left", "center", "right", "justify"].find((a) =>
        ed?.isActive({ textAlign: a })
      ),
      paraStyle: ed ? currentParaStyle(ed) : "normal",
    }),
  });

  const paraOptions = Object.entries(styles?.paragraph || {})
    .filter(([, s]) => !s.hidden)
    .map(([id, s]) => ({ id, name: s.name }));
  const charOptions = Object.entries(styles?.character || {})
    .filter(([, s]) => !s.hidden)
    .map(([id, s]) => ({ id, name: s.name }));

  const disabled = !editable;
  const inTable = editor.isActive("table");

  return (
    <div className="border-b border-ink-200 bg-ink-50">
      <div className="flex items-center gap-0.5 border-b border-ink-200/80 px-2 pt-1">
        {TABS.map((t) => (
          <button
            key={t.id}
            type="button"
            className={cn(
              "rounded-t px-2.5 py-1 text-xs font-medium",
              tab === t.id
                ? "bg-paper text-ink-900 shadow-sm"
                : "text-ink-500 hover:text-ink-800"
            )}
            onClick={() => setTab(t.id)}
          >
            {t.label}
          </button>
        ))}
      </div>
      <div className="flex flex-wrap items-center gap-0.5 px-2 py-1">
        {tab === "project" && fileActions && (
          <>
            <ToolBtn
              title="New"
              icon="note_add"
              disabled={fileActions.disabled}
              onClick={fileActions.onNew}
            />
            <ToolBtn
              title="Open…"
              icon="folder_open"
              disabled={fileActions.disabled}
              onClick={fileActions.onOpen}
            />
            <ToolBtn
              title="Close"
              icon="close"
              disabled={fileActions.disabled}
              onClick={fileActions.onClose}
            />
            <Sep />
            <ToolBtn
              title="Save"
              icon="save"
              disabled={fileActions.disabled || !editable}
              onClick={fileActions.onSave}
            />
            <ToolBtn
              title="Backup…"
              icon="download"
              disabled={fileActions.disabled}
              onClick={fileActions.onBackup}
            />
            {fileActions.onCloudBackup && (
              <ToolBtn
                title={
                  fileActions.cloudBackupEnabled
                    ? "Cloud backup now"
                    : "Enable offsite backups in App Config"
                }
                icon="cloud_upload"
                disabled={
                  fileActions.disabled ||
                  !editable ||
                  !fileActions.cloudBackupEnabled
                }
                onClick={fileActions.onCloudBackup}
              />
            )}
            <ToolBtn
              title="Restore…"
              icon="upload"
              disabled={fileActions.disabled}
              onClick={fileActions.onRestore}
            />
            {fileActions.onCompile && (
              <ToolBtn
                title="Compile…"
                icon="book_3"
                disabled={fileActions.disabled}
                onClick={fileActions.onCompile}
              />
            )}
            {fileActions.onRevisionCompare && (
              <ToolBtn
                title="Revision Compare…"
                icon="difference"
                disabled={fileActions.disabled || !editable}
                onClick={fileActions.onRevisionCompare}
              />
            )}
            <Sep />
            <ToolBtn
              title="Rename…"
              icon="edit"
              disabled={fileActions.disabled}
              onClick={fileActions.onRename}
            />
            <ToolBtn
              title="Delete…"
              icon="delete"
              disabled={fileActions.disabled}
              onClick={fileActions.onDelete}
            />
          </>
        )}
        {tab === "home" && (
          <>
            <select
              className="h-7 max-w-[9rem] rounded border border-ink-200 bg-paper px-1 text-xs"
              disabled={disabled}
              title="Paragraph style"
              value={currentParaStyle(editor)}
              onChange={(e) =>
                editor.chain().focus().setParagraphStyle(e.target.value).run()
              }
            >
              {paraOptions.map((o) => (
                <option key={o.id} value={o.id}>
                  {o.name}
                </option>
              ))}
            </select>
            <select
              className="h-7 max-w-[8rem] rounded border border-ink-200 bg-paper px-1 text-xs"
              disabled={disabled}
              title="Character style"
              defaultValue=""
              onChange={(e) => {
                const v = e.target.value;
                if (!v) {
                  editor.chain().focus().unsetCharacterStyle().run();
                } else {
                  editor.chain().focus().setCharacterStyle(v).run();
                }
                e.target.value = "";
              }}
            >
              <option value="">Char style…</option>
              {charOptions.map((o) => (
                <option key={o.id} value={o.id}>
                  {o.name}
                </option>
              ))}
              <option value="">Clear char style</option>
            </select>
            <ToolBtn
              title="Manage styles…"
              icon="custom_typography"
              disabled={disabled}
              onClick={onManageStyles}
            />
            <Sep />
            <ToolBtn
              title="Bold"
              icon="format_bold"
              disabled={disabled}
              active={editor.isActive("bold")}
              onClick={() => editor.chain().focus().toggleBold().run()}
            />
            <ToolBtn
              title="Italic"
              icon="format_italic"
              disabled={disabled}
              active={editor.isActive("italic")}
              onClick={() => editor.chain().focus().toggleItalic().run()}
            />
            <ToolBtn
              title="Underline"
              icon="format_underlined"
              disabled={disabled}
              active={editor.isActive("underline")}
              onClick={() => editor.chain().focus().toggleUnderline().run()}
            />
            <ToolBtn
              title="Strike"
              icon="format_strikethrough"
              disabled={disabled}
              active={editor.isActive("strike")}
              onClick={() => editor.chain().focus().toggleStrike().run()}
            />
            <FontColorPicker
              disabled={disabled}
              value={editorUi?.fontColor ?? null}
              onChange={(v) => {
                if (v) editor.chain().focus().setFontColor(v).run();
                else editor.chain().focus().unsetFontColor().run();
              }}
            />
            <ToolBtn
              title="Clear formatting"
              icon="format_clear"
              disabled={disabled}
              onClick={() =>
                editor
                  .chain()
                  .focus()
                  .unsetFontColor()
                  .unsetAllMarks()
                  .clearNodes()
                  .run()
              }
            />
            <Sep />
            <ToolBtn
              title="Align left"
              icon="format_align_left"
              disabled={disabled}
              active={editor.isActive({ textAlign: "left" })}
              onClick={() => editor.chain().focus().setTextAlign("left").run()}
            />
            <ToolBtn
              title="Align center"
              icon="format_align_center"
              disabled={disabled}
              active={editor.isActive({ textAlign: "center" })}
              onClick={() =>
                editor.chain().focus().setTextAlign("center").run()
              }
            />
            <ToolBtn
              title="Align right"
              icon="format_align_right"
              disabled={disabled}
              active={editor.isActive({ textAlign: "right" })}
              onClick={() => editor.chain().focus().setTextAlign("right").run()}
            />
            <ToolBtn
              title="Justify"
              icon="format_align_justify"
              disabled={disabled}
              active={editor.isActive({ textAlign: "justify" })}
              onClick={() =>
                editor.chain().focus().setTextAlign("justify").run()
              }
            />
            <ToolBtn
              title="Indent"
              icon="format_indent_increase"
              disabled={disabled}
              onClick={() =>
                editor.chain().focus().sinkListItem("listItem").run() ||
                editor.commands.focus()
              }
            />
            <ToolBtn
              title="Outdent"
              icon="format_indent_decrease"
              disabled={disabled}
              onClick={() =>
                editor.chain().focus().liftListItem("listItem").run()
              }
            />
            <ToolBtn
              title="Block quote"
              icon="format_quote"
              disabled={disabled}
              active={editor.isActive("blockquote")}
              onClick={() => editor.chain().focus().toggleBlockquote().run()}
            />
          </>
        )}

        {tab === "lists" && (
          <>
            <ToolBtn
              title="Bullet list"
              icon="format_list_bulleted"
              disabled={disabled}
              active={editor.isActive("bulletList")}
              onClick={() => editor.chain().focus().toggleBulletList().run()}
            />
            <ToolBtn
              title="Ordered list"
              icon="format_list_numbered"
              disabled={disabled}
              active={editor.isActive("orderedList")}
              onClick={() => editor.chain().focus().toggleOrderedList().run()}
            />
            <select
              className="h-7 max-w-[7.5rem] rounded border border-ink-200 bg-paper px-1 text-xs"
              disabled={disabled}
              title="List style"
              defaultValue=""
              onChange={(e) => {
                const v = e.target.value as ListStyleId;
                if (v) editor.chain().focus().setListStyle(v).run();
                e.target.value = "";
              }}
            >
              <option value="">List style…</option>
              <optgroup label="Unordered">
                {UNORDERED_STYLES.map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </optgroup>
              <optgroup label="Ordered">
                {ORDERED_STYLES.map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </optgroup>
            </select>
            <ToolBtn
              title="Increase nest"
              icon="format_indent_increase"
              disabled={disabled}
              onClick={() =>
                editor.chain().focus().sinkListItem("listItem").run()
              }
            />
            <ToolBtn
              title="Decrease nest"
              icon="format_indent_decrease"
              disabled={disabled}
              onClick={() =>
                editor.chain().focus().liftListItem("listItem").run()
              }
            />
            <Button
              size="sm"
              variant="ghost"
              className="h-7 px-2 text-xs"
              disabled={disabled}
              title="Restart numbering"
              onClick={() =>
                editor
                  .chain()
                  .focus()
                  .updateAttributes("orderedList", { start: 1 })
                  .run()
              }
            >
              Restart #
            </Button>
          </>
        )}

        {tab === "table" && (
          <>
            <ToolBtn
              title="Add table"
              icon="table"
              disabled={disabled}
              onClick={() =>
                editor
                  .chain()
                  .focus()
                  .insertTable({ rows: 3, cols: 3, withHeaderRow: true })
                  .run()
              }
            />
            <ToolBtn
              title="Set header"
              icon="scrollable_header"
              disabled={disabled || !inTable}
              onClick={() => editor.chain().focus().toggleHeaderRow().run()}
            />
            <ToolBtn
              title="Delete table"
              icon="delete"
              disabled={disabled || !inTable}
              onClick={() => editor.chain().focus().deleteTable().run()}
            />
            <Sep />
            <ToolBtn
              title="Add row above"
              icon="add_row_above"
              disabled={disabled || !inTable}
              onClick={() => editor.chain().focus().addRowBefore().run()}
            />
            <ToolBtn
              title="Add row below"
              icon="add_row_below"
              disabled={disabled || !inTable}
              onClick={() => editor.chain().focus().addRowAfter().run()}
            />
            <ToolBtn
              title="Delete row"
              icon="remove"
              disabled={disabled || !inTable}
              onClick={() => editor.chain().focus().deleteRow().run()}
            />
            <Sep />
            <ToolBtn
              title="Add column left"
              icon="add_column_left"
              disabled={disabled || !inTable}
              onClick={() => editor.chain().focus().addColumnBefore().run()}
            />
            <ToolBtn
              title="Add column right"
              icon="add_column_right"
              disabled={disabled || !inTable}
              onClick={() => editor.chain().focus().addColumnAfter().run()}
            />
            <ToolBtn
              title="Delete column"
              icon="remove"
              disabled={disabled || !inTable}
              onClick={() => editor.chain().focus().deleteColumn().run()}
            />
            <Sep />
            <ToolBtn
              title="Merge cells"
              icon="cell_merge"
              disabled={disabled || !inTable || !editorUi?.canMergeCells}
              onClick={() => editor.chain().focus().mergeCells().run()}
            />
            <ToolBtn
              title="Split cell"
              icon="call_split"
              disabled={disabled || !inTable || !editorUi?.canSplitCell}
              onClick={() => editor.chain().focus().splitCell().run()}
            />
          </>
        )}

        {tab === "insert" && (
          <>
            <ToolBtn
              title="Insert image"
              icon="image"
              disabled={disabled}
              onClick={onInsertImage}
            />
            <ToolBtn
              title="Insert scene break"
              icon="split_scene_2"
              disabled={disabled}
              onMouseDown={(e) => e.preventDefault()}
              onClick={() => onInsertSceneBreak?.()}
            />
            <ToolBtn
              title="Insert major break"
              icon="split_scene_down"
              disabled={disabled}
              onMouseDown={(e) => e.preventDefault()}
              onClick={() => onInsertMajorBreak?.()}
            />
            <ToolBtn
              title="Insert page break"
              icon="insert_page_break"
              disabled={disabled}
              onMouseDown={(e) => e.preventDefault()}
              onClick={() => onInsertPageBreak?.()}
            />
            <ToolBtn
              title="Insert footnote"
              icon="footprint"
              disabled={disabled}
              onClick={() => {
                editor.chain().focus().insertFootnote().run();
              }}
            />
            <ToolBtn
              title={editorUi?.link ? "Edit link" : "Insert link"}
              icon="add_link"
              disabled={disabled}
              active={Boolean(editorUi?.link)}
              onMouseDown={(e) => e.preventDefault()}
              onClick={() => onInsertLink?.()}
            />
            <ToolBtn
              title="Insert cross-reference"
              icon="xref"
              disabled={disabled}
              onClick={() => onInsertCrossRef?.()}
            />
            <ToolBtn
              title="Insert anchor"
              icon="document_bookmark"
              disabled={disabled}
              onClick={() => onInsertAnchor?.()}
            />
            <ToolBtn
              title="Mark selected text as a comment (hover the highlight to read it)"
              icon="add_comment"
              disabled={disabled}
              onMouseDown={(e) => {
                // Keep editor selection when clicking the toolbar control.
                e.preventDefault();
              }}
              onClick={() => {
                if (!projectSlug || !sceneId) {
                  window.alert("Open a scene before adding a comment.");
                  return;
                }
                if (editor.state.selection.empty) {
                  window.alert(
                    "Select the text you want to annotate, then choose Comment again."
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
              }}
            />
            <select
              className="h-7 max-w-[9rem] rounded border border-ink-200 bg-paper px-1 text-xs"
              disabled={disabled}
              title="Insert template field"
              defaultValue=""
              onChange={(e) => {
                const v = e.target.value;
                if (v) {
                  editor.chain().focus().insertTemplateVar(v).run();
                }
                e.target.value = "";
              }}
            >
              <option value="">Field…</option>
              {TEMPLATE_VARS.map((v) => (
                <option key={v.name} value={v.name}>
                  {v.label}
                </option>
              ))}
            </select>
            <Sep />
            <ToolBtn
              title="Heading 1"
              icon="format_h1"
              disabled={disabled}
              active={editor.isActive("heading", { level: 1 })}
              onClick={() =>
                editor.chain().focus().setParagraphStyle("heading_1").run()
              }
            />
            <ToolBtn
              title="Heading 2"
              icon="format_h2"
              disabled={disabled}
              active={editor.isActive("heading", { level: 2 })}
              onClick={() =>
                editor.chain().focus().setParagraphStyle("heading_2").run()
              }
            />
            <ToolBtn
              title="Heading 3"
              icon="format_h3"
              disabled={disabled}
              active={editor.isActive("heading", { level: 3 })}
              onClick={() =>
                editor.chain().focus().setParagraphStyle("heading_3").run()
              }
            />
          </>
        )}
      </div>
    </div>
  );
}
