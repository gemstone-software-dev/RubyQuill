import { Node, mergeAttributes } from "@tiptap/core";
import {
  NodeViewWrapper,
  ReactNodeViewRenderer,
  type Editor,
  type NodeViewProps,
} from "@tiptap/react";
import { NodeSelection } from "@tiptap/pm/state";
import { encodeSlug } from "@/api/client";
import {
  imageDisplayUrl,
  imageNameFromRef,
  useImageDisplayMtimes,
} from "@/lib/imageDisplay";

export type FigureAlign = "left" | "center" | "right";

export const DEFAULT_FIGURE_ALIGN: FigureAlign = "center";
export const DEFAULT_FIGURE_WIDTH = "90%";
export const MIN_FIGURE_WIDTH_PCT = 10;
export const MAX_FIGURE_WIDTH_PCT = 100;

export type FigureOptions = {
  projectSlug: string;
  onRequestEdit?: (pos: number) => void;
};

/** Map stored manuscript image paths to a browser-loadable editor URL. */
export function resolveEditorFigureSrc(src: string, projectSlug: string): string {
  const raw = (src || "").trim();
  if (!raw) return raw;
  if (
    raw.startsWith("/api/") ||
    raw.startsWith("http://") ||
    raw.startsWith("https://") ||
    raw.startsWith("blob:") ||
    raw.startsWith("data:")
  ) {
    return raw;
  }
  let name = "";
  if (raw.startsWith("assets/images/")) {
    name = raw.slice("assets/images/".length);
  } else if (raw.includes("/assets/images/")) {
    name = raw.slice(raw.lastIndexOf("/") + 1);
  }
  name = name.split("?")[0].split("#")[0];
  if (!name || !projectSlug) return raw;
  try {
    name = decodeURIComponent(name);
  } catch {
    /* keep raw name */
  }
  return `/api/projects/${encodeSlug(projectSlug)}/assets/images/${encodeURIComponent(name)}`;
}

export type FigureAttrs = {
  src: string;
  alt: string;
  caption: string;
  align: FigureAlign;
  width: string | null;
};

export function normalizeFigureAlign(value: unknown): FigureAlign {
  return value === "left" || value === "right" || value === "center"
    ? value
    : DEFAULT_FIGURE_ALIGN;
}

export function normalizeFigureWidth(value: unknown): string {
  if (value == null || value === "") return DEFAULT_FIGURE_WIDTH;
  const raw = String(value).trim();
  const numeric = raw.endsWith("%") ? Number(raw.slice(0, -1)) : Number(raw);
  if (!Number.isFinite(numeric)) return DEFAULT_FIGURE_WIDTH;
  const clamped = Math.min(
    MAX_FIGURE_WIDTH_PCT,
    Math.max(MIN_FIGURE_WIDTH_PCT, Math.round(numeric))
  );
  return `${clamped}%`;
}

export function figureWidthPercent(value: unknown): number {
  return Number(normalizeFigureWidth(value).slice(0, -1));
}

export function figureSelection(
  editor: Editor
): { pos: number; attrs: FigureAttrs } | null {
  const { selection } = editor.state;
  if (selection instanceof NodeSelection && selection.node.type.name === "figure") {
    return {
      pos: selection.from,
      attrs: selection.node.attrs as FigureAttrs,
    };
  }
  return null;
}

declare module "@tiptap/core" {
  interface Commands<ReturnType> {
    figure: {
      insertFigure: (attrs: Partial<FigureAttrs>) => ReturnType;
      updateFigure: (attrs: Partial<FigureAttrs>) => ReturnType;
      updateFigureAt: (pos: number, attrs: Partial<FigureAttrs>) => ReturnType;
    };
  }
}

function FigureView({
  node,
  updateAttributes,
  selected,
  extension,
  getPos,
  editor,
}: NodeViewProps) {
  const { src, alt, caption, align, width } = node.attrs as FigureAttrs;
  const projectSlug =
    (extension.options as FigureOptions | undefined)?.projectSlug || "";
  const mtimes = useImageDisplayMtimes();
  const resolved = resolveEditorFigureSrc(src, projectSlug);
  const figureName = imageNameFromRef(src) || imageNameFromRef(resolved);
  const displaySrc = imageDisplayUrl(resolved, mtimes[figureName], figureName);
  const figureAlign = normalizeFigureAlign(align);
  const figureWidth = normalizeFigureWidth(width);
  const requestEdit = (extension.options as FigureOptions | undefined)
    ?.onRequestEdit;

  return (
    <NodeViewWrapper
      as="span"
      className={`rq-figure rq-figure-${figureAlign}${selected ? " is-selected" : ""}`}
      data-align={figureAlign}
      data-width={figureWidth}
    >
      <img
        src={displaySrc}
        alt={alt || ""}
        draggable={false}
        style={{ width: figureWidth, height: "auto" }}
        onDoubleClick={(event) => {
          event.preventDefault();
          event.stopPropagation();
          const pos = getPos();
          if (typeof pos === "number") requestEdit?.(pos);
        }}
      />
      <input
        className="rq-figure-caption"
        value={caption || ""}
        placeholder="Caption"
        readOnly={!editor.isEditable}
        onChange={(e) => updateAttributes({ caption: e.target.value })}
      />
    </NodeViewWrapper>
  );
}

