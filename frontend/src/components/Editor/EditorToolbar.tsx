import { useState } from "react";
import { useEditorState, type Editor } from "@tiptap/react";
import {
  AlignCenter,
  AlignJustify,
  AlignLeft,
  AlignRight,
  Bold,
  CloudUpload,
  Download,
  FileArchive,
  FilePlus,
  FolderOpen,
  Heading1,
  Heading2,
  Heading3,
  ImageIcon,
  Indent,
  Italic,
  List,
  ListOrdered,
  Outdent,
  Paintbrush,
  Pencil,
  Quote,
  RemoveFormatting,
  Save,
  Strikethrough,
  Table as TableIcon,
  Trash2,
  Underline as UnderlineIcon,
  Upload,
  History,
  X,
} from "lucide-react";
import type { CustomStyles } from "@/api/types";
import { Button } from "@/components/ui/button";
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
  children,
}: {
  title: string;
  active?: boolean;
  disabled?: boolean;
  onClick: () => void;
  children: React.ReactNode;
}) {
  return (
    <Button
      type="button"
      size="icon"
      variant="ghost"
      title={title}
      disabled={disabled}
      className={cn("h-7 w-7", active && "bg-ink-100 text-ink-900")}
      onClick={onClick}
    >
      {children}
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
    (editor.isActive("heading", { level: 1 })
      ? "heading_1"
      : editor.isActive("heading", { level: 2 })
        ? "heading_2"
        : editor.isActive("heading", { level: 3 })
          ? "heading_3"
          : editor.isActive("blockquote")
            ? "block_quote"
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
              disabled={fileActions.disabled}
              onClick={fileActions.onNew}
            >
              <FilePlus className="h-3.5 w-3.5" />
            </ToolBtn>
            <ToolBtn
              title="Open…"
              disabled={fileActions.disabled}
              onClick={fileActions.onOpen}
            >
              <FolderOpen className="h-3.5 w-3.5" />
            </ToolBtn>
            <ToolBtn
              title="Close"
              disabled={fileActions.disabled}
              onClick={fileActions.onClose}
            >
              <X className="h-3.5 w-3.5" />
            </ToolBtn>
            <Sep />
            <ToolBtn
              title="Save"
              disabled={fileActions.disabled || !editable}
              onClick={fileActions.onSave}
            >
              <Save className="h-3.5 w-3.5" />
            </ToolBtn>
            <ToolBtn
              title="Backup…"
              disabled={fileActions.disabled}
              onClick={fileActions.onBackup}
            >
              <Download className="h-3.5 w-3.5" />
            </ToolBtn>
            {fileActions.onCloudBackup && (
              <ToolBtn
                title={
                  fileActions.cloudBackupEnabled
                    ? "Cloud backup now"
                    : "Enable offsite backups in App Config"
                }
                disabled={
                  fileActions.disabled ||
                  !editable ||
                  !fileActions.cloudBackupEnabled
                }
                onClick={fileActions.onCloudBackup}
              >
                <CloudUpload className="h-3.5 w-3.5" />
              </ToolBtn>
            )}
            <ToolBtn
              title="Restore…"
              disabled={fileActions.disabled}
              onClick={fileActions.onRestore}
            >
              <Upload className="h-3.5 w-3.5" />
            </ToolBtn>
            {fileActions.onCompile && (
              <ToolBtn
                title="Compile…"
                disabled={fileActions.disabled}
                onClick={fileActions.onCompile}
              >
                <FileArchive className="h-3.5 w-3.5" />
              </ToolBtn>
            )}
            {fileActions.onRevisionCompare && (
              <ToolBtn
                title="Revision Compare…"
                disabled={fileActions.disabled || !editable}
                onClick={fileActions.onRevisionCompare}
              >
                <History className="h-3.5 w-3.5" />
              </ToolBtn>
            )}
            <Sep />
            <ToolBtn
              title="Rename…"
              disabled={fileActions.disabled}
              onClick={fileActions.onRename}
            >
              <Pencil className="h-3.5 w-3.5" />
            </ToolBtn>
            <ToolBtn
              title="Delete…"
              disabled={fileActions.disabled}
              onClick={fileActions.onDelete}
            >
              <Trash2 className="h-3.5 w-3.5" />
            </ToolBtn>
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
              disabled={disabled}
              onClick={onManageStyles}
            >
              <Paintbrush className="h-3.5 w-3.5" />
            </ToolBtn>
            <Sep />
            <ToolBtn
              title="Bold"
              disabled={disabled}
              active={editor.isActive("bold")}
              onClick={() => editor.chain().focus().toggleBold().run()}
            >
              <Bold className="h-3.5 w-3.5" />
            </ToolBtn>
            <ToolBtn
              title="Italic"
              disabled={disabled}
              active={editor.isActive("italic")}
              onClick={() => editor.chain().focus().toggleItalic().run()}
            >
              <Italic className="h-3.5 w-3.5" />
            </ToolBtn>
            <ToolBtn
              title="Underline"
              disabled={disabled}
              active={editor.isActive("underline")}
              onClick={() => editor.chain().focus().toggleUnderline().run()}
            >
              <UnderlineIcon className="h-3.5 w-3.5" />
            </ToolBtn>
            <ToolBtn
              title="Strike"
              disabled={disabled}
              active={editor.isActive("strike")}
              onClick={() => editor.chain().focus().toggleStrike().run()}
            >
              <Strikethrough className="h-3.5 w-3.5" />
            </ToolBtn>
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
            >
              <RemoveFormatting className="h-3.5 w-3.5" />
            </ToolBtn>
            <Sep />
            <ToolBtn
              title="Align left"
              disabled={disabled}
              active={editor.isActive({ textAlign: "left" })}
              onClick={() => editor.chain().focus().setTextAlign("left").run()}
            >
              <AlignLeft className="h-3.5 w-3.5" />
            </ToolBtn>
            <ToolBtn
              title="Align center"
              disabled={disabled}
              active={editor.isActive({ textAlign: "center" })}
              onClick={() =>
                editor.chain().focus().setTextAlign("center").run()
              }
            >
              <AlignCenter className="h-3.5 w-3.5" />
            </ToolBtn>
            <ToolBtn
              title="Align right"
              disabled={disabled}
              active={editor.isActive({ textAlign: "right" })}
              onClick={() => editor.chain().focus().setTextAlign("right").run()}
            >
              <AlignRight className="h-3.5 w-3.5" />
            </ToolBtn>
            <ToolBtn
              title="Justify"
              disabled={disabled}
              active={editor.isActive({ textAlign: "justify" })}
              onClick={() =>
                editor.chain().focus().setTextAlign("justify").run()
              }
            >
              <AlignJustify className="h-3.5 w-3.5" />
            </ToolBtn>
            <ToolBtn
              title="Indent"
              disabled={disabled}
              onClick={() =>
                editor.chain().focus().sinkListItem("listItem").run() ||
                editor.commands.focus()
              }
            >
              <Indent className="h-3.5 w-3.5" />
            </ToolBtn>
            <ToolBtn
              title="Outdent"
              disabled={disabled}
              onClick={() =>
                editor.chain().focus().liftListItem("listItem").run()
              }
            >
              <Outdent className="h-3.5 w-3.5" />
            </ToolBtn>
            <ToolBtn
              title="Block quote"
              disabled={disabled}
              active={editor.isActive("blockquote")}
              onClick={() => editor.chain().focus().toggleBlockquote().run()}
            >
              <Quote className="h-3.5 w-3.5" />
            </ToolBtn>
          </>
        )}

        {tab === "lists" && (
          <>
            <ToolBtn
              title="Bullet list"
              disabled={disabled}
              active={editor.isActive("bulletList")}
              onClick={() => editor.chain().focus().toggleBulletList().run()}
            >
              <List className="h-3.5 w-3.5" />
            </ToolBtn>
            <ToolBtn
              title="Ordered list"
              disabled={disabled}
              active={editor.isActive("orderedList")}
              onClick={() => editor.chain().focus().toggleOrderedList().run()}
            >
              <ListOrdered className="h-3.5 w-3.5" />
            </ToolBtn>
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
              disabled={disabled}
              onClick={() =>
                editor.chain().focus().sinkListItem("listItem").run()
              }
            >
              <Indent className="h-3.5 w-3.5" />
            </ToolBtn>
            <ToolBtn
              title="Decrease nest"
              disabled={disabled}
              onClick={() =>
                editor.chain().focus().liftListItem("listItem").run()
              }
            >
              <Outdent className="h-3.5 w-3.5" />
            </ToolBtn>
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
              title="Insert table"
              disabled={disabled}
              onClick={() =>
                editor
                  .chain()
                  .focus()
                  .insertTable({ rows: 3, cols: 3, withHeaderRow: true })
                  .run()
              }
            >
              <TableIcon className="h-3.5 w-3.5" />
            </ToolBtn>
            <Button
              size="sm"
              variant="ghost"
              className="h-7 px-1.5 text-[11px]"
              disabled={disabled || !inTable}
              onClick={() => editor.chain().focus().addRowAfter().run()}
            >
              +Row
            </Button>
            <Button
              size="sm"
              variant="ghost"
              className="h-7 px-1.5 text-[11px]"
              disabled={disabled || !inTable}
              onClick={() => editor.chain().focus().deleteRow().run()}
            >
              −Row
            </Button>
            <Button
              size="sm"
              variant="ghost"
              className="h-7 px-1.5 text-[11px]"
              disabled={disabled || !inTable}
              onClick={() => editor.chain().focus().addColumnAfter().run()}
            >
              +Col
            </Button>
            <Button
              size="sm"
              variant="ghost"
              className="h-7 px-1.5 text-[11px]"
              disabled={disabled || !inTable}
              onClick={() => editor.chain().focus().deleteColumn().run()}
            >
              −Col
            </Button>
            <Button
              size="sm"
              variant="ghost"
              className="h-7 px-1.5 text-[11px]"
              disabled={disabled || !inTable}
              onClick={() => editor.chain().focus().toggleHeaderRow().run()}
            >
              Header
            </Button>
            <Button
              size="sm"
              variant="ghost"
              className="h-7 px-1.5 text-[11px]"
              disabled={disabled || !inTable}
              onClick={() => editor.chain().focus().deleteTable().run()}
            >
              Del table
            </Button>
          </>
        )}

        {tab === "insert" && (
          <>
            <ToolBtn
              title="Insert image"
              disabled={disabled}
              onClick={onInsertImage}
            >
              <ImageIcon className="h-3.5 w-3.5" />
            </ToolBtn>
            <Button
              size="sm"
              variant="ghost"
              className="h-7 px-2 text-xs"
              disabled={disabled}
              onClick={() =>
                editor.chain().focus().insertSceneBreak("minor").run()
              }
            >
              Break
            </Button>
            <Button
              size="sm"
              variant="ghost"
              className="h-7 px-2 text-xs"
              disabled={disabled}
              onClick={() => {
                editor.chain().focus().insertFootnote().run();
              }}
            >
              Note
            </Button>
            <Button
              size="sm"
              variant="ghost"
              className="h-7 px-2 text-xs"
              disabled={disabled}
              onClick={() => onInsertCrossRef?.()}
            >
              Cross-ref
            </Button>
            <Button
              size="sm"
              variant="ghost"
              className="h-7 px-2 text-xs"
              disabled={disabled}
              onClick={() => onInsertAnchor?.()}
            >
              Anchor
            </Button>
            <Button
              size="sm"
              variant="ghost"
              className="h-7 px-2 text-xs"
              disabled={disabled}
              title="Mark selected text as a comment (hover the highlight to read it)"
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
            >
              Comment
            </Button>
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
              disabled={disabled}
              active={editor.isActive("heading", { level: 1 })}
              onClick={() =>
                editor.chain().focus().setParagraphStyle("heading_1").run()
              }
            >
              <Heading1 className="h-3.5 w-3.5" />
            </ToolBtn>
            <ToolBtn
              title="Heading 2"
              disabled={disabled}
              active={editor.isActive("heading", { level: 2 })}
              onClick={() =>
                editor.chain().focus().setParagraphStyle("heading_2").run()
              }
            >
              <Heading2 className="h-3.5 w-3.5" />
            </ToolBtn>
            <ToolBtn
              title="Heading 3"
              disabled={disabled}
              active={editor.isActive("heading", { level: 3 })}
              onClick={() =>
                editor.chain().focus().setParagraphStyle("heading_3").run()
              }
            >
              <Heading3 className="h-3.5 w-3.5" />
            </ToolBtn>
          </>
        )}
      </div>
    </div>
  );
}
