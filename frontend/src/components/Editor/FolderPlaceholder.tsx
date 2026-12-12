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
        Edit {label.toLowerCase()} metadata in the inspector. A continuous{" "}
        {kind === "chapter" ? "chapter" : "section"} edit mode is planned for a
        later release.
      </p>
      {onOpenFirstScene ? (
        <Button size="sm" variant="outline" onClick={onOpenFirstScene}>
          Open first scene
        </Button>
      ) : null}
    </div>
  );
}
