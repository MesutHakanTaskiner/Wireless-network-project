# Architecture and workflow diagrams

These diagrams describe the implemented application. GitHub renders the Mermaid blocks
directly. In a Markdown editor, enable Mermaid preview support to see the diagrams.

## 1. Simulation episode

Each simulation step gives every unfinished robot a movement opportunity. Playback speed
does not change simulated loss, delay, or the byte budget.

```mermaid
flowchart TD
    Start["Load configuration and utility model"] --> World["Generate the world and three robot tasks"]
    World --> Init["Initialize separate robot maps and UDP endpoints"]
    Init --> Step["Advance tick and refill the shared byte budget"]
    Step --> Receive["Process due DATA and ACK events"]
    Receive --> Sense["Sense nearby cells and plan local A-star routes"]
    Sense --> Report["Report robot state and newly discovered obstacles"]
    Report --> Schedule["Choose new updates, retries, or deferral"]
    Schedule --> Deliver["Send selected DATA and process immediate deliveries"]
    Deliver --> Move["Replan and move each unfinished robot"]
    Move --> Record["Record task, queue, and communication metrics"]
    Record --> Done{"All tasks complete or step limit reached?"}
    Done -->|No| Step
    Done -->|Yes| End["Finish episode and export measurements"]
```

The world map belongs to the simulator. Each robot plans from its own knowledge, so a route
can initially cross a real obstacle that the robot has not discovered yet. Nearby sensing
reveals obstacles before movement into those cells.

## 2. Scheduling and retransmission decision

New observations and unacknowledged observations compete for the same budget. Fixed and
adaptive policies differ in timeout, obsolescence handling, and whether low predicted utility
causes deferral.

```mermaid
flowchart TD
    Queue["Per-recipient observation queues"] --> Filter["Remove acknowledged, expired, and exhausted updates"]
    Filter --> Policy{"Adaptive retry policy?"}
    Policy -->|Yes| Adaptive["Discard updates the recipient already knows; use estimated RTT timeout"]
    Policy -->|No| Fixed["Use the fixed retry timeout"]
    Adaptive --> Eligible["Keep new updates and retries whose timeout has elapsed"]
    Fixed --> Eligible
    Eligible --> Available{"Any eligible updates?"}
    Available -->|No| Wait["Wait until the next tick"]
    Available -->|Yes| Method{"FIFO or utility-based selection?"}
    Method -->|FIFO| Arrival["Rank single updates by arrival order"]
    Method -->|Utility| Candidates["Build singles and supported same-recipient pairs"]
    Candidates --> Predict["Predict utility from recipient state and candidate features"]
    Predict --> Rank["Rank expected task benefit per DATA and reserved ACK byte"]
    Arrival --> Select["Greedily select candidates without reusing an observation"]
    Rank --> Select
    Select --> Check{"Candidate permitted by policy and remaining budget?"}
    Check -->|No| Defer["Skip or defer the candidate"]
    Check -->|Yes| Reserve["Reserve DATA and possible ACK cost"]
    Reserve --> Send["Send DATA; increment attempt count and start ACK tracking"]
    Defer --> More{"More ranked candidates?"}
    Send --> More
    More -->|Yes| Select
    More -->|No| Wait
```

Pair-enabled methods examine pairs from at most eight route-proximate candidates per
recipient. This is a bounded greedy scheduler, not an exhaustive optimal search. Budget
accounting includes retransmissions and reserves ACK cost even if DATA is lost.

## 3. DATA, ACK, loss, and duplicate handling

An ACK timeout alone cannot distinguish a lost DATA packet from a lost ACK packet. Observation
IDs prevent a retry from applying the same observation twice.

```mermaid
sequenceDiagram
    participant C as Controller
    participant L as Link or optional channel emulator
    participant R as Recipient robot gateway

    C->>L: DATA with observation IDs and attempt key
    alt DATA is lost
        L--xR: No delivery
        Note over C: No ACK, reevaluate after timeout
    else DATA reaches the recipient
        L->>R: Deliver DATA
        R->>R: Apply previously unseen IDs once
        R->>L: ACK containing received observation IDs
        alt ACK reaches the controller
            L->>C: Deliver ACK
            C->>C: Mark acknowledged and update link feedback
        else ACK is lost
            L--xC: No ACK delivery
            Note over C: Retry only if still eligible and permitted
            C->>L: Retry DATA with the same observation IDs
            L->>R: Deliver retry
            R->>R: Suppress duplicate map updates
            R->>L: Send ACK again
            L->>C: Deliver ACK if the link permits
        end
    end
```

