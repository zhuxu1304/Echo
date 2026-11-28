import type { BranchView } from "../types";

interface Props {
  branches: BranchView[];
  activeId: string;
  onSelect: (branchId: string) => void;
  disabled?: boolean;
}

export default function BranchTabs({ branches, activeId, onSelect, disabled = false }: Props) {
  return (
    <div className="branch-tabs" role="tablist">
      {branches.map((b) => (
        <button
          key={b.id}
          role="tab"
          aria-selected={b.id === activeId}
          className={b.id === activeId ? "branch active" : "branch"}
          disabled={disabled}
          onClick={() => onSelect(b.id)}
          title={b.forked_from_exchange_id ? "Forked branch" : "Original conversation"}
        >
          {b.forked_from_exchange_id ? "⑂ " : ""}
          {b.name}
        </button>
      ))}
    </div>
  );
}
