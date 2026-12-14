import { cn } from "@/lib/utils";

interface EmptyStateProps {
  icon: React.ReactNode;
  title: string;
  description: string;
  action?: React.ReactNode;
  className?: string;
}

export function EmptyState({
  icon,
  title,
  description,
  action,
  className,
}: EmptyStateProps) {
  return (
    <div
      className={cn(
        "flex flex-col items-center justify-center rounded-2xl border border-dashed border-[#ECE9F3] bg-[#FFFFFF] px-6 py-12 text-center",
        className
      )}
    >
      <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-[#EDE9FE] text-[#4C2EC4]">
        {icon}
      </div>
      <h2 className="mt-3.5 text-sm font-semibold text-[#1F1B2E]">{title}</h2>
      <p className="mt-1 max-w-md text-xs leading-relaxed text-[#6B6880]">
        {description}
      </p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}
