import { useState } from "react";
import { Search, Command, ArrowRight } from "lucide-react";

interface CommandBarProps {
  onSubmit?: (query: string) => void;
  placeholder?: string;
}

export function CommandBar({ onSubmit, placeholder = "Ask J.A.R.V.I.S. anything..." }: CommandBarProps) {
  const [query, setQuery] = useState("");

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (query.trim() && onSubmit) {
      onSubmit(query);
      setQuery("");
    }
  };

  return (
    <form onSubmit={handleSubmit} className="relative">
      <div className="flex items-center bg-[#12121a]/80 backdrop-blur-xl border border-[rgba(255,255,255,0.06)] rounded-xl px-4 py-3 focus-within:border-[rgba(0,212,255,0.3)] transition-colors">
        <Search className="w-4 h-4 text-[#6b6b80] mr-3 shrink-0" />
        <input
          type="text"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder={placeholder}
          className="flex-1 bg-transparent text-[#e2e2ea] placeholder-[#4a4a5e] outline-none text-sm"
        />
        <div className="flex items-center gap-2 ml-3 shrink-0">
          <kbd className="hidden sm:inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-[rgba(255,255,255,0.04)] border border-[rgba(255,255,255,0.08)] text-[10px] text-[#6b6b80]">
            <Command className="w-2.5 h-2.5" /> K
          </kbd>
          <button
            type="submit"
            className="p-1.5 rounded-lg bg-[rgba(0,212,255,0.1)] text-[#00d4ff] hover:bg-[rgba(0,212,255,0.2)] transition-colors"
          >
            <ArrowRight className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>
    </form>
  );
}
