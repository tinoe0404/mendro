import '@testing-library/jest-dom';

class ResizeObserverMock {
  callback: ResizeObserverCallback;

  constructor(callback: ResizeObserverCallback) {
    this.callback = callback;
  }

  observe(target: Element) {
    this.callback(
      [
        {
          target,
          contentRect: {
            width: 800,
            height: 280,
            top: 0,
            left: 0,
            bottom: 280,
            right: 800,
            x: 0,
            y: 0,
            toJSON: () => {},
          },
        } as unknown as ResizeObserverEntry,
      ],
      this
    );
  }

  unobserve() {}
  disconnect() {}
}

if (typeof global !== 'undefined') {
  global.ResizeObserver = global.ResizeObserver || ResizeObserverMock;
}
