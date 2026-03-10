interface StatusChipProps {
  label: string;
  status: "active" | "idle" | "warning" | "error" | "success";
  pulse?: boolean;
}

const statusStyles = {
  active: "bg-[rgba(0,212,255,0.12)] text-[#00d4ff] border-[rgba(0,212,255,0.2)]",
  idle: "bg-[rgba(255,255,255,0.04)] text-[#6b6b80] border-[rgba(255,255,255,0.08)]",
  warning: "bg-[rgba(255,184,0,0.12)] text-[#ffb800] border-[rgba(255,184,0,0.2)]",
  error: "bg-[rgba(255,59,92,0.12)] text-[#ff3b5c] border-[rgba(255,59,92,0.2)]",
  success: "bg-[rgba(0,230,118,0.12)] text-[#00e676] border-[rgba(0,230,118,0.2)]",
};

const dotColors = {
  active: "bg-[#00d4ff]",
  idle: "bg-[#6b6b80]",
  warning: "bg-[#ffb800]",
  error: "bg-[#ff3b5c]",
  success: "bg-[#00e676]",
};

export function StatusChip({ label, status, pulse = false }: StatusChipProps) {
  return (
    <span className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border text-xs ${statusStyles[status]}`}>
      <span className="relative flex h-1.5 w-1.5">
        {pulse && (
          <span className={`animate-ping absolute inline-flex h-full w-full rounded-full opacity-75 ${dotColors[status]}`} />
        )}
        <span className={`relative inline-flex rounded-full h-1.5 w-1.5 ${dotColors[status]}`} />
      </span>
      {label}
    </span>
  );
}
