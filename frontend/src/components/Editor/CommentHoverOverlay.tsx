import { useEffect, useState } from "react";
import type { Editor } from "@tiptap/react";
import {
  HoverCard,
  HoverCardContent,
  HoverCardTrigger,
} from "@/components/ui/hover-card";
import { getAnnotationHighlights } from "./extensions/annotationHighlight";

type Props = {
  editor: Editor;
};

type Anchor = {
  note: string;
  rect: DOMRect;
};

export function CommentHoverOverlay({ editor }: Props) {
  const [anchor, setAnchor] = useState<Anchor | null>(null);

  useEffect(() => {
    const root = editor.view.dom;
    const onMove = (e: MouseEvent) => {
      const el = (e.target as HTMLElement | null)?.closest?.(
        "[data-annotation-id], mark.rq-comment, .rq-comment"
      ) as HTMLElement | null;
      if (!el) {
        setAnchor(null);
        return;
      }
      const id = el.getAttribute("data-annotation-id");
      let note = (el.getAttribute("title") || "").trim();
      if (id) {
        const hit = getAnnotationHighlights(editor).find((a) => a.id === id);
        if (hit?.body) note = hit.body;
      }
      if (!note) {
        setAnchor(null);
        return;
      }
      setAnchor({ note, rect: el.getBoundingClientRect() });
    };
    const onLeave = () => setAnchor(null);
    root.addEventListener("mousemove", onMove);
    root.addEventListener("mouseleave", onLeave);
    return () => {
      root.removeEventListener("mousemove", onMove);
      root.removeEventListener("mouseleave", onLeave);
    };
  }, [editor]);

  if (!anchor) return null;

  return (
    <div
      className="pointer-events-none fixed z-40"
      style={{
        top: anchor.rect.bottom + window.scrollY,
        left: anchor.rect.left + window.scrollX,
        width: Math.max(anchor.rect.width, 8),
        height: 1,
      }}
    >
      <HoverCard open>
        <HoverCardTrigger asChild>
          <span className="block h-px w-full" />
        </HoverCardTrigger>
        <HoverCardContent
          side="bottom"
          align="start"
          className="pointer-events-auto"
        >
          <p className="text-[10px] font-medium uppercase tracking-wide text-ink-500">
            Comment
          </p>
          <p className="mt-1 whitespace-pre-wrap text-sm leading-snug text-ink-800">
            {anchor.note}
          </p>
        </HoverCardContent>
      </HoverCard>
    </div>
  );
}
