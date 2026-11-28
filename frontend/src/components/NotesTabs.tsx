import { useRef, type KeyboardEvent } from "react";

interface Props<T extends string> {
  tabs: readonly T[];
  labels: Record<T, string>;
  active: T;
  label: string;
  onChange: (tab: T) => void;
}

export const tabId = (tab: string) => `notes-tab-${tab}`;
export const panelId = (tab: string) => `notes-panel-${tab}`;

/**
 * ARIA tablist with a roving tabindex; selection follows focus (arrow keys,
 * Home/End). The list scrolls horizontally instead of wrapping.
 */
export default function NotesTabs<T extends string>({ tabs, labels, active, label, onChange }: Props<T>) {
  const refs = useRef(new Map<T, HTMLButtonElement>());

  const select = (tab: T) => {
    onChange(tab);
    const button = refs.current.get(tab);
    button?.focus();
    button?.scrollIntoView({ block: "nearest", inline: "nearest" });
  };

  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    const index = tabs.indexOf(active);
    const next: Record<string, number> = {
      ArrowRight: (index + 1) % tabs.length,
      ArrowLeft: (index - 1 + tabs.length) % tabs.length,
      Home: 0,
      End: tabs.length - 1,
    };
    if (!(event.key in next)) return;
    event.preventDefault();
    select(tabs[next[event.key]]);
  };

  return (
    <div className="notes-tabs" role="tablist" aria-label={label} onKeyDown={onKeyDown}>
      {tabs.map((tab) => (
        <button
          key={tab}
          ref={(el) => {
            if (el) refs.current.set(tab, el);
            else refs.current.delete(tab);
          }}
          type="button"
          role="tab"
          id={tabId(tab)}
          aria-selected={tab === active}
          tabIndex={tab === active ? 0 : -1}
          onClick={() => select(tab)}
        >
          {labels[tab]}
        </button>
      ))}
    </div>
  );
}
