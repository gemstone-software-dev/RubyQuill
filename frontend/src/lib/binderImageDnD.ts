/** Native drag payload for binder Images → scene editor. */
export const RQ_IMAGE_MIME = "application/x-rubyquill-image";

export type BinderImagePayload = {
  url: string;
  name: string;
  path: string;
};

export function setImageDragData(
  dt: DataTransfer,
  image: BinderImagePayload
): void {
  // Custom MIME only — do not set text/plain or text/uri-list, or
  // ProseMirror's default drop pastes the URL as prose text.
  dt.setData(RQ_IMAGE_MIME, JSON.stringify(image));
  dt.effectAllowed = "copy";
}

export function readImageDragData(dt: DataTransfer): BinderImagePayload | null {
  const raw = dt.getData(RQ_IMAGE_MIME);
  if (raw) {
    try {
      const parsed = JSON.parse(raw) as BinderImagePayload;
      if (parsed?.url && parsed?.name) return parsed;
    } catch {
      /* fall through */
    }
  }
  const uri = dt.getData("text/uri-list") || dt.getData("text/plain");
  if (uri && /\/api\/projects\/.+\/assets\/images\//.test(uri)) {
    const name = decodeURIComponent(uri.split("/").pop() || "image");
    return { url: uri.trim(), name, path: "" };
  }
  return null;
}
