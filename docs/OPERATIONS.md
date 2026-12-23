# PuzzleLink-R: detailed operating and experiment guide

## 1. Research question

Three robots explore the same environment independently. An obstacle discovered by one
robot can prevent another from entering an unhelpful corridor. Limited communication
capacity prevents every observation from being sent immediately. PuzzleLink-R estimates
which observations will benefit each recipient's navigation task. A single update, a
two-update packet, and a retry of an unacknowledged observation compete for one budget.
Transmission can be deferred when estimated utility is insufficient.

The robots use A* by default. The optional [PPO policy](DRL_NAVIGATION.md) selects
movement actions using a local map window. The scheduler estimates message utility
with a separate supervised model. Once installed, the simulator runs offline.
Physical robot hardware, ROS, moving obstacles, and inter-robot collision avoidance are
outside the current implementation.

## 2. Files and responsibilities

| File | Responsibility |
| --- | --- |
| world.py | Maps, task generation, sensing, A*, movement, and counterfactual rollouts |
| model.py | Eighteen features from recipient information, model loading, and inference |
| train_improved.py | Training/calibration/final-test separation and sparse-utility calibration |
| engine.py | Queues, budget, four methods, ACK history, retries, and metrics |
| protocol.py | Local UDP and deterministic channel impairment |
| remote.py | Independent scheduler, UDP DATA/ACK, and fragmented control protocol |
| server.py | Local HTTP API, dashboard, and simulation runner |
| experiments.py | Matched 1,920-run local comparison |
| run_ablation.py | Learned/heuristic/zero utility control with the same pair/adaptive mechanism |
| run_remote_experiment.py | Record four methods over a real network or two local processes |
| run_tests.py | Run Python and JavaScript tests and save verification evidence |

## 3. What happens during one simulation step?

1. Increment the simulation tick. Add `B` bytes to the token bucket, up to a capacity of `2B`.
2. Process DATA/ACK events whose delay has elapsed. DATA changes only the target robot's
   map. An observation ID is applied once, while duplicate packets still generate ACKs.
3. Each robot senses its Manhattan-radius-2 neighborhood. Unknown cells are initially
   assumed traversable. Robots recompute routes using their known obstacles.
4. Report robot state and newly discovered obstacles. Each recipient/cell gets one
   observation identity; the source robot does not send the observation to itself.
5. Remove acknowledged observations, completed recipients, observations older than 45 ticks,
   and observations that have exhausted four attempts. Adaptive methods also discard
   already-known cells and use RTT-dependent retry eligibility.
6. Evaluate single candidates and, where supported, pairs from at most eight route-proximate
   candidates per recipient. This is not an exhaustive search. A candidate cannot be selected
   twice in the same decision.
7. Transmit selected DATA packets and reserve possible ACK cost in advance. The reserved
   ACK cost is not refunded when DATA is lost; this is conservative budget accounting.
8. Process immediate deliveries. Robots replan with their updated maps and move one cell.
9. End the episode when all tasks finish or 150 ticks elapse. The episode is not extended
   solely to drain outstanding packets. The same termination rule applies to every method.

A tick is not necessarily one real-world second. Dashboard playback speed changes the
visualization rate. In remote experiments, `--tick-seconds` specifies the target wall-clock
interval between movement opportunities.

## 4. What information do the robots have?

The simulator owns the ground-truth obstacle map. Each robot has a separate `known`
dictionary: `0` means traversable and `1` means obstacle. Only obstacle observations are
shared. Model features use reported recipient position, goal, route, and knowledge.
The remote controller neither constructs nor receives the hidden world map.

Layouts are warehouse, maze, and scattered obstacles. Tasks use fixed corners or seeded
random starts/goals. Random goals belong to the same reachable component as the start and
are at least 11 Manhattan cells away. Robots do not model mutual right-of-way or collision
avoidance in this communication experiment.

## 5. How is the model trained?

Two navigation rollouts start from the same ground-truth world, robot position, goal,
local knowledge, and sensing rules. One receives no candidate delivery; the other immediately
receives the candidate single update or pair. The label is the movement cost without
delivery minus the movement cost with delivery. A positive label represents saved movement.
Rollouts have a 100-move horizon. An unfinished rollout costs 100 plus remaining Manhattan
distance. Labels estimate one robot's utility rather than an optimal multi-agent network return.

