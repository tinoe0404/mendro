import React from 'react';
import { PRIVACY_LINE } from '@/lib/remoteText';

export interface PrivacyFooterProps {
  className?: string;
}

export const PrivacyFooter: React.FC<PrivacyFooterProps> = ({ className = '' }) => {
  return (
    <footer
      aria-label="Privacy notice"
      className={`mt-12 pt-6 border-t border-border text-center ${className}`.trim()}
    >
      <p className="text-caption text-muted select-none">{PRIVACY_LINE}</p>
    </footer>
  );
};
