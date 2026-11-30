# Requirements and implementation status

Sources: the supplied `CSE 476 575 F26 Term project guidelines.pdf` (one page) and
`PuzzleLink-R-Proposal.pdf` (one page with one architecture figure). Both documents were
reviewed as extracted text and rendered pages. The requested initial scope was a working
single-computer application with a usable interface showing the agents. A separate remote
controller mode was subsequently added.

Course instructor: Prof. Dr. Hasari Çelebi. The original PDFs are not committed to the
source-only repository.

## Mandatory course requirements

| ID | Requirement | Status and evidence |
| --- | --- | --- |
| G01 | Apply AI/ML to mobile communication networks | Learned task-utility model, robot agents, UDP, and channel emulation |
| G02 | Redesign an Internet mechanism for AI agents | Application-layer message prioritization and reliability |
| G03 | Eligible layers: application, transport, network, data link, physical, or new layers | The proposal selects the application layer; changing every layer is not required |
| G04 | Routing, forwarding, addressing, protocols, and related mechanisms may be selected | DATA/ACK protocol and scheduling over UDP |
| G05 | The instructor must approve the topic | Approval cannot be verified from the supplied documents; the team/instructor must confirm it |
| G06 | The project must include code writing | Python and JavaScript source code is available |
| G07 | Individual or group work is allowed | The proposal identifies a three-person group |
| G08 | Proposal: at most one page and one architecture figure | The supplied proposal contains one page and one Figure 1 architecture diagram |
| G09 | Proposal deadline: October 19, 2026; 10 points | Recorded from the guidelines; no submission email was sent |
| G10 | Proposal recipient: Arif Burak Dikmen, a.dikmen2022@gtu.edu.tr | Submission address recorded; no contact was made |
| G11 | Presentation: at most 30 minutes | DEMO.md allocates 28 minutes to content and two minutes to questions/buffer |
| G12 | Presentation during the last seven weeks of class | The document gives no exact class date; the team must verify the schedule |
| G13 | Presentation: 30 points | Requirement recorded; the class presentation has not taken place |
| G14 | Final report deadline: December 25, 2026; 60 points | A report covering the implementation, results, and code was generated locally; reports are not committed |
| G15 | All results and code must be included in one report | Local report generation includes methods, result tables, raw runs, source appendices, and embedded CSV/JSON artifacts |
| G16 | The report must use IEEE format | Added in the later course instruction; an IEEE-style review draft can demonstrate the layout |
| G17 | The report must contain at least three pages; no maximum length | Added in the later course instruction; the final student-authored report must satisfy this minimum |
| G18 | AI may be used for grammar, but not to generate report content | Added in the later course instruction. An AI-generated review draft does not satisfy this authorship restriction and must not be represented as grammar-only assistance |

## Technical commitments in the proposal

