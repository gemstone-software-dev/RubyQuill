import type { Editor } from "@tiptap/core";
import { api } from "@/api/client";
import type { Annotation } from "@/api/types";
import {
  annotationIdAtPos,
  getAnnotationHighlights,
  reattachAnnotations,
  setAnnotationHighlights,
} from "@/components/Editor/extensions/annotationHighlight";

const CONTEXT = 24;

function surrounding(
  editor: Editor,
  from: number,
  to: number
): { quote: string; prefix: string; suffix: string } {
  const quote = editor.state.doc.textBetween(from, to);
  const prefix = editor.state.doc.textBetween(
    Math.max(0, from - CONTEXT),
    from
  );
  const suffix = editor.state.doc.textBetween(
    to,
    Math.min(editor.state.doc.content.size, to + CONTEXT)
  );
  return { quote, prefix, suffix };
}

export async function loadSceneAnnotations(
  editor: Editor,
  projectSlug: string,
  sceneId: string
): Promise<Annotation[]> {
  const res = await api.listAnnotations(projectSlug, sceneId);
  const items = reattachAnnotations(editor.state.doc, res.annotations);
  setAnnotationHighlights(editor, items);
  return res.annotations;
}

export async function createCommentFromSelection(
  editor: Editor,
  projectSlug: string,
  sceneId: string,
  body: string
): Promise<Annotation | null> {
  const { from, to, empty } = editor.state.selection;
  if (empty || to <= from) return null;
  const { quote, prefix, suffix } = surrounding(editor, from, to);
  const res = await api.createAnnotation(projectSlug, sceneId, {
    body,
    from,
    to,
    quote,
    prefix,
    suffix,
  });
  const items = [
    ...getAnnotationHighlights(editor).filter((i) => i.id !== res.annotation.id),
    {
      id: res.annotation.id,
      body: res.annotation.body,
      from,
      to,
      quote,
    },
  ];
  setAnnotationHighlights(editor, items);
  return res.annotation;
}

export async function removeCommentAtSelection(
  editor: Editor,
  projectSlug: string
): Promise<boolean> {
  const { from, to, empty } = editor.state.selection;
  const pos = empty ? from : Math.floor((from + to) / 2);
  let id = annotationIdAtPos(editor, pos);
  if (!id && !empty) {
    // Any annotation overlapping the selection
    const hit = getAnnotationHighlights(editor).find(
      (i) => !i.orphan && i.from < to && i.to > from
    );
    id = hit?.id ?? null;
  }
  if (!id) return false;
  await api.deleteAnnotation(projectSlug, id);
  setAnnotationHighlights(
    editor,
    getAnnotationHighlights(editor).filter((i) => i.id !== id)
  );
  return true;
}
