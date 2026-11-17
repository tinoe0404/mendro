import React, { useState, useRef } from 'react';

export interface TabItem {
  id: string;
  label: string;
  content: React.ReactNode;
  disabled?: boolean;
}

export interface TabsProps {
  items: TabItem[];
  defaultTab?: string;
  activeTab?: string;
  onChange?: (id: string) => void;
  className?: string;
}

export const Tabs: React.FC<TabsProps> = ({
  items,
  defaultTab,
  activeTab: controlledTab,
  onChange,
  className = '',
}) => {
  const [internalTab, setInternalTab] = useState<string>(
    defaultTab || items[0]?.id || ''
  );
  const tabRefs = useRef<(HTMLButtonElement | null)[]>([]);

  const activeTab = controlledTab !== undefined ? controlledTab : internalTab;

  const handleSelect = (id: string) => {
    setInternalTab(id);
    onChange?.(id);
  };

  const handleKeyDown = (e: React.KeyboardEvent, index: number) => {
    const enabledIndices = items
      .map((item, idx) => (!item.disabled ? idx : -1))
      .filter((idx) => idx !== -1);

    const currentPos = enabledIndices.indexOf(index);
    if (currentPos === -1) return;

    let nextIndex = -1;

    if (e.key === 'ArrowRight') {
      e.preventDefault();
      nextIndex =
        enabledIndices[(currentPos + 1) % enabledIndices.length];
    } else if (e.key === 'ArrowLeft') {
      e.preventDefault();
      nextIndex =
        enabledIndices[
          (currentPos - 1 + enabledIndices.length) % enabledIndices.length
        ];
    } else if (e.key === 'Home') {
      e.preventDefault();
      nextIndex = enabledIndices[0];
    } else if (e.key === 'End') {
      e.preventDefault();
      nextIndex = enabledIndices[enabledIndices.length - 1];
    }

    if (nextIndex !== -1 && items[nextIndex]) {
      const nextTab = items[nextIndex];
      handleSelect(nextTab.id);
      tabRefs.current[nextIndex]?.focus();
    }
  };

  const activeItem = items.find((item) => item.id === activeTab);

  return (
    <div className={`w-full ${className}`}>
      <div
        role="tablist"
        aria-orientation="horizontal"
        className="flex items-center gap-2 border-b border-border pb-px"
      >
        {items.map((item, index) => {
          const isActive = item.id === activeTab;
          return (
            <button
              key={item.id}
              ref={(el) => {
                tabRefs.current[index] = el;
              }}
              role="tab"
              id={`tab-${item.id}`}
              aria-controls={`panel-${item.id}`}
              aria-selected={isActive}
              tabIndex={isActive ? 0 : -1}
              disabled={item.disabled}
              onClick={() => handleSelect(item.id)}
              onKeyDown={(e) => handleKeyDown(e, index)}
              className={`px-4 py-2 min-h-[44px] inline-flex items-center text-body font-medium transition-colors duration-150 ease-out border-b-2 -mb-px focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-300 focus-visible:ring-offset-2 focus-visible:ring-offset-bg disabled:opacity-50 disabled:pointer-events-none ${
                isActive
                  ? 'border-fg text-fg'
                  : 'border-transparent text-muted hover:text-fg hover:border-border'
              }`}
            >
              {item.label}
            </button>
          );
        })}
      </div>

      {activeItem && (
        <div
          role="tabpanel"
          id={`panel-${activeItem.id}`}
          aria-labelledby={`tab-${activeItem.id}`}
          className="pt-4 focus-visible:outline-none"
        >
          {activeItem.content}
        </div>
      )}
    </div>
  );
};

