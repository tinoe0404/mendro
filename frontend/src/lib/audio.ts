export interface AudioPlayer {
  playSingleTone(): void;
  playDoubleTone(): void;
  resume(): void;
}

export class WebAudioPlayer implements AudioPlayer {
  private ctx: AudioContext | null = null;

  resume(): void {
    const context = this.getContext();
    if (context && context.state === 'suspended') {
      context.resume().catch(() => {});
    }
  }

  playSingleTone(): void {
    const context = this.getContext();
    if (!context) return;
    this.resume();
    this.scheduleTone(context, context.currentTime, 0.2);
  }

  playDoubleTone(): void {
    const context = this.getContext();
    if (!context) return;
    this.resume();
    const now = context.currentTime;
    // Tone 1: 150 ms
    this.scheduleTone(context, now, 0.15);
    // 100 ms gap, Tone 2: 150 ms
    this.scheduleTone(context, now + 0.15 + 0.1, 0.15);
  }

  private getContext(): AudioContext | null {
    if (typeof window === 'undefined') return null;

    const AudioContextClass =
      window.AudioContext ||
      (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;

    if (!AudioContextClass) return null;

    if (!this.ctx) {
      try {
        this.ctx = new AudioContextClass();
      } catch {
        return null;
      }
    }
    return this.ctx;
  }

  private scheduleTone(
    ctx: AudioContext,
    startTime: number,
    duration: number
  ): void {
    try {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();

      osc.type = 'sine';
      osc.frequency.setValueAtTime(880, startTime);

      gain.gain.setValueAtTime(0.05, startTime);
      // Linear ramp to avoid click upon cutoff
      gain.gain.setValueAtTime(0.05, startTime + duration - 0.01);
      gain.gain.linearRampToValueAtTime(0, startTime + duration);

      osc.connect(gain);
      gain.connect(ctx.destination);

      osc.start(startTime);
      osc.stop(startTime + duration);
    } catch {
      // Audio node failure fallback
    }
  }
}

export const defaultAudioPlayer = new WebAudioPlayer();