The 18 features include candidate count, route intersections, position/goal distances, age,
attempt count, estimated loss/delay, route length, known-map fraction, hypothetical route
change, pair proximity/separation, route proximity, ACK rate, RTT, and time since the last
ACK. Hypothetical route calculations use reported knowledge and the candidate updates,
not the hidden map.

Training map seeds are 100..125, calibration/model-selection seeds are 200..209, and
development diagnostics use 300..307. Final testing uses 400..411 and does not select model
parameters. Scheduler experiments use 1000..1009. Rows from the same map are not split
between partitions. Training and final testing include both corner and random tasks.
Training ACK features use synthetic priors; online ACK histories arise during execution.

Gradient-boosting and random-forest candidates are compared on calibration data. A utility
cutoff and scale address sparse positive labels. At least 5% of calibration predictions
must be nonzero to avoid selecting a model that defers all communication. The selection
rule and all candidate scores are stored in `models/metadata.json`. Zero-predictor MAE and
RMSE are also recorded. The final test is evaluated after selection. Lower zero-predictor
MAE remains a possible unfavorable result and is disclosed.

## 6. Differences between the four methods

| Method | New observations | Retransmission |
| --- | --- | --- |
| FIFO | Arrival order, single-update packets | Fixed 4-tick timeout, at most four attempts |
| Single utility | Learned single-update utility per byte | Task/obsolescence-aware, estimated-RTT-dependent |
| Pair + fixed | Learned single/pair utility per byte | Fixed 4-tick timeout, at most four attempts |
| PuzzleLink-R | Learned single/pair utility per byte | Task/obsolescence-aware, estimated-RTT-dependent |

`score = max(0, predicted_utility) * (1-estimated_loss) * exp(-estimated_delay/25) / cost`.

Selection is greedy. Pairs are scored directly rather than by summing single predictions.
Shared packet overhead and complementary task utility are different effects.
`run_ablation.py` keeps pair/adaptive scheduling and substitutes a specified heuristic or
zero scores for the model. No method is assumed or guaranteed to win every metric.

## 7. ACKs, loss, and retries

Missing ACKs may reflect either DATA loss or ACK loss. Observation IDs prevent repeated map
application, while every received retry generates another ACK. A smoothed ACK rate uses
the last 32 attempt outcomes with a four-sample prior. Under a symmetric-link assumption,
`p_hat = 1-sqrt(ACK_rate)`. Estimated RTT is the mean successful ACK tick difference.
Adaptive timeout is at least four ticks and otherwise `ceil(RTT_hat)+3`.
An attempt with no ACK by `2D+4` ticks is classified as unsuccessful by the feedback tracker.

Local channel loss uses base loss, virtual AP distance, and obstacles on the AP-to-robot ray.
Only channel emulation uses ground-truth obstacles; the scheduler prior uses reported
obstacles. Loss and jitter are deterministic functions of seed, direction, ID, and attempt.
In remote mode the gateway applies emulated DATA loss/delay on receipt and emulated ACK
loss/delay before transmission. Real LAN loss can occur in addition. Control RPC retries
do not guarantee DATA delivery or silently retransmit lost DATA.

## 8. Reading byte and time counters

| Counter | Meaning |
| --- | --- |
| bytes_total | Logical JSON DATA+ACK+state, including 28 IPv4/UDP header bytes per datagram |
| data_bytes / ack_bytes / state_bytes | Components of that total, including retries |
| budget_spent | Budget reserved for DATA and a possible ACK |
| retransmissions | Observation transmissions after the first attempt; a pair can count twice |
| useful_timely_updates | Previously unknown obstacle updates on the current route before task completion |
| decision_ms_mean / p95 | Wall-clock feature extraction, inference, selection, and sending time |
| remote.gateway_wire | Actual signed UDP bytes sent/received by the gateway, including control traffic |
| remote.controller_wire | Controller counters at the last decision, before sending that response |
| remote.rpc_ms | Control request/reply time, including network, fragmentation, computation, and control retries |
| remote.data_ack_rtt_ms | Actual DATA-send-to-ACK-receive time, including tick processing and injected delay |

