import React, { useState, useId } from 'react';
import { ChevronDown } from 'lucide-react';

export interface DisclosureProps {
  title: React.ReactNode;
  children: React.ReactNode;
  defaultOpen?: boolean;
  open?: boolean;
  onOpenChange?: (open: boolean) => void;
  className?: string;
  buttonClassName?: string;
  contentClassName?: string;
  id?: string;
}

export const Disclosure: React.FC<DisclosureProps> = ({
  title,
  children,
  defaultOpen = false,
  open: controlledOpen,
  onOpenChange,
  className = '',
  buttonClassName = '',
  contentClassName = '',
  id,
}) => {
  const generatedId = useId();
  const contentId = id || `disclosure-${generatedId}`;
  const [uncontrolledOpen, setUncontrolledOpen] = useState(defaultOpen);

  const isControlled = controlledOpen !== undefined;
  const isOpen = isControlled ? controlledOpen : uncontrolledOpen;

  const toggle = () => {
    const next = !isOpen;
    if (!isControlled) {
      setUncontrolledOpen(next);
    }
    onOpenChange?.(next);
  };

  return (
    <div className={`w-full ${className}`}>
      <button
        type="button"
        aria-expanded={isOpen}
        aria-controls={contentId}
        onClick={toggle}
        className={`flex items-center justify-between w-full min-h-[44px] py-2.5 px-3 -mx-3 rounded-button text-body font-medium text-fg hover:bg-hover transition-colors duration-150 ease-out focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-300 focus-visible:ring-offset-2 focus-visible:ring-offset-bg ${buttonClassName}`}
      >
        <span>{title}</span>
        <ChevronDown
          className={`w-4 h-4 text-muted transition-transform duration-150 ease-out motion-reduce:transition-none shrink-0 ml-2 ${
            isOpen ? 'rotate-180' : ''
          }`}
          strokeWidth={1.5}
          aria-hidden="true"
        />
      </button>
      {isOpen && (
        <div
          id={contentId}
          className={`pt-2 transition-opacity duration-150 ease-out motion-reduce:transition-none ${contentClassName}`}
        >
          {children}
        </div>
      )}
    </div>
  );
};
