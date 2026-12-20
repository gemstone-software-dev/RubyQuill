import { cn } from "@/lib/utils";

const rawIcons = import.meta.glob<string>("@/icons/*.svg", {
  eager: true,
  query: "?raw",
  import: "default",
});

const ICONS = Object.fromEntries(
  Object.entries(rawIcons).map(([path, svg]) => {
    const name = path.split("/").pop()?.replace(/\.svg$/, "") ?? "";
    return [name, svg];
  })
) as Record<string, string>;

export const ICON_NAMES = [
  "add",
  "add_column_left",
  "add_column_right",
  "add_comment",
  "add_link",
  "add_row_above",
  "add_row_below",
  "anchor",
  "apartment",
  "book_3",
  "bookmark",
  "brightness_auto",
  "call_split",
  "cell_merge",
  "chevron_right",
  "close",
  "cloud_upload",
  "custom_typography",
  "dark_mode",
  "delete",
  "description",
  "difference",
  "document_bookmark",
  "download",
  "edit",
  "expand_more",
  "folder",
  "folder_copy",
  "folder_open",
  "footprint",
  "format_align_center",
  "format_align_justify",
  "format_align_left",
  "format_align_right",
  "format_bold",
  "format_clear",
  "format_color_text",
  "format_h1",
  "format_h2",
  "format_h3",
  "format_indent_decrease",
  "format_indent_increase",
  "format_italic",
  "format_list_bulleted",
  "format_list_numbered",
  "format_quote",
  "format_strikethrough",
  "format_underlined",
  "help",
  "image",
  "info",
  "insert_page_break",
  "light_mode",
  "local_library",
  "menu_book",
  "note_add",
  "person",
  "public",
  "refresh",
  "remove",
  "right_panel_close",
  "right_panel_open",
  "save",
  "scrollable_header",
  "settings",
  "split_scene_2",
  "split_scene_down",
  "stacks",
  "table",
  "toggle_off",
  "toggle_on",
  "upload",
  "visibility",
  "visibility_off",
  "xref",
] as const;

export type IconName = (typeof ICON_NAMES)[number];

type Props = {
  name: IconName;
  className?: string;
};

/** Inline Material Symbols SVG; inherits currentColor from className/text color. */
export function Icon({ name, className }: Props) {
  const svg = ICONS[name];
  if (!svg) {
    throw new Error(`Missing icon: ${name}`);
  }
  return (
    <span
      aria-hidden
      className={cn(
        "inline-block shrink-0 [&>svg]:block [&>svg]:h-full [&>svg]:w-full",
        className
      )}
      dangerouslySetInnerHTML={{ __html: svg }}
    />
  );
}
