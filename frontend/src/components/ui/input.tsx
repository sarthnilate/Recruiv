import * as React from "react";
import { cn } from "@/lib/utils";

export const Input = React.forwardRef<
  HTMLInputElement,
  React.InputHTMLAttributes<HTMLInputElement>
>(({ className, ...props }, ref) => {
  return (
    <input
      ref={ref}
      className={cn(
        "w-full h-10 rounded-xl border border-[#ECE9F3] bg-[#FFFFFF] px-3.5 text-sm text-[#1F1B2E] placeholder:text-[#6B6880]/75 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#7C5CFF] focus-visible:border-[#7C5CFF] transition-colors",
        className
      )}
      {...props}
    />
  );
});
Input.displayName = "Input";

export const Textarea = React.forwardRef<
  HTMLTextAreaElement,
  React.TextareaHTMLAttributes<HTMLTextAreaElement>
>(({ className, ...props }, ref) => {
  return (
    <textarea
      ref={ref}
      className={cn(
        "w-full rounded-xl border border-[#ECE9F3] bg-[#FFFFFF] px-3.5 py-2.5 text-sm text-[#1F1B2E] placeholder:text-[#6B6880]/75 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#7C5CFF] focus-visible:border-[#7C5CFF] transition-colors",
        className
      )}
      {...props}
    />
  );
});
Textarea.displayName = "Textarea";
