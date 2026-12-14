import * as React from "react";
import { cn } from "@/lib/utils";

interface BadgeProps extends React.HTMLAttributes<HTMLSpanElement> {
  tone?: "lavender" | "mint" | "peach" | "neutral";
}

export function Badge({
  className,
  tone = "neutral",
  ...props
}: BadgeProps) {
  const tones: Record<string, string> = {
    lavender: "bg-[#EDE9FE] text-[#4C2EC4] border-[#DDD6FE]",
    mint: "bg-[#DDF5E8] text-[#145A38] border-[#BEEAD2]",
    peach: "bg-[#FFE8DC] text-[#8F3412] border-[#F8CBB6]",
    neutral: "bg-[#FAFAF7] text-[#6B6880] border-[#ECE9F3]",
  };

  return (
    <span
      className={cn(
        "inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium",
        tones[tone],
        className
      )}
      {...props}
    />
  );
}