export const Figure = Node.create<FigureOptions>({
  name: "figure",
  group: "inline",
  inline: true,
  atom: true,
  draggable: true,

  addOptions() {
    return {
      projectSlug: "",
    };
  },

  addAttributes() {
    return {
      src: { default: "" },
      alt: { default: "" },
      caption: { default: "" },
      align: { default: DEFAULT_FIGURE_ALIGN },
      width: { default: DEFAULT_FIGURE_WIDTH },
    };
  },

  parseHTML() {
    return [
      {
        tag: "span[data-rq-figure]",
        getAttrs: (el) => {
          const node = el as HTMLElement;
          const img = node.querySelector("img");
          return {
            src: img?.getAttribute("src") || node.getAttribute("data-src") || "",
            alt: img?.getAttribute("alt") || "",
            caption:
              node.querySelector("[data-rq-caption]")?.textContent ||
              node.getAttribute("data-caption") ||
              "",
            align: normalizeFigureAlign(node.getAttribute("data-align")),
            width: normalizeFigureWidth(
              node.getAttribute("data-width") || img?.style.width || null
            ),
          };
        },
      },
      {
        tag: "img[src]",
        getAttrs: (el) => {
          const img = el as HTMLImageElement;
          return {
            src: img.getAttribute("src"),
            alt: img.getAttribute("alt") || "",
            caption: img.getAttribute("title") || "",
            align: DEFAULT_FIGURE_ALIGN,
            width: normalizeFigureWidth(img.style.width || null),
          };
        },
      },
    ];
  },

  renderHTML({ HTMLAttributes }) {
    const { src, alt, caption, align, width } = HTMLAttributes as FigureAttrs &
      Record<string, unknown>;
    const figureAlign = normalizeFigureAlign(align);
    const figureWidth = normalizeFigureWidth(width);
    return [
      "span",
      mergeAttributes({
        "data-rq-figure": "",
        "data-align": figureAlign,
        "data-width": figureWidth,
        "data-caption": caption || undefined,
        class: `rq-figure rq-figure-${figureAlign}`,
      }),
      [
        "img",
        {
          src,
          alt: alt || "",
          style: `width: ${figureWidth}; height: auto;`,
        },
      ],
      ["span", { "data-rq-caption": "" }, caption || ""],
    ];
  },

  addNodeView() {
    return ReactNodeViewRenderer(FigureView);
  },

  addCommands() {
    return {
      insertFigure:
        (attrs) =>
        ({ commands }) =>
          commands.insertContent({
            type: this.name,
            attrs: {
              src: attrs.src || "",
              alt: attrs.alt || "",
              caption: attrs.caption || "",
              align: normalizeFigureAlign(attrs.align),
              width: normalizeFigureWidth(attrs.width),
            },
          }),
      updateFigure:
        (attrs) =>
        ({ commands }) =>
          commands.updateAttributes(this.name, {
            ...attrs,
            ...(attrs.align != null
              ? { align: normalizeFigureAlign(attrs.align) }
              : {}),
            ...(attrs.width !== undefined
              ? { width: normalizeFigureWidth(attrs.width) }
              : {}),
          }),
      updateFigureAt:
        (pos, attrs) =>
        ({ tr, state, dispatch }) => {
          const node = state.doc.nodeAt(pos);
          if (!node || node.type.name !== "figure") return false;
          if (dispatch) {
            tr.setNodeMarkup(pos, undefined, {
              ...node.attrs,
              ...attrs,
              align: normalizeFigureAlign(attrs.align ?? node.attrs.align),
              width: normalizeFigureWidth(
                attrs.width !== undefined ? attrs.width : node.attrs.width
              ),
            });
          }
          return true;
        },
    };
  },
});
