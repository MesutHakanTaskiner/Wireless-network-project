# Methodology and measurement contract

## Experiment environment

The scheduler sweep below uses A*. The [navigation and Sionna experiments](DRL_NAVIGATION.md)
use separate held-out maps, movement policies and channel settings.

The Python grid world contains 23 × 23 cells, four-directional A* navigation, noiseless
Manhattan-radius-2 sensing, and three independent local maps. Layout families are warehouse,
maze, and scattered obstacles. Tasks include fixed corner goals and seeded, reachable random
start/goal pairs. A goal is fixed within a run but can differ between runs. Unknown cells are
treated as traversable. The ground-truth world is static.

## Controlled comparison

3 layouts × 2 base losses {.05, .35} × 2 delays {0, 3} × 2 budgets {400, 1000} × 2 task modes
× 10 seeds {1000..1009} × 4 methods = 1,920 runs. Each method sees 480 matched conditions.
A run lasts at most 150 ticks. Methods are matched on seed, layout, loss, delay, budget,
task mode, and impairment setting. The three robots belong to one condition and are not
counted as independent experimental repetitions.

Differences against FIFO use a 95% percentile bootstrap with 1,500 resamples and
`random_state=42`. The cluster unit is the map seed: all layout, task, and network conditions
with the same seed are resampled together. Ten independent seeds provide broader coverage
than the earlier three-seed pilot, but do not establish universal generalization or physical
Wi-Fi performance.

The additional ML control has 10 seeds × 3 layouts × 2 task modes × 3 utility policies =
180 runs. Loss .15, delay 2, and budget 700 are fixed. The same pair/adaptive scheduler uses
learned predictions, the heuristic `0.5*route_hits + 23*max(0,predicted_detour)`, or zero scores.
This control separates the learned score from the pairing/retry machinery. Cost metrics on
which the heuristic performs better are also reported.

## Model evaluation

Map seeds are separated as follows: training 100..125, calibration/model selection 200..209,
development diagnostics 300..307, final test 400..411, and scheduler experiments 1000..1009.
The split unit is a complete map. Training, calibration, and final-test data include corner
and random tasks. Data are stored as NPZ files; checksums and model-selection records are
stored in `metadata.json`.

A label is the navigation cost without delivery minus the cost after delivering a candidate
single update or pair from the same initial state. The rollout horizon is 100 moves. An
unfinished rollout costs 100 plus the remaining Manhattan distance. Prediction thresholds
and scales for gradient-boosting and random-forest candidates are selected using calibration
data. The selection rule minimizes RMSE subject to at least 5% nonzero calibration outputs
and MAE no greater than 1.5 times the zero predictor's MAE. If no candidate satisfies these
constraints, the best nonconstant candidate by MAE is used. Final-test data do not select
the model or calibration parameters.

Zero-predictor MAE/RMSE, model MAE/RMSE, and R² are reported together. The zero predictor can
still have lower MAE. No single metric establishes superiority for a sparse utility
distribution. Locking calibration before final testing, disclosing development diagnostics,
and adding non-ML controls are the principal evaluation improvements in this version.

## Channel and reliability

Simulated DATA/ACK loss is `min(.95, base_loss + .10*d/(2*23) + .012*obstacle_count)`.
The virtual access point is at (11,11), and `d` is Manhattan distance. Base delay is `D`;
when `D>0`, deterministic jitter of 0 or 1 tick is added. Outcomes are derived from
SHA-256(seed, direction, observation/attempt identity). The same identity produces the same
outcome. Different pair-packet identities need not share the same individual loss sample.
Disabling the channel emulator removes distance/obstacle contributions and simulated delay.

Each recipient/cell has one observation ID. Duplicate delivery does not reapply the map
update, but generates another ACK. TTL is 45 ticks, with at most four attempts. Fixed timeout
is 4 ticks. Adaptive timeout is `max(4, ceil(RTT_hat)+3)`. A smoothed estimate uses the latest
32 ACK/timeout outcomes, a four-sample prior, and the symmetric-link assumption
`p_hat = 1-sqrt(ACK_rate)`. There is no physical measurement that separately identifies DATA
loss and ACK loss.

## Budget and counters

The token bucket starts with `B`, adds `B` each tick, and holds at most `2B`. DATA and a
reserved ACK share the budget; an unused ACK reservation is not refunded after DATA loss.
Local accounting uses JSON plus 28 IPv4/UDP header bytes. Remote accounting uses the signed
DATA/ACK frame plus 28 bytes. State/control traffic is measured separately and included in
communication accounting, but is outside the scheduling budget.

`bytes_total` is the logical DATA+ACK+state total. Remote endpoint counters separately count
actual signed UDP frames and control retries. These quantities are not presented as a single
physical Wi-Fi total. MAC/PHY overhead, connection establishment, and hardware retries are
excluded. The `remote.controller_wire` snapshot is taken before the current response is sent.

`completion_rate` is the fraction of the three robots that reach their goals.
`completion_time` averages completion ticks only among robots that finish; it is null if
none finish. `penalized_completion_time` assigns 150 ticks to each unfinished task.
`timely_deliveries` counts first deliveries of cells the recipient did not already know.
`useful_deliveries` counts packets that change the current A* route.
`useful_timely_updates` counts newly learned obstacles on the previous route while the task
is unfinished. `retransmissions` counts observations rather than packets.
`decision_ms_mean/p95` use wall-clock time and depend on processor load. Playback speed does
not change tick-based results.

A bounded LRU cache accelerates A*. Every call returns a separate list, so modifying a
returned route cannot corrupt later robots' routes. Experiments use a fixed method order
within one process, so cache warmth can affect decision latency. Latency tables describe
these application conditions rather than an isolated model microbenchmark.

## Experimental differences between local and remote modes

Local mode uses real loopback UDP. Remote mode separates the Laptop 1 gateway from the
Laptop 2 scheduler. DATA and ACK are independent datagrams. State reports and decision
synchronization use compressed, fragmented UDP RPC. Frames are at most 1,200 bytes, and a
complete control message is at most 256 KiB. A shared key provides HMAC-SHA256 authentication,
not encryption. Retrying control requests does not execute the same decision twice or
automatically recover lost DATA. A failed control exchange requires a reset instead of
continuing from an uncertain decision state. RPC latency and actual DATA/ACK RTT are
separate counters.

State uplink is assumed reliable in local experiments and uses reliable control RPC in
remote mode. This is an experimental-platform assumption. Full-map reporting and RPC
synchronization can increase control overhead; compression does not make that cost zero.
Only two-process loopback validation has been completed. A physical two-computer/hotspot
experiment has not been performed.

## Reproduction and primary references

[OPERATIONS.md](OPERATIONS.md) provides setup, algorithm steps, metric definitions, and
two-computer commands. Automated evidence is written to `results/test_verification.json`,
`results/http_verification.json`, `results/remote_http_verification.json`, and
`results/remote_run_verification.json`.

- [RFC 768: UDP](https://www.rfc-editor.org/rfc/rfc768).
- [RFC 8085: UDP reliability and message-size guidelines](https://www.rfc-editor.org/rfc/rfc8085).
- [Scikit-learn GradientBoostingRegressor](https://scikit-learn.org/stable/modules/generated/sklearn.ensemble.GradientBoostingRegressor.html).
- [Scikit-learn DummyRegressor baseline](https://scikit-learn.org/stable/modules/generated/sklearn.dummy.DummyRegressor.html).
