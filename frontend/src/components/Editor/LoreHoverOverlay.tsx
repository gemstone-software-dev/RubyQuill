import { useEffect, useMemo, useState } from "react";
import type { Editor } from "@tiptap/react";
import type { LoreCard } from "@/api/types";
import {
  HoverCard,
  HoverCardContent,
  HoverCardTrigger,
} from "@/components/ui/hover-card";

type Props = {
  editor: Editor;
  cards: LoreCard[];
};

type Anchor = {
  cardId: string;
  rect: DOMRect;
};

export function LoreHoverOverlay({ editor, cards }: Props) {
  const [anchor, setAnchor] = useState<Anchor | null>(null);
  const byId = useMemo(() => new Map(cards.map((c) => [c.id, c])), [cards]);
  const card = anchor ? byId.get(anchor.cardId) : null;

  useEffect(() => {
    const root = editor.view.dom;
    const onMove = (e: MouseEvent) => {
      const el = (e.target as HTMLElement | null)?.closest?.(
        ".rq-lore-hit"
      ) as HTMLElement | null;
      if (!el) {
        setAnchor(null);
        return;
      }
      const cardId = el.getAttribute("data-lore-id");
      if (!cardId) {
        setAnchor(null);
        return;
      }
      setAnchor({ cardId, rect: el.getBoundingClientRect() });
    };
    const onLeave = () => setAnchor(null);
    root.addEventListener("mousemove", onMove);
    root.addEventListener("mouseleave", onLeave);
    return () => {
      root.removeEventListener("mousemove", onMove);
      root.removeEventListener("mouseleave", onLeave);
    };
  }, [editor]);

  if (!anchor || !card) return null;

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
          <p className="font-display text-base text-ink-900">{card.name}</p>
          {(card.role || card.category) && (
            <p className="mt-0.5 text-xs text-ink-500">
              {[card.category, card.role].filter(Boolean).join(" · ")}
            </p>
          )}
          {card.glossary_blurb && (
            <p className="mt-2 text-sm leading-snug text-ink-700">
              {card.glossary_blurb}
            </p>
          )}
        </HoverCardContent>
      </HoverCard>
    </div>
  );
}
