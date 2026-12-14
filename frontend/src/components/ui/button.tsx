import * as React from "react";
import { cn } from "@/lib/utils";

export interface ButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: "primary" | "secondary" | "outline" | "ghost" | "danger";
  size?: "sm" | "md" | "lg";
}

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant = "primary", size = "md", ...props }, ref) => {
    const variants: Record<string, string> = {
      primary:
        "bg-[#7C5CFF] text-white hover:bg-[#6946F5] border border-[#7C5CFF] shadow-[0_1px_2px_rgba(31,27,46,0.08)]",
      secondary:
        "bg-[#EDE9FE] text-[#4C2EC4] hover:bg-[#E2DCFD] border border-[#DDD6FE]",
      outline:
        "bg-[#FFFFFF] text-[#1F1B2E] hover:bg-[#FAFAF7] border border-[#ECE9F3] shadow-[0_1px_2px_rgba(31,27,46,0.03)]",
      ghost:
        "bg-transparent text-[#6B6880] hover:bg-[#EDE9FE]/50 hover:text-[#1F1B2E]",
      danger:
        "bg-[#FFE8DC] text-[#8F3412] hover:bg-[#FFD9C7] border border-[#F8CBB6]",
    };

    const sizes: Record<string, string> = {
      sm: "h-8 px-3 text-xs rounded-lg gap-1.5",
      md: "h-10 px-4 text-sm rounded-xl gap-2",
      lg: "h-11 px-5 text-sm rounded-xl gap-2",
    };

    return (
      <button
        ref={ref}
        className={cn(
          "inline-flex items-center justify-center font-medium transition-colors duration-150 cursor-pointer whitespace-nowrap disabled:opacity-50 disabled:cursor-not-allowed focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#7C5CFF] focus-visible:ring-offset-2 focus-visible:ring-offset-[#FAFAF7]",
          variants[variant],
          sizes[size],
          className
        )}
        {...props}
      />
    );
  }
);
Button.displayName = "Button";
