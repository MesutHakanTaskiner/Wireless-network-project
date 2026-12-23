# PuzzleLink-R — Wireless Network Project

Task-aware message scheduling and retransmission for cooperating robot agents.
Developed for the CSE 476/575 Wireless Communications graduate course at Gebze Technical University.

## Project overview

Three simulated robots explore an environment and navigate toward their own goals.
Each robot maintains a separate map. An obstacle discovered by one robot may help another
robot avoid a detour, but a limited wireless link cannot carry every observation immediately.

PuzzleLink-R studies **which observations to send, which unacknowledged observations to
retry, and when to wait**. A supervised model estimates the navigation benefit of a single
observation or a pair of observations. The scheduler combines this estimate with link feedback
and a shared communication budget.

The networking contribution is at the **application layer over UDP**. A* is the default
motion planner. An optional shared PPO policy lets the robots choose their own moves.
The report compares these policies at two loss rates measured with NVIDIA Sionna PHY.
All experiments can run locally on a CPU.

| Research question | Experiment | Recorded result |
| --- | --- | --- |
| Which updates should the controller send? | 1,920 matched scheduler runs | PuzzleLink-R used 13.08% fewer logical bytes than FIFO. Single utility used the fewest bytes. |
| Which policy reaches more goals? | 120 unseen single-robot tasks | A* reached 120 goals. DQN reached 60–69 and PPO reached 35–42 across three training seeds. |
| Does the result hold with communication? | 24 three-robot episodes using Sionna-derived loss | At each level A* reached 18 of 18 goals and the shared PPO policy reached 8. |

