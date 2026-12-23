# Robot navigation and NVIDIA Sionna experiments

## Live navigation

The dashboard navigation selector chooses either the existing A* controller or a
shared PPO policy. The robots use the policy independently. The communication
scheduler still uses its existing learned utility model and A* reference routes.
The displayed route is the A* reference, while PPO chooses each actual move.
The same route-based utility labels were trained for A*, so communication scores
are not calibrated for PPO and results require separate evaluation.

PPO observes a robot-centred 7×7 map of known free, occupied and unknown cells and
the relative goal position. It chooses one of four directions. A safety check blocks
movement into obstacles. The policy is trained offline with reward for goal progress
and completion and penalties for repeated visits, time and blocked actions. The
policy does not update its weights during a dashboard session.

After the [base setup](../README.md#quick-start), install the optional dependencies
on the dashboard computer and train the policy:

```sh
python -m pip install -r requirements-rl.txt
python scripts/train_navigation.py --steps 300000
python scripts/evaluate_navigation.py
```

The first script saves `models/navigation_ppo.zip` and an evaluation on 60 held-out
single-robot tasks in `results/navigation_ppo.json`. The second runs six paired
three-robot communication simulations and writes `results/navigation_communication.json`.
The trained policy is excluded from Git by the existing models ignore rule. For a
two-computer run, copy it to the dashboard computer and install the optional
dependencies there. The remote scheduler needs the updated project code but does
not run the PPO policy.

Both evaluations are small exploratory benchmarks. Training uses 1000 map seeds,
one training random seed and no shared communication. The policy shares weights
among robots but does not learn online or coordinate with other robots explicitly.
The six paired simulations use a subset of the same 60 evaluation map seeds. They
are exploratory, and model selection using these results would require a fresh
independent test. No physical robot or physical Wi-Fi performance is measured.

## Single-robot comparison in the report

Run `python scripts/navigation_experiment.py` with the RL packages installed.
Training samples random tasks from map seeds 10000–10999. The first robot on each
of 120 fresh maps (16000–16119) runs without communication. Each map seed modulo
three selects warehouse, maze, or scattered obstacles, giving 40 tasks per family.
The radius-two sensor updates a persistent map. Unknown cells are traversable for A*.
The memory control erases cells outside a moving 7×7 window before sensing.

PPO and DQN use a feed-forward network with the same 51 input values. Tabular
Q-learning uses the four adjacent cells and signs of the two goal offsets.
Training rewards arrival (+10) and reductions in Manhattan distance (+0.3 per
cell closer, −0.3 per cell farther). Each step costs 0.03, a blocked move costs
0.5, and repeat visits cost 0.02 per previous visit up to 0.10. Training uses
seeds 11, 29 and 42, targeting 150,000 steps each. PPO completes its final
1,024-step rollout. Evaluation uses deterministic actions and caps failures at 150.

| Policy | Goals per 120 tasks | Mean capped steps |
| --- | ---: | ---: |
| A* with retained map | 120 | 21.78 |
| A* with restricted memory | 110 | 30.61 |
| DQN | 60–69 | 75.86–84.38 |
| PPO | 35–42 | 105.50–112.70 |
| Tabular Q-learning | 30–36 | 110.03–116.65 |

Ranges span training seeds. The file `results/navigation_results.json` records
the number of distinct positions during the final 20 steps. In the highest-scoring
DQN run all 51 failures ended with at most two such positions. A* can search beyond
the current window to plan a detour. Forgetting distant cells reduced its success
by ten tasks. The PPO and DQN observations can show a remembered cell again when
the robot returns. The memory control therefore tests one part of the difference.

The earlier `python scripts/compare_q_navigation.py` pilot uses 60 different tasks
(12100–12159), the dashboard PPO checkpoint and one training seed. Its output
is `results/navigation_q_comparison.json`. The report comparison trains all
learned policies separately and leaves the dashboard checkpoint intact.

## Three robots with Sionna-derived loss

Use the default 300,000-step PPO checkpoint above and run:

```sh
python -m pip install -r requirements-sionna.txt
python scripts/sionna_experiment.py
```

1. Sionna PHY 2.2.1 adds complex Gaussian noise to unit-energy BPSK symbols on
   the CPU. The script seeds Sionna and PyTorch with 2027, then simulates 6 and
   8 dB in order. Each level uses 20,000 blocks of 256 bits. Hard decisions use
   the sign of the real component. Any bit error counts as a failed block.
2. The simulated DATA and ACK drop probability is the fraction of failed blocks.
   The calibrated channel replaces the map-dependent loss for packet delivery.
   The scheduler still estimates link quality from its usual prior and ACK feedback.
   State reports bypass the drop rule. The base delay is two ticks plus the
   simulator's deterministic zero- or one-tick jitter.
3. Each of six seeds (18000–18005) runs both A* and PPO at both levels with
   PuzzleLink-R, random tasks and a shared 700-byte budget per tick. All three
   agents use the same movement policy in an episode. The checkpoint stays fixed.
4. Compare the `channel` counts and `runs` in `results/sionna_navigation.json`
   with the [reported outcomes](../README.md#3-three-robots-with-sionna-derived-loss).
   Group by map seed for paired comparisons. Wall-clock timing depends on the host.

The original run measured 12,292 and 1,016 bit errors out of 5,120,000 bits per
level. The emulator assigns the same loss probability to different packet lengths.
The channel omits coding, contention, fading and physical retransmissions. A live
dashboard session uses the regular map-based channel or disables emulation.
