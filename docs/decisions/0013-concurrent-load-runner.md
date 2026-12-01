# Decision 0013: Concurrent Load Runner

## Context
During VM calibration in Phase V1-4d, the sequential HTTP load runner saturated at approximately 26 to 31 requests per second regardless of the requested `base_rps` target (measured in the VM: 26 req/s at 50 rps, 31 req/s at 100 rps, 27 req/s at 200 rps). Because each HTTP request was sent serially over a single connection in lockstep with server processing latency, the runner could not generate the throughput needed to achieve the target 15% to 40% CPU utilization band for shopapp.

## Decision
1. **Concurrent execution via injected executor**: `LoadRunner` delegates HTTP request execution to an injected `RequestExecutor` protocol. Production VM runs use `ThreadExecutor` wrapping `concurrent.futures.ThreadPoolExecutor` with validated worker count (1..8, default 4). Tests use `SyncExecutor` (inline execution) or custom fakes without starting threads.
2. **Determinism boundary**: Determinism applies strictly to the generation of the plan and to the final summary tallying, not to physical arrival or completion order over the network:
   - Planning, binding product IDs, and restocking decisions occur strictly in the main thread prior to dispatch.
   - Workers execute only `client.request` and return the resulting `Response` with no shared mutable state.
   - Result collection and tallying occur strictly in plan order in the main thread by iterating over the submitted futures in submission sequence.
3. **Bounded in-flight concurrency and pacing**: A step operates within a budget of `tick_s` (CLI default changed to 0.25 s). The runner submits a batch, awaits all futures in the step, tallies results, and sleeps any remaining time within the tick budget. If a batch exceeds `tick_s`, the runner skips sleeping, tallies a `late_step`, and immediately proceeds. The next batch is never submitted until the previous batch has fully completed, preventing queue growth.
4. **Worker exception resilience**: Any worker exception is trapped and converted into `Response(status=0, ok=False)` and tallied as an error without raising or terminating the runner.

## Alternatives considered
- **AsyncIO/httpx async client**: Rejected because introducing an async event loop into the runner core adds execution model complexity and risks subtle loop lifecycle issues with signal handling and blocking DB/file operations in tests.
- **Unbounded thread pool or multiprocessing**: Rejected because unconstrained threads cause uncontrolled resource spikes on the testbed VM. 1..8 workers bounded per step provides predictable concurrency without saturating host CPUs.
- **Tallying by arrival order (`as_completed`)**: Rejected because non-deterministic arrival order would make `request_log` and restock sequences non-deterministic across identical seeds.

## Consequences
- The load generator can achieve higher throughput (>50–150 req/s) in the VM to reach the target CPU utilization band.
- Existing tests with `SyncExecutor` continue to pass unmodified with identical determinism.
- Tests can run completely thread-free using synchronous executors while fully validating concurrency logic and pacing.