The local budget uses logical DATA/ACK size. The remote budget uses actual signed DATA/ACK
frame size. Both modes measure state/control traffic outside the scheduling budget. Equal
numeric `B` values therefore do not imply equal useful-payload capacity in the two modes.
Counters exclude Wi-Fi MAC/PHY overhead, hardware retries, connection establishment, and
unrelated OS traffic. Complete wireless-medium accounting requires separate capture or
interface statistics.

## 9. Running on one computer

In the project directory, use Python 3.11+ to install dependencies:
`python -m pip install -r requirements.txt`. Generate the model with
`python -m puzzlelink.train` if it is absent. Launch `python run.py` or `Start.cmd`.
The dashboard is at http://127.0.0.1:8765.

Robot cards and R1/R2/R3 views show individual knowledge. The world view shows ground truth.
An optimistic planned route can cross an obstacle that the robot has not discovered yet.
Apply and reset after changing settings. Session export saves the current snapshot.

- Tests: `python scripts/audit_pairs.py`, then `python scripts/run_tests.py` (Python and Node.js).
- HTTP integration: `python scripts/smoke_http.py`.
- Retraining: `python -m puzzlelink.train`.
- Main sweep: `python -m puzzlelink.experiments --repeats 10`.
- ML control: `python scripts/run_ablation.py`.
- Legacy engineering-report generation: `python scripts/build_report.py`, after generating
  its required data. This generated artifact is not a course-compliant student-authored report.

## 10. Physical preparation for two computers

Copy the same source revision and generated model files to both laptops. Use matching
Python/dependency versions. Only load trusted model pickle files generated by this project.
Existing trained artifacts can be reused; retraining is not required for each network run.

Reference versions are in `requirements-lock.txt`. With Python 3.11, use
`python -m pip install -r requirements-lock.txt` on both machines. Node.js is needed only
for frontend unit tests, not to run the two-computer demonstration.

Connect both computers to the same phone hotspot or LAN. Laptop 1 runs the robot gateway
and dashboard. Laptop 2 runs the model and scheduler. On Laptop 2, record the Wi-Fi IPv4
address shown by `ipconfig`. The example `192.168.43.20` below must be replaced with the
actual Laptop 2 address. Internet access is not needed.

Generate a shared key with `python scripts/create_session_key.py --output session.key`.
Transfer the same file to both devices using a trusted local method. Keys must have at
least 16 characters. HMAC authenticates frames but does not encrypt them. Do not include
the key in Git or the report; `.key` files are ignored.

Laptop 2 must accept UDP 9900 from the experiment peer. Do not disable the entire firewall.
If needed, create a narrowly scoped inbound rule for Laptop 1's address on the intended
private-network profile. Run the following only after checking the actual addresses/profile:

```powershell
New-NetFirewallRule -DisplayName PuzzleLink-R-UDP -Direction Inbound -Protocol UDP -LocalPort 9900 -RemoteAddress 192.168.43.10 -Profile Private -Action Allow
```