[Quick start](#quick-start) · [Reproduce the report](#reproduce-experiments) · [Two-computer setup](#two-computer-setup)

## What the application does

- Simulates three agents with independent maps and local obstacle sensing.
- Plans routes using A* on a 23 × 23 grid, with optional PPO movement.
- Supports warehouse, maze, and scattered-obstacle maps with fixed or randomized tasks.
- Exchanges real UDP DATA and ACK packets, with optional reproducible software loss and delay.
- Compares four schedulers under matched map, task, and channel conditions.
- Displays robot positions, routes, individual knowledge, message queues, ACKs, and metrics.
- Runs locally or with the robot gateway and scheduler on separate computers.

Use the language selector for English or Turkish. In **Communication events**, open a
loss to inspect the discoverer, recipient, obstacle coordinates, attempts, and latest
decision. A DATA drop prevents delivery on that attempt. An ACK drop leaves the robot
with the update while the controller waits for confirmation.

## How it works

See the [architecture and workflow diagrams](docs/WORKFLOWS.md) for the episode loop,
scheduling decisions, DATA/ACK handling, two-computer architecture, and training pipeline.

1. **Sense:** each robot observes nearby cells and updates only its own map.
2. **Report:** robot state and newly discovered obstacles reach the controller.
3. **Queue:** the controller maintains observations for each intended recipient.
4. **Estimate:** the model predicts the task benefit of eligible single or paired updates.
5. **Schedule:** the controller selects new transmissions or retries within the DATA/ACK budget.
6. **Deliver:** the recipient applies an observation once and acknowledges duplicate deliveries too.
7. **Adapt:** recent ACK outcomes and round-trip times influence future retry decisions.
8. **Move:** A* replans on each robot's known map, or PPO selects a direction from a local observation.

An episode ends when all robots finish or the configured step limit is reached. A simulation
step is a movement opportunity, not a fixed number of real-world seconds. Dashboard playback
speed changes visualization speed rather than the simulated channel parameters.

### Why pairs?

The usefulness of two observations can differ from the sum of their individual utilities.
The model scores a pair directly rather than adding two single-message scores. Pairing also
shares packet overhead. These are separate effects, so the evaluation includes controls that
replace the learned scores with heuristic or zero scores.

### Learning task

Training labels come from matched counterfactual navigation runs: the same map, robot state,
goal, and sensing rules are evaluated with and without a candidate delivery. The difference
in navigation cost is the utility label.

The model uses 18 features derived from reported recipient state, candidate observations,
and ACK/link feedback. The remote controller does not receive the simulator's hidden world map.
Training, calibration, development, final-test, and experiment map seeds are separated.

## Compared methods

| Method | Update selection | Retransmission |
| --- | --- | --- |
| FIFO | Arrival order, single updates | Fixed timeout |
| Single utility | Learned single-update utility | Task-aware adaptive retries |
| Pair + fixed | Learned single or paired utility | Fixed timeout |
| PuzzleLink-R | Learned single or paired utility | Task-aware adaptive retries |

New transmissions and retries share a token budget. ACK costs are reserved before sending.
Obsolete observations, exhausted retry attempts, and expired updates are removed according
to the selected policy.

## Quick start

Python 3.11 is the reference environment. Node.js is needed only for frontend unit tests.
The repository contains source code; generated models, datasets, experiment outputs, PDFs,
Word files, and packaged archives are intentionally not committed.

```bash
git clone https://github.com/MesutHakanTaskiner/Wireless-network-project.git
cd Wireless-network-project
python -m venv .venv
```

Activate the environment on Windows PowerShell:

```powershell
.venv\Scripts\Activate.ps1
```

Or on Linux/macOS:

```bash
source .venv/bin/activate
```

Install dependencies, generate the model, and start the application:

```bash
python -m pip install -r requirements-lock.txt
python -m puzzlelink.train
python run.py
```

Open **http://127.0.0.1:8765**. `Start.cmd` is a Windows launcher after the model has been
generated. To use another port:

```bash
python -m puzzlelink.server --port 8766 --open
```

Select a scheduler, navigation policy, map, seed, task type, loss, delay, and budget. Apply the configuration
before starting a new episode. Select a robot card to inspect that robot's knowledge.

For **PPO navigation (experimental)**, install the optional packages and train the movement
policy before selecting it. The [navigation guide](docs/DRL_NAVIGATION.md) explains how
to read the route overlay and reproduce the experiments. The dashboard comparison runs
the four schedulers with A* regardless of the live movement selection.

## Tests

Generate the counterfactual pair fixture after training, then run the test suites:

```bash
python scripts/audit_pairs.py
python scripts/run_tests.py
```

The suite includes Python unit/integration tests and JavaScript DOM/canvas tests. It covers
A* against an independent BFS implementation, map generation, separate robot knowledge,
configuration validation, utility metrics, budget enforcement, ACKs, duplicate suppression,
retry limits, authenticated framing, fragmented messages, and remote-session failures.

Additional end-to-end checks:

```bash
python scripts/smoke_http.py
python scripts/smoke_http.py --remote
python scripts/validate_remote_run.py
```

The remote checks use independent processes and real loopback UDP. They do not constitute
a physical two-laptop Wi-Fi experiment. DOM/canvas tests verify drawing calls and interactions;
they do not replace a visual browser inspection.

## Reproduce experiments

Run the commands from the repository root after the quick-start installation and
`python -m puzzlelink.train`. Each experiment writes generated files to `results/`.

### 1. Scheduling and retransmission

```bash
python -m puzzlelink.experiments --repeats 10
python scripts/run_ablation.py
```

The main sweep contains 1,920 runs:

`3 layouts × 2 loss levels × 2 delays × 2 budgets × 2 task types × 10 seeds × 4 methods`.

Use `--repeats 1` for a shorter 192-run sweep. The 180-run ablation keeps the pair/adaptive
mechanism and compares learned, heuristic, and zero utility scores. Results are generated
under `results/`, including raw CSV and JSON files. Seed-clustered bootstrap intervals and
matched comparisons are reported alongside averages.

Measured metrics include task completion, completion time, useful/timely updates, transmitted
bytes, retransmission counts, and mean/p95 decision latency. Software impairment and physical
network measurements must be reported separately.

| Method | Mean ticks per task | Logical KiB per run | Retried observations per run |
| --- | ---: | ---: | ---: |
| FIFO | 36.96 | 193.03 | 67.65 |
| Single utility | 36.49 | 157.23 | 1.61 |
| Pair + fixed | 36.47 | 192.03 | 72.17 |
| PuzzleLink-R | 36.39 | 167.78 | 4.49 |

### 2. Navigation and memory

```bash
python -m pip install -r requirements-rl.txt
python scripts/navigation_experiment.py
```

The full run trains tabular Q-learning, PPO, and DQN with seeds 11, 29, and 42
and a target of 150,000 steps per training run. It tests each policy on maps
16000–16119 and repeats A* with full and restricted map memory. See
`results/navigation_results.json` for per-task outcomes and summaries.
Use `python scripts/navigation_experiment.py --smoke` for a short check that writes
`results/navigation_smoke.json` separately.

### 3. Three robots with Sionna-derived loss

```bash
python -m pip install -r requirements-sionna.txt
python scripts/train_navigation.py --steps 300000 --seed 42
python scripts/sionna_experiment.py
```

The training command produces the dashboard checkpoint `models/navigation_ppo.zip`.
The Sionna requirements include the RL packages. The experiment sends 20,000 uncoded
256-bit BPSK blocks at each noise level through Sionna's AWGN channel. It applies the
measured block error probability separately to DATA and ACK attempts in the local UDP
emulator. Normal dashboard sessions use the map-based emulator. The output file
`results/sionna_navigation.json` contains bit and block counts plus all 24 runs.

| Eb/N0 | Failed blocks | A* goals | PPO goals | A* mean ticks | PPO mean ticks |
| --- | ---: | ---: | ---: | ---: | ---: |
| 6 dB | 9,211 / 20,000 | 18/18 | 8/18 | 21.50 | 94.78 |
| 8 dB | 987 / 20,000 | 18/18 | 8/18 | 21.06 | 94.78 |

Both levels use the same six maps with three robots per map. Incomplete tasks count
as 150 ticks. The block-to-packet mapping is a simulation assumption. These results
describe a small paired experiment with a scheduler trained on A* trajectories.

## Two-computer setup

Both computers need the same source revision, dependencies, and generated model. Connect them
to the same trusted LAN or hotspot that allows communication between clients.
For live PPO movement, only the dashboard computer needs the additional RL dependencies
and `models/navigation_ppo.zip`. Both computers use the same utility model.

- **Laptop 1:** robot simulation, gateway, and dashboard.
- **Laptop 2:** independent model and UDP scheduling process.

Create a session key once and copy the same file to both computers:

```bash
python scripts/create_session_key.py --output session.key
```

On Laptop 2:

```bash
python -m puzzlelink.remote --host 0.0.0.0 --port 9900 --key-file session.key
```

On Laptop 1, replace the example address with Laptop 2's actual IPv4 address:

```bash
python -m puzzlelink.server --remote-host 192.168.43.20 --remote-port 9900 --key-file session.key --open
```

Laptop 1 still opens its own local dashboard. Allow inbound UDP 9900 on Laptop 2 only as
needed for the experiment network. Session keys are ignored by Git. HMAC authenticates frames
but does not encrypt traffic.

For an initial two-process test on one machine, use `127.0.0.1` instead of the remote address.
For a physical-link baseline, turn **channel emulation off** in the dashboard. Setting only
base loss and delay to zero does not disable distance/obstacle effects.

Record a remote experiment from Laptop 1:

```bash
python scripts/run_remote_experiment.py --host 192.168.43.20 --key-file session.key --repeats 3 --budget 1000 --tick-seconds 0.1 --network-label phone-hotspot --output results/hotspot-baseline
```

Add `--emulate --loss 0.35 --delay 3` for a separate impaired condition. The network label is
user supplied; the program does not automatically verify that the medium is Wi-Fi.

DATA and ACK remain independent UDP datagrams. Larger state/control messages use bounded,
compressed fragments and reliable control RPC. A retried control request does not execute
the scheduling decision twice or silently retransmit lost DATA.

## Measurement boundaries and limitations

- Local byte totals include logical JSON payloads and IPv4/UDP headers. Remote endpoint
  counters additionally expose authenticated framing and control traffic.
- Local and remote budgets account for different framing overhead. Equal numeric budgets
  therefore do not imply equal useful-payload capacity.
- DATA/ACK RTT includes application processing, tick scheduling, and any injected delay.
  It is not a measurement of pure Wi-Fi propagation or MAC latency.
- Robots use static obstacle observations. Robot-to-robot collision avoidance is not modeled.
- The calibrated model improves RMSE over the zero predictor on the recorded final test,
  while the zero predictor remains better on MAE. No universal ML superiority is claimed.
- Physical two-laptop/hotspot validation remains to be performed. Local and two-process
  loopback results must not be presented as completed physical Wi-Fi measurements.

## Repository layout

```text
puzzlelink/             Simulation, model, UDP protocol, remote controller, HTTP server
web/                    Dashboard HTML, CSS, and JavaScript
tests/                  Python tests, frontend tests, and deterministic UI fixture
scripts/                Training, evaluation, validation, and report-generation tools
docs/                   Course requirements, operating notes, and workflow diagrams
requirements.txt        Supported dependency ranges
requirements-lock.txt   Reference environment versions
requirements-rl.txt     Optional PPO, DQN and navigation experiment dependencies
requirements-sionna.txt Optional Sionna PHY experiment including the RL dependencies
run.py                  Local application launcher
Start.cmd               Windows launcher with virtual-environment detection
```

Generated directories: `models/`, `results/`, `output/`, and `tmp/`. Keep these local or
distribute selected artifacts separately rather than committing them to the source repository.

For experiment design and limitations, see the [methodology](docs/METHODOLOGY.md)
and [navigation and channel experiments](docs/DRL_NAVIGATION.md).