| ID | Requirement | Implementation status |
| --- | --- | --- |
| P01 | PuzzleLink-R: Task-Aware Message Scheduling and Retransmission for Wireless Robot Agents | Project identity used in the code and dashboard |
| P02 | Team: Mesut Hakan Taşkıner (254201001059), Sertuğ Kumru (254201001048), Seda Nur Kılıç (254201001066) | Team information retained from the proposal and included in the locally generated report |
| P03 | Cooperative robots communicating over capacity-limited, unreliable links | Three robots, controlled loss/delay, and a token budget |
| P04 | Select single or paired observations according to the recipient's task | The model scores packets containing one or at most two observations |
| P05 | Choose between new transmission, retrying an unacknowledged message, and deferral | Shared candidate selection, new/retry accounting, and utility-based deferral |
| P06 | Application-layer contribution implemented over UDP | protocol.py and engine.py |
| P07 | Leave IP routing, Wi-Fi MAC, and physical protocols unchanged | OS UDP/IP sockets; no lower-layer modifications |
| P08 | Laptop 1 simulates three robots with separate maps | Local simulator or remote-mode gateway; three independent Robot.known dictionaries |
| P09 | Laptop 2 maintains per-recipient new/unacknowledged queues and schedules messages | remote.py provides an independent UDP controller with recipient/cell queues and no hidden world map |
| P10 | The gateway applies updates only to the target robot | The DATA robot field selects the individual map |
| P11 | ACK and robot-state feedback | Real UDP DATA/ACK; local state datagrams and remote state/control RPC over UDP |
| P12 | Two physical laptops exchanging UDP over a phone hotspot | Endpoint and independent-process modes were tested; physical two-device/hotspot measurement is outstanding. OPERATIONS.md supplies commands and the experiment plan |
| P13 | Simplified robot-specific channel based on distance and obstacles | Virtual AP distance and line-of-sight obstacles affect loss; delay/jitter use simulation ticks |
| P14 | Separate injected impairments from physical Wi-Fi measurements | Explicit separation in the dashboard, metadata, and report; no physical Wi-Fi measurement is claimed |
| P15 | Lightweight supervised model | Gradient-boosting/random-forest calibration comparison; the selected model is recorded in metadata.json |
| P16 | Observation location/age, recipient route/task state, ACK history, and recent link conditions | Eighteen features; attempt count, latest 32 ACK/timeout outcomes, ACK rate, RTT, and time since last ACK; a reported-map prior is used with limited feedback |
| P17 | Learn navigation benefit for a single update or pair | Direct pair prediction using the same regressor with candidate-count and pair-relation features; single scores are not simply summed |
| P18 | Generate labels from matched simulation runs with alternative delivery decisions | Delivery and no-delivery rollouts start from the same world, position, goal, and local knowledge |
| P19 | Evaluate unseen maps and task scenarios | Training 100..125, calibration 200..209, development 300..307, final test 400..411, experiments 1000..1009; corner and random tasks |
| P20 | Python grid-world simulator and A* | world.py |
| P21 | Live visualization | Web dashboard with animated robots/routes, individual knowledge maps, queue, and event log |
| P22 | FIFO with fixed retransmission | fifo |
| P23 | Single-message utility with adaptive retransmission | single |
| P24 | Pair-aware utility with fixed retransmission | pair_fixed |
| P25 | Complete PuzzleLink-R mechanism | puzzlelink combines pair-aware selection with task/obsolescence-aware retries |
| P26 | Vary loss, delay, communication budget, and map configuration | Full factorial: three layouts, two losses, two delays, two budgets, two task modes, ten seeds, four methods = 1,920 runs |
| P27 | Task completion rate and time | Finished-task mean and failure-penalized completion time are recorded separately |
| P28 | Timely delivery of useful updates | timely_deliveries, useful_deliveries, useful_timely_updates, and their defined delivery rates |
| P29 | Total transmitted bytes including ACKs and retries | Logical JSON plus IPv4/UDP headers; DATA/ACK/state components and remote framing/control counters |
| P30 | Retransmission count and decision latency | Observation-level retry count and wall-clock mean/p95 decision latency |
| P31 | Report cases where simpler methods perform better | Faster/slower cases against FIFO and all raw conditions; learned/heuristic/zero utility controls |
| P32 | Trained model, reproducible experiments, and live demonstration | Training and evaluation commands, deterministic seeds, generated CSV/JSON, and the running application |
| P33 | Include source code, evaluation, and limitations in the final report | scripts/build_report.py generates the local report; generated reports are intentionally untracked |
| P34 | Two observations can be more useful together than individually | Pair utility is learned directly and a counterfactual nonadditivity witness is reproducible. The obstacle-only implementation does not establish the stronger claim that neither single changes the immediate route while the pair does |

## Implementation choices and assumptions

- The course guidelines do not prescribe a programming language, UI framework, minimum
  number of experiments, specific ML algorithm, grid size, report language, or report length.
- The 23 × 23 grid, ten experiment seeds, 150-step horizon, local HTTP interface, and model
  hyperparameters are implementation choices rather than course-mandated limits.
- Goals are fixed during a run; corner or random start/goal assignments vary between runs.
  Navigation is optimistic (`unknown=free`) and sensing radius is 2.
- Only obstacle observations are shared under a static-world assumption. Moving obstacles,
  noisy sensing, observation trust, right-of-way, and robot-to-robot collisions are outside
  the current model.
- Observations expire after 45 ticks or four attempts. Each recipient/cell appears once
  in the queue.
- All candidate DATA transmissions and retries use one budget, including a reserved ACK
  cost per attempt. State uplink is measured in total cost but lies outside this budget.
- Model loss/delay inputs are quality estimates updated from the last 32 ACK/timeout
  outcomes. The initial prior uses configured base loss and the reported map. Physical
  Wi-Fi quality has not been measured. The controller's quality inputs do not use the
  hidden ground-truth obstacle map.

## Outstanding external activities

The team must verify instructor approval, perform the physical two-computer/hotspot
experiment, document its physical-link measurements, present in class, and submit the final
report. Completing the software prototype does not mean these external activities have
been completed. See [OPERATIONS.md](OPERATIONS.md) for the physical experiment procedure.