No firewall settings were changed during development. After the experiment, remove only
the rule you created with `Remove-NetFirewallRule -DisplayName PuzzleLink-R-UDP`.
See [Microsoft's command reference](https://learn.microsoft.com/en-us/powershell/module/netsecurity/new-netfirewallrule).

Hotspot client isolation can prevent communication even when both laptops are connected.
If so, use a hotspot/access point that permits client-to-client traffic. Neither port
forwarding nor public Internet exposure is required.

## 11. Starting two computers: complete commands

First, on Laptop 2 in the project directory:

```bash
python -m puzzlelink.remote --host 0.0.0.0 --port 9900 --key-file session.key
```

The console should report `UDP scheduler ready`. For narrower binding, use Laptop 2's
Wi-Fi IPv4 address as `--host`. This process runs in the terminal without opening a dashboard.

Then, on Laptop 1:

```bash
python -m puzzlelink.server --remote-host 192.168.43.20 --remote-port 9900 --key-file session.key --open
```

Laptop 1 still opens its own http://127.0.0.1:8765 dashboard. Check the remote-controller
connection indicator. Starting playback causes Laptop 2 to compute scheduling decisions.
Hidden world obstacles are not sent to Laptop 2. The Laptop 1 HTTP server need not be
exposed to other devices.

First disable channel emulation and apply/reset. This removes software loss/delay so the
baseline reflects the physical connection and application processing. Save a separate
emulator-enabled run with the same seed/tasks. Setting only base loss and delay to zero
does not remove distance/obstacle contributions; use the explicit disabled setting.

## 12. Testing two processes on one computer

Open two terminals. In the first:

```bash
python -m puzzlelink.remote --host 127.0.0.1 --key-file session.key
```

In the second:

```bash
python -m puzzlelink.server --remote-host 127.0.0.1 --key-file session.key --port 8766 --open
```

This exercises the same remote code path with independent processes and UDP endpoints.
It is not a physical hotspot experiment. Run the automated remote HTTP check with
`python scripts/smoke_http.py --remote`.

## 13. Measured two-computer experiments

With the Laptop 2 scheduler running, execute on Laptop 1:

```bash
python scripts/run_remote_experiment.py --host 192.168.43.20 --key-file session.key --repeats 3 --budget 1000 --tick-seconds 0.1 --network-label phone-hotspot --output results/hotspot-baseline
```

Emulation is disabled by default. The command runs all four methods for each of three
seeds with the same maze/random-task settings. Each condition gets a JSON file, and
`summary.json` collects run summaries. The network label is supplied by the user; the
program does not detect whether the actual medium is Wi-Fi.

Record controlled impairments separately:

```bash
python scripts/run_remote_experiment.py --host 192.168.43.20 --key-file session.key --repeats 3 --budget 1000 --tick-seconds 0.1 --emulate --loss 0.35 --delay 3 --network-label phone-hotspot-plus-emulator --output results/hotspot-impaired
```

Record laptop positions, hotspot model, Wi-Fi band, separation, intervening obstacles,
date, OS, power mode, and background traffic. Repeat time blocks with different method
orders to reduce order effects. The supplied CLI uses a fixed order, so physical
experiments must explicitly consider that limitation.

For packet accounting, capture traffic on both devices with a filter such as
`udp.port == 9900`. Do not count the same sent/received packet twice. Document whether the
capture exposes Wi-Fi MAC/PHY retries. Do not calculate one-way delay without clock
synchronization. DATA/ACK RTT measured with one machine's monotonic clock is a more
appropriate starting point.

Preserve `results/hotspot-*` directories and measurement notes before analyzing physical
results. The 1,920 local runs do not replace physical validation. No second physical laptop
or hotspot measurement was available during this development session, so such validation
is not claimed.

## 14. Troubleshooting

| Symptom | Check |
| --- | --- |
| Scheduler did not respond | Is Laptop 2 running, are IPv4/UDP 9900 correct, and do both key files match? |
| Same hotspot but no connectivity | Check client isolation and the selected network adapter |
| Dashboard reports local UDP | Start Laptop 1 with --remote-host |
| Port 8765 is occupied | Stop the previous server with Ctrl+C or use --port 8766 |
| Planned path crosses a wall | The robot may not know it yet; inspect the individual knowledge view |
| No DATA packets | Utility may be zero, or the budget may not fit a signed DATA/ACK exchange |
| ACKs exist but retries are frequent | Check ACK loss, timeout, tick-processing delay, and emulation |
| Model does not load | Match dependency versions/schema or regenerate the model |
| Experiments take a long time | The full sweep contains 1,920 runs; --repeats 1 is a 192-run check |

## 15. Verification and outstanding external work

Automated checks cover Python unit/integration tests, JavaScript DOM/canvas tests, local
and two-process HTTP flows, UDP DATA/ACK, control-request idempotency, model splits, and
metric recomputation. The native browser tool did not support URL policy enforcement for
the available Windows browser, so visual browser QA is not claimed. DOM/canvas tests
verify three-agent drawing calls and interactions, not pixel-level appearance.

Physical two-device/hotspot measurements, instructor approval, team contribution
verification, the class presentation, and final submission require external evidence or
human action. Preparing the prototype does not complete those activities.

## 16. Report format and authorship policy

The later CSE 476/575 instruction requires IEEE format, at least three pages, and no
maximum page count. It permits AI for grammar assistance but not for generating report
content. An AI-generated review draft is therefore not a submission-ready report under
that rule. The submitted discussion and interpretation must be written by the students.

Local IEEE-style review drafts are kept under `output/ieee/`, outside Git. They identify
their AI-generated status explicitly. The formatting utility is
`scripts/build_ieee_review.py`; its default manuscript is a local review-draft file rather
than a committed student report. It uses recorded measurements without claiming that
physical two-computer validation has taken place.

## 17. Understanding the scheduler terminal

Start the model computer with the usual command:

```sh
python -m puzzlelink.remote --host 0.0.0.0 --port 9900 --key-file session.key
```

The terminal now traces each session in English. Each line includes a local clock
time and an event label. Robot labels R1/R2/R3 correspond to
internal robot IDs 0/1/2. No shared key or raw authenticated frame is printed.

| Event | Meaning |
| --- | --- |
| CONNECT | Gateway IP/port, method, seed, budget, and emulation setting |
| RECEIVE | Each robot's position, goal, known-map size, route length, and newly reported cells |
| MODEL | Loaded model metadata at connection; during inference, candidate count and predicted utility range |
| SEND | Selected recipient, cell coordinates, priority score, and remaining communication budget |
| ACK | Message IDs confirmed by the gateway and measured DATA/ACK round-trip time |
| RESULT | Queue size, eligible updates, packets sent, budget left, and decision time for this tick |
| REPLAY | A duplicate RPC reused its cached response without repeating the decision |
| CLOSE | Session's final tick, DATA packet count, and scheduler metrics |
| ERROR / REJECT | Invalid operation or rejected incoming frame, including authentication failures |

Predicted utility is estimated task gain, not a probability. The priority score
also accounts for delivery feedback and packet cost; it differs from raw utility.
FIFO bypasses inference. SEND means the scheduler emitted a DATA datagram, while
ACK is the later confirmation. An unmatched ACK has no current send timestamp.
RTT includes application processing and any configured emulation; it is not pure
radio latency. A queued update can wait for a retry timer, positive utility, or
sufficient budget. Pending counts exclude acknowledged and expired updates.

For performance measurements, disable the detailed trace to avoid terminal I/O
influencing timing:

```sh
python -m puzzlelink.remote --host 0.0.0.0 --port 9900 --key-file session.key --quiet
```

The initial readiness message remains visible in quiet mode. This change only
adds observation; it does not change the wire protocol or scheduling policy.

## 18. Dashboard language and channel controls

The header language selector switches between Turkish and English and remembers the
choice in browser local storage. It changes labels, options, telemetry, queue status,
events, guide text, experiment interpretation and accessibility labels. It does not
reset the simulation or apply unsaved settings. Exported JSON keeps stable field names.

The collapsed quick guide explains the model, UDP flow, loss generation and units.
The channel banner reports the applied emulation setting and cumulative emulated DATA
and ACK drops. When the selected channel mode is off, loss and delay controls are
disabled. Changes still require Apply & reset before they affect the run.

In two-computer mode, state/control RPC messages are compressed and authenticated,
fragmented if necessary and retried with cached responses. Selected obstacle updates
travel as independent DATA datagrams. The gateway delivers them to simulated robot
maps and sends ACK datagrams. The scheduler, rather than UDP itself, handles DATA
retries. An arrow such as R1 → R3 means discoverer → intended recipient, not proof of
delivery. ACK is confirmation; SEND alone is not.

The gateway can discard DATA after network arrival or suppress an outgoing ACK using
a deterministic SHA-256-derived value based on seed, direction and message identity.
The configured loss is a base probability with additional modeled distance/obstacle
effects. Delay uses ticks and optional 0/1-tick jitter. These are application-level
impairments, separate from loss on the physical network. Emulated drop counters do
not measure physical Wi-Fi loss. Logical traffic totals also differ from remote wire
traffic because framing and RPC control overhead are accounted for separately.
