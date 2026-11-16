import React, { useId } from 'react';

export interface SwitchProps {
  id?: string;
  checked: boolean;
  onCheckedChange: (checked: boolean) => void;
  label: React.ReactNode;
  description?: React.ReactNode;
  disabled?: boolean;
  className?: string;
}

export const Switch: React.FC<SwitchProps> = ({
  id,
  checked,
  onCheckedChange,
  label,
  description,
  disabled = false,
  className = '',
}) => {
  const generatedId = useId();
  const switchId = id || generatedId;
  const descId = `${switchId}-desc`;

  const handleKeyDown = (e: React.KeyboardEvent<HTMLButtonElement>) => {
    if (e.key === ' ' || e.key === 'Enter') {
      e.preventDefault();
      if (!disabled) {
        onCheckedChange(!checked);
      }
    }
  };

  return (
    <div className={`flex items-start justify-between gap-4 py-1 ${className}`}>
      <div className="flex flex-col">
        <label
          htmlFor={switchId}
          className={`text-body font-medium select-none ${
            disabled ? 'opacity-50 cursor-not-allowed' : 'text-fg cursor-pointer'
          }`}
        >
          {label}
        </label>
        {description && (
          <span
            id={descId}
            className={`text-caption mt-0.5 select-none ${
              disabled ? 'opacity-40' : 'text-muted'
            }`}
          >
            {description}
          </span>
        )}
      </div>

      <button
        id={switchId}
        type="button"
        role="switch"
        aria-checked={checked}
        aria-describedby={description ? descId : undefined}
        disabled={disabled}
        onClick={() => {
          if (!disabled) {
            onCheckedChange(!checked);
          }
        }}
        onKeyDown={handleKeyDown}
        className="relative inline-flex items-center justify-center min-h-[44px] min-w-[44px] p-1 rounded-btn focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-300 focus-visible:ring-offset-2 focus-visible:ring-offset-bg disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer shrink-0"
      >
        <span
          className={`inline-flex items-center h-6 w-11 rounded-full p-0.5 transition-colors duration-150 ease-out motion-reduce:transition-none ${
            checked ? 'bg-fg' : 'bg-border'
          }`}
        >
          <span
            className={`block w-5 h-5 rounded-full bg-bg shadow-sm transition-transform duration-150 ease-out motion-reduce:transition-none ${
              checked ? 'translate-x-5' : 'translate-x-0'
            }`}
          />
        </span>
      </button>
    </div>
  );
};
