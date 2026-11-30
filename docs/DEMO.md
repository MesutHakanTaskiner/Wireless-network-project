# Live demonstration and presentation preparation

## Three-minute demonstration

1. Run `python run.py`. Start with PuzzleLink-R, the maze layout, and seed 1000.
2. Use the single-step control to show each robot's independent map growing around its sensor.
3. Start playback and select the R1, R2, or R3 knowledge view.
4. Show new observations, messages waiting for ACKs, and DATA/ACK/loss events in the log.
5. Pause. Set loss to 35%, delay to 3 steps, and budget to 400 bytes, then apply and reset.
6. Repeat with FIFO and the same seed. Explain why changing several conditions between
   methods would not be a fair comparison; open the measured comparison tab.
7. Show the 1,920-run comparison and conditions in which simpler methods perform better.
8. Identify the connection as local UDP with simulated impairments rather than a physical
   Wi-Fi measurement.

## Presentation schedule: at most 30 minutes

This document is a speaking and slide-content plan, not a generated PowerPoint presentation.

| Time | Topic | Evidence to show |
| --- | --- | --- |
| 0-3 min | Problem: why not transmit every update? | Proposal problem statement and limited budget |
| 3-6 min | Layer contribution and architecture | Robot gateway, UDP, controller, ACK/state feedback |
| 6-10 min | Knowledge model and A* | Independent robot knowledge maps |
| 10-14 min | Supervised labels and model | Matched rollouts, data splits, MAE/R², zero baseline |
| 14-18 min | Single/pair selection and adaptive retries | Score, ACK reservation, timeout |
| 18-22 min | Experiment design | Factors, matched seeds, four methods |
| 22-25 min | Results and unfavorable cases | Tables, faster/slower cases against FIFO, confidence intervals |
| 25-28 min | Live demo and limitations | Local UDP, three agents, outstanding physical Wi-Fi validation |
| 28-30 min | Questions and timing buffer | Report and raw CSV |

## Items the team must verify before submission

- Instructor approval of the topic and the scheduled presentation date.
- Acceptance of the local prototype as an intermediate stage of the proposed two-laptop setup.
- Team review of the report and completion of the physical two-computer experiment if required.
- Actual team contributions and preparation of presentation slides. Contributions have not
  been invented or assigned by the implementation.
- Submission of the final report by December 25, 2026. The project scripts do not submit
  files or contact course staff.

## Remote-controller demonstration

First use the two-process loopback commands in [OPERATIONS.md](OPERATIONS.md).
On two physical laptops, Laptop 2 runs the scheduler and Laptop 1 runs the gateway/dashboard.
Disable channel emulation for the physical-link baseline. Keep physical results in separate
directories from local simulation results. Explain that DATA/ACK RTT includes application
tick processing. Include remote control traffic when discussing total communication cost.
