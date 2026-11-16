import type { Clock } from '@/lib/clock';

export interface ScheduledTask {
  id: number;
  timeMs: number;
  fn: () => void;
  cancelled: boolean;
}

export interface Driver {
  schedule(delayMs: number, fn: () => void): () => void;
  clear(): void;
  nowMs(): number;
}

export class ManualDriver implements Driver {
  private currentTimeMs: number = 0;
  private nextTaskId: number = 1;
  private tasks: ScheduledTask[] = [];
  private readonly clock?: Clock;

  constructor(clock?: Clock) {
    this.clock = clock;
  }

  schedule(delayMs: number, fn: () => void): () => void {
    const targetMs = this.currentTimeMs + Math.max(0, delayMs);
    const task: ScheduledTask = {
      id: this.nextTaskId++,
      timeMs: targetMs,
      fn,
      cancelled: false,
    };
    this.tasks.push(task);
    return () => {
      task.cancelled = true;
    };
  }

  advance(ms: number): void {
    if (ms < 0) return;
    this.currentTimeMs += ms;

    if (
      ms > 0 &&
      this.clock &&
      'advance' in this.clock &&
      typeof (this.clock as { advance: (s: number) => void }).advance === 'function'
    ) {
      (this.clock as { advance: (s: number) => void }).advance(ms / 1000);
    }

    this.runDueTasks();
  }

  runToEnd(maxIterations: number = 10000): void {
    let iterations = 0;
    this.runDueTasks();
    while (this.hasPending() && iterations++ < maxIterations) {
      const activeTasks = this.tasks.filter((t) => !t.cancelled);
      if (activeTasks.length === 0) break;

      activeTasks.sort((a, b) => a.timeMs - b.timeMs);
      const nextTask = activeTasks[0];
      const diff = Math.max(0, nextTask.timeMs - this.currentTimeMs);
      if (diff > 0) {
        this.advance(diff);
      } else {
        this.runDueTasks();
      }
    }
  }

  hasPending(): boolean {
    return this.tasks.some((t) => !t.cancelled);
  }

  clear(): void {
    for (const t of this.tasks) {
      t.cancelled = true;
    }
    this.tasks = [];
  }

  nowMs(): number {
    return this.currentTimeMs;
  }

  private runDueTasks(): void {
    let hasMoreDue = true;
    while (hasMoreDue) {
      const due = this.tasks
        .filter((t) => !t.cancelled && t.timeMs <= this.currentTimeMs)
        .sort((a, b) => a.timeMs - b.timeMs);

      if (due.length === 0) {
        hasMoreDue = false;
        break;
      }

      const next = due[0];
      next.cancelled = true;
      next.fn();
    }

    this.tasks = this.tasks.filter((t) => !t.cancelled);
  }
}

export class IntervalDriver implements Driver {
  private timer: ReturnType<typeof setInterval> | null = null;
  private readonly intervalMs: number;
  private currentMs: number = 0;
  private nextTaskId: number = 1;
  private tasks: ScheduledTask[] = [];
  private readonly clock?: Clock;

  constructor(intervalMs: number = 500, clock?: Clock) {
    this.intervalMs = intervalMs;
    this.clock = clock;
  }

  schedule(delayMs: number, fn: () => void): () => void {
    const targetMs = this.currentMs + Math.max(0, delayMs);
    const task: ScheduledTask = {
      id: this.nextTaskId++,
      timeMs: targetMs,
      fn,
      cancelled: false,
    };
    this.tasks.push(task);
    this.ensureRunning();
    return () => {
      task.cancelled = true;
    };
  }

  clear(): void {
    if (this.timer) {
      clearInterval(this.timer);
      this.timer = null;
    }
    this.tasks = [];
  }

  nowMs(): number {
    return this.currentMs;
  }

  private ensureRunning(): void {
    if (!this.timer && typeof setInterval !== 'undefined') {
      this.timer = setInterval(() => {
        this.tick(this.intervalMs);
      }, this.intervalMs);
    }
  }

  private tick(ms: number): void {
    this.currentMs += ms;
    if (
      this.clock &&
      'advance' in this.clock &&
      typeof (this.clock as { advance: (s: number) => void }).advance === 'function'
    ) {
      (this.clock as { advance: (s: number) => void }).advance(ms / 1000);
    }

    const due = this.tasks.filter((t) => !t.cancelled && t.timeMs <= this.currentMs);
    for (const task of due) {
      task.cancelled = true;
      task.fn();
    }

    this.tasks = this.tasks.filter((t) => !t.cancelled);
    if (this.tasks.length === 0 && this.timer) {
      clearInterval(this.timer);
      this.timer = null;
    }
  }
}
