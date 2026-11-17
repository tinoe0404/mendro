import { describe, it, expect } from 'vitest';
import React from 'react';
import { render } from '@testing-library/react';
import { Button } from '@/components/ui/Button';
import { Switch } from '@/components/ui/Switch';
import { Tabs } from '@/components/ui/Tabs';
import { Select } from '@/components/ui/Select';
import { Disclosure } from '@/components/ui/Disclosure';
import { Table, TableRow } from '@/components/ui/Table';

describe('Responsive and touch-target compliance tests', () => {
  describe('Touch target sizing (minimum 44px)', () => {
    it('Button has min-height 44px class for touch compliance', () => {
      const { container } = render(<Button size="md">Click me</Button>);
      const btn = container.querySelector('button');
      expect(btn?.className).toContain('min-h-[44px]');
    });

    it('Switch component has min-height and min-width 44px touch targets', () => {
      const { container } = render(
        <Switch checked={false} onCheckedChange={() => {}} label="Setting toggle" />
      );
      const switchBtn = container.querySelector('button[role="switch"]');
      expect(switchBtn?.className).toContain('min-h-[44px]');
      expect(switchBtn?.className).toContain('min-w-[44px]');
    });

    it('Tabs triggers have min-height 44px', () => {
      const { container } = render(
        <Tabs
          items={[
            { id: 't1', label: 'Tab 1', content: <div>Content 1</div> },
            { id: 't2', label: 'Tab 2', content: <div>Content 2</div> },
          ]}
        />
      );
      const tabs = container.querySelectorAll('button[role="tab"]');
      tabs.forEach((tab) => {
        expect(tab.className).toContain('min-h-[44px]');
      });
    });

    it('Select dropdown has min-height 44px', () => {
      const { container } = render(
        <Select
          options={[
            { value: 'v1', label: 'Option 1' },
            { value: 'v2', label: 'Option 2' },
          ]}
        />
      );
      const select = container.querySelector('select');
      expect(select?.className).toContain('min-h-[44px]');
    });

    it('Disclosure trigger has min-height 44px', () => {
      const { container } = render(
        <Disclosure title="Details">
          <div>Disclosure content</div>
        </Disclosure>
      );
      const trigger = container.querySelector('button');
      expect(trigger?.className).toContain('min-h-[44px]');
    });
  });

  describe('Table overflow containers', () => {
    it('Table component always wraps table element in overflow-x-auto container', () => {
      const { container } = render(
        <Table>
          <tbody>
            <TableRow>
              <td>Cell</td>
            </TableRow>
          </tbody>
        </Table>
      );
      const wrapper = container.querySelector('div.overflow-x-auto');
      expect(wrapper).toBeInTheDocument();
      expect(wrapper?.querySelector('table')).toBeInTheDocument();
    });
  });
});
