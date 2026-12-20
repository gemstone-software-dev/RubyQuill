import { Button } from "@/components/ui/button";

type Props = {
  kind: "section" | "chapter";
  title: string;
  onOpenFirstScene?: () => void;
};

export function FolderPlaceholder({ kind, title, onOpenFirstScene }: Props) {
  const label = kind === "section" ? "Section" : "Chapter";
  return (
    <div className="flex h-full flex-col items-center justify-center gap-3 bg-paper px-8 text-center">
      <p className="font-display text-2xl text-ink-900">{title || label}</p>
      <p className="max-w-md text-sm text-ink-500">
        {kind === "chapter"
          ? "Edit chapter metadata in the inspector, or open Chapter Edit from the header Chapter icon or the binder Edit Chapter action."
          : "Edit section metadata in the inspector. Open the first scene to start writing."}
      </p>
      {onOpenFirstScene ? (
        <Button size="sm" variant="outline" onClick={onOpenFirstScene}>
          Open first scene
        </Button>
      ) : null}
    </div>
  );
}
