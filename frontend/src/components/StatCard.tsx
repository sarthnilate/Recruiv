import { cn } from "@/lib/utils";

interface StatCardProps {
  label: string;
  value: number | string;
  icon: React.ReactNode;
  tone?: "lavender" | "mint" | "peach" | "surface";
  hint?: string;
}

export function StatCard({
  label,
  value,
  icon,
  tone = "surface",
  hint,
}: StatCardProps) {
  const toneStyles: Record<string, string> = {
    lavender: "bg-[#EDE9FE]/55 border-[#DDD6FE]",
    mint: "bg-[#DDF5E8]/65 border-[#C2EAD4]",
    peach: "bg-[#FFE8DC]/65 border-[#F8CBB6]",
    surface: "bg-[#FFFFFF] border-[#ECE9F3]",
  };

  return (
    <div
      className={cn(
        "rounded-2xl border p-4 shadow-[0_1px_2px_rgba(31,27,46,0.03)]",
        toneStyles[tone]
      )}
    >
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-medium text-[#6B6880]">{label}</span>
        <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-[#FFFFFF] border border-[#ECE9F3] text-[#7C5CFF]">
          {icon}
        </span>
      </div>
      <p className="mt-2.5 text-2xl font-bold tracking-tight text-[#1F1B2E]">
        {value}
      </p>
      {hint && <p className="mt-1 text-[11px] text-[#6B6880]">{hint}</p>}
    </div>
  );
}
