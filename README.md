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

The networking contribution is at the **application layer over UDP**. IP routing, Wi-Fi MAC,
and physical-layer protocols remain unchanged. The agents are simulated robots using A*;
the project does not require an LLM, cloud service, API key, or physical robot.

## What the application does

- Simulates three agents with independent maps and local obstacle sensing.
- Plans routes using A* on a 23 × 23 grid.
- Supports warehouse, maze, and scattered-obstacle maps with fixed or randomized tasks.
- Exchanges real UDP DATA and ACK packets, with optional reproducible software loss and delay.
- Compares four schedulers under matched map, task, and channel conditions.
- Displays robot positions, routes, individual knowledge, message queues, ACKs, and metrics.
- Runs locally or with the robot gateway and scheduler on separate computers.

The dashboard currently uses Turkish labels. Source code and this README use English.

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
8. **Move:** robots replan and advance toward their goals using their updated knowledge.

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

Select a scheduler, map, seed, task type, loss, delay, and budget. Apply the configuration
before starting a new episode. Select a robot card to inspect that robot's knowledge.

The report and CSV download endpoints serve generated files when available. The comparison
screen remains empty until experiments have been run. Neither is required for live simulation.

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

## Two-computer setup

Both computers need the same source revision, dependencies, and generated model. Connect them
to the same trusted LAN or hotspot that allows communication between clients.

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
run.py                  Local application launcher
Start.cmd               Windows launcher with virtual-environment detection
```

Generated directories: `models/`, `results/`, `output/`, and `tmp/`. Keep these local or
distribute selected artifacts separately rather than committing them to the source repository.

## Course report requirements

The later course instruction requires IEEE format, at least three pages, and no maximum
page count. It permits AI for grammar assistance but prohibits AI-generated report content.
An AI-generated review draft therefore does not satisfy the submission's authorship rule.
The submitted report must contain the students' own writing and interpretation of the work.