State feedback can make an update obsolete even without an ACK. Adaptive policies may then
discard it instead of retrying. TTL and attempt limits also stop retries. Local simulated
DATA and ACK losses are reproducible from the seed and attempt identity.

## 4. Two-computer architecture

Laptop 1 runs the robot simulator and local dashboard. Laptop 2 runs the model, queues,
and scheduling policy without access to the simulator's hidden world map.

```mermaid
flowchart LR
    subgraph One["Laptop 1: simulator and robot gateway"]
        UI["Browser dashboard"]
        HTTP["Local HTTP server: 127.0.0.1:8765"]
        Sim["World, robot sensing, and navigation"]
        Maps["Three separate robot knowledge maps"]
        Gateway["UDP gateway and optional channel emulator"]
        UI <-->|"HTTP controls and snapshots"| HTTP
        HTTP <--> Sim
        Sim <--> Maps
        Sim <--> Gateway
    end
    subgraph Two["Laptop 2: independent UDP scheduler"]
        Endpoint["Authenticated UDP endpoint: port 9900"]
        Controller["Queues, ACK history, and shared budget"]
        Model["Learned single and pair utility"]
        Endpoint <--> Controller
        Controller <--> Model
    end
    Gateway -->|"State and control RPC fragments; ACK datagrams"| Endpoint
    Endpoint -->|"Independent DATA datagrams; control replies"| Gateway
```

All cross-computer paths in this diagram use UDP. Large state/control messages are compressed
and fragmented into authenticated frames of at most 1,200 bytes. Control RPC retries are
deduplicated: they do not execute the same scheduling decision twice or recover a lost DATA
datagram automatically. DATA retries remain the scheduler's responsibility.

For the physical-link baseline, turn channel emulation **off**. Record an additional emulated
condition separately. HMAC authenticates frames but does not encrypt them. Physical Wi-Fi
validation is separate from the two-process loopback checks included in the test suite.

See the [two-computer setup](../README.md#two-computer-setup) for executable commands.

## 5. Training and evaluation

Utility labels compare matched navigation runs with and without a candidate delivery.
Calibration selects model parameters and prediction thresholds before the final test.

```mermaid
flowchart TD
    States["Sample robot states and candidate single or paired updates"] --> Matched["Run matched navigation with and without delivery"]
    Matched --> Labels["Utility label: navigation cost without delivery minus cost with delivery"]
    Labels --> Split["Separate complete maps by seed"]
    Split --> Train["Training maps: seeds 100 to 125"]
    Split --> Cal["Calibration maps: seeds 200 to 209"]
    Train --> Fit["Fit supervised utility candidates"]
    Fit --> Choose["Select model, utility cutoff, and scale using calibration only"]
    Cal --> Choose
    Choose --> Lock["Lock the selected model"]
    Lock --> Test["Final test maps: seeds 400 to 411"]
    Lock --> Sweep["Matched scheduler experiments: seeds 1000 to 1009"]
    Sweep --> Main["1920 runs across four methods and network/task factors"]
    Lock --> Ablation["180 runs with learned, heuristic, and zero scores"]
    Test --> Results["Report prediction metrics, task outcomes, bytes, and limitations"]
    Main --> Results
    Ablation --> Results
```

Seeds 300 to 307 were used for development diagnostics and are not part of the final-test
set. Final-test scores and experiment outcomes are not used to select model parameters.
Both favorable and unfavorable results are reported, including cases where simpler methods
use fewer bytes or the zero predictor has lower MAE.

For precise metric definitions and experiment assumptions, see
[METHODOLOGY.md](METHODOLOGY.md). For operating instructions, see
[OPERATIONS.md](OPERATIONS.md). These detailed operating notes currently use Turkish.
