import { Icon } from "@/components/ui/Icon";
import { openHelp, type HelpTopic } from "@/lib/help";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

type Props = {
  topic: HelpTopic;
  title?: string;
  className?: string;
  /** Prefer sm text button in dense dialog headers. */
  size?: "icon" | "sm";
};

export function HelpButton({
  topic,
  title = "Help",
  className,
  size = "icon",
}: Props) {
  return (
    <Button
      type="button"
      size={size}
      variant="ghost"
      title={title}
      aria-label={title}
      className={cn(size === "sm" && "gap-1 px-2", className)}
      onClick={() => openHelp(topic)}
    >
      <Icon
        name="help"
        className={size === "sm" ? "h-4 w-4" : "h-[22px] w-[22px]"}
      />
      {size === "sm" ? <span className="text-xs">Help</span> : null}
    </Button>
  );
}
