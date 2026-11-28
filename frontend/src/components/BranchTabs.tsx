import type { BranchView } from "../types";

interface Props {
  branches: BranchView[];
  activeId: string;
  onSelect: (branchId: string) => void;
  disabled?: boolean;
}

export default function BranchTabs({ branches, activeId, onSelect, disabled = false }: Props) {
  if (branches.length < 2) return null;

  return (
    <div className="branch-tabs" role="group" aria-label="Consultation attempts">
      {branches.map((b) => (
        <button
          key={b.id}
          type="button"
          aria-pressed={b.id === activeId}
          className={b.id === activeId ? "branch active" : "branch"}
          disabled={disabled}
          onClick={() => onSelect(b.id)}
        >
          {b.forked_from_exchange_id ? b.name : "First attempt"}
        </button>
      ))}
    </div>
  );
}
