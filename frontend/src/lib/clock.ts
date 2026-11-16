/**
 * Injectable Clock abstraction for Mendro Dashboard.
 * Models and timestamps use float/integer POSIX seconds.
 */

export interface Clock {
  now(): number;
}

export class SystemClock implements Clock {
  now(): number {
    return Math.floor(Date.now() / 1000);
  }
}

export class FakeClock implements Clock {
  private currentTime: number;

  constructor(initialTime: number) {
    this.currentTime = initialTime;
  }

  now(): number {
    return this.currentTime;
  }

  advance(seconds: number): void {
    this.currentTime += seconds;
  }

  set(time: number): void {
    this.currentTime = time;
  }
}
