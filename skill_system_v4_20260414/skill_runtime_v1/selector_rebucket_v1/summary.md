# Baseline-Correct / Skill-Wrong Rebucketing

Total cases: 114

## New Skill Distribution

- temporal_transition_skill: 46
- event_grounding_skill: 38
- global_understanding_skill: 24
- multi_hop_verification_skill: 6

## Transition Distribution

- temporal_transition_skill -> temporal_transition_skill: 38
- event_grounding_skill -> event_grounding_skill: 37
- event_grounding_skill -> global_understanding_skill: 17
- event_grounding_skill -> temporal_transition_skill: 6
- global_understanding_skill -> global_understanding_skill: 5
- temporal_transition_skill -> multi_hop_verification_skill: 2
- event_grounding_skill -> multi_hop_verification_skill: 2
- temporal_transition_skill -> global_understanding_skill: 2
- multi_hop_verification_skill -> temporal_transition_skill: 2
- multi_hop_verification_skill -> multi_hop_verification_skill: 2
- multi_hop_verification_skill -> event_grounding_skill: 1

## Example IDs By New Skill

- event_grounding_skill: 15, 56, 61, 71, 84, 88, 111, 113, 126, 143, 144, 145, 146, 155, 160, 181, 208, 215, 223, 234
- global_understanding_skill: 6, 17, 29, 50, 55, 98, 106, 158, 176, 192, 253, 268, 287, 316, 327, 338, 340, 341, 346, 363
- multi_hop_verification_skill: 213, 224, 244, 321, 453, 487
- temporal_transition_skill: 3, 12, 25, 40, 80, 103, 107, 127, 129, 132, 135, 141, 159, 161, 162, 169, 202, 207, 211, 227