import { cn } from "@/lib/utils";

interface SourceChipProps {
  sourceRef?: "post" | "author_profile" | "user_provided" | `comment:${number}`;
  label?: string;
  className?: string;
}

export function SourceChip({
  sourceRef = "user_provided",
  label,
  className,
}: SourceChipProps) {
  const display =
    label ||
    (sourceRef === "post"
      ? "post"
      : sourceRef === "author_profile"
        ? "author_profile"
        : sourceRef === "user_provided"
          ? "user_provided"
          : sourceRef);

  return (
    <span
      className={cn(
        "inline-flex items-center rounded-md border border-[#ECE9F3] bg-[#FAFAF7] px-2 py-0.5 font-mono text-[11px] font-medium text-[#6B6880]",
        className
      )}
      title={`Source reference: ${display}`}
    >
      {display}
    </span>
  );
}
