import { AlertCircle, CheckCircle2, Info } from "lucide-react";
import { cn } from "@/lib/utils";

interface AccessBannerProps {
  tone?: "info" | "warning" | "success";
  title?: string;
  message: string;
  action?: React.ReactNode;
  className?: string;
}

export function AccessBanner({
  tone = "info",
  title,
  message,
  action,
  className,
}: AccessBannerProps) {
  const styles: Record<string, string> = {
    info: "bg-[#EDE9FE]/50 border-[#DDD6FE] text-[#1F1B2E]",
    warning: "bg-[#FFE8DC]/75 border-[#F8CBB6] text-[#5C1F08]",
    success: "bg-[#DDF5E8]/80 border-[#BEEAD2] text-[#145A38]",
  };

  const Icon =
    tone === "warning"
      ? AlertCircle
      : tone === "success"
        ? CheckCircle2
        : Info;

  return (
    <div
      role={tone === "warning" ? "alert" : "status"}
      className={cn(
        "flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between rounded-2xl border px-4 py-3 text-xs",
        styles[tone],
        className
      )}
    >
      <div className="flex items-start gap-2.5">
        <Icon className="h-4 w-4 shrink-0 mt-0.5" aria-hidden="true" />
        <div>
          {title && <p className="font-semibold">{title}</p>}
          <p className="leading-relaxed opacity-90">{message}</p>
        </div>
      </div>
      {action && <div className="shrink-0">{action}</div>}
    </div>
  );
}
