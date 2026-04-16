# Time Shrink Delta Cases

Current snapshot:

- `compare_EQA_eonly_001.json` to `compare_EQA_eonly_005.json`
- `EQA_eonly_001.json` to `EQA_eonly_005.json`

Interpretation used here:

- `compare_*`: new prompt, without time-shrink optimization
- `EQA_eonly_*`: new prompt, with time-shrink optimization

Current totals:

- Current overlap between `compare_*` and `EQA_eonly_*`: `184` questions
- Improved by time shrink: `18`
- Worsened by time shrink: `20`

## Improved Cases

| ID | Ground Truth | Compare Pred | Shrink Pred | Compare File | Shrink File | Question |
| --- | --- | --- | --- | --- | --- | --- |
| 3 | D | B | D | compare_EQA_eonly_001.json | EQA_eonly_001.json | Where was the small clapperboard on the table placed before? |
| 8 | D | B | D | compare_EQA_eonly_001.json | EQA_eonly_001.json | What might we do next? |
| 16 | B | M | B | compare_EQA_eonly_001.json | EQA_eonly_001.json | Who was the first to move the puzzle board on the table? |
| 20 | D | B | D | compare_EQA_eonly_001.json | EQA_eonly_001.json | We are currently discussing the details of the puzzle. When was this discussed before? |
| 28 | C | B | C | compare_EQA_eonly_001.json | EQA_eonly_001.json | Who am I always busy with in the kitchen today |
| 50 | D | A | D | compare_EQA_eonly_001.json | EQA_eonly_001.json | What do I usually show everyone on my phone? |
| 202 | D | A | D | compare_EQA_eonly_003.json | EQA_eonly_003.json | Who was next to me the last time I was throwing away trash? |
| 204 | C | U | C | compare_EQA_eonly_003.json | EQA_eonly_003.json | Now we are standing in front of the supermarket checkout, what happened the last time we checked out at the supermarket? |
| 213 | B | C | B | compare_EQA_eonly_003.json | EQA_eonly_003.json | We went shopping at the supermarket after Violet left. When does she plan to return? |
| 238 | B | D | B | compare_EQA_eonly_003.json | EQA_eonly_003.json | Who gave us the disposable gloves when we were eating pizza on day3 |
| 239 | B | A | B | compare_EQA_eonly_003.json | EQA_eonly_003.json | Who placed the plate of strawberries next to the table? |
| 244 | A | B | A | compare_EQA_eonly_003.json | EQA_eonly_003.json | Last time when Tasha, Lucia and I made a cake, who else joined? |
| 305 | C | A | C | compare_EQA_eonly_004.json | EQA_eonly_004.json | Who brought the wooden dessert stands on the table? |
| 310 | C | B | C | compare_EQA_eonly_004.json | EQA_eonly_004.json | When was the last time Tasha took ingredients from the fridge? |
| 313 | B | A | B | compare_EQA_eonly_004.json | EQA_eonly_004.json | Who was discussing reptile pets in the yard at noon today? |
| 402 | D | C | D | compare_EQA_eonly_005.json | EQA_eonly_005.json | What does Tasha want to drink? |
| 407 | B | C | B | compare_EQA_eonly_005.json | EQA_eonly_005.json | When were the flowers in the vase on the table placed there? |
| 410 | A | B | A | compare_EQA_eonly_005.json | EQA_eonly_005.json | I picked up a white power bank in Shure's room. When was the last time this power bank was charged? |

## Worsened Cases

| ID | Ground Truth | Compare Pred | Shrink Pred | Compare File | Shrink File | Question |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | B | B | D | compare_EQA_eonly_001.json | EQA_eonly_001.json | Who used the screwdriver first? |
| 23 | B | B | M | compare_EQA_eonly_001.json | EQA_eonly_001.json | Who took out the tools on the table? |
| 39 | D | D | A | compare_EQA_eonly_001.json | EQA_eonly_001.json | Who was the first to mention the century eggs we need to buy? |
| 41 | B | B | A | compare_EQA_eonly_001.json | EQA_eonly_001.json | When did we first mention having hot pot? |
| 45 | A | A | C | compare_EQA_eonly_001.json | EQA_eonly_001.json | When was the last time we talked about coffee? |
| 46 | B | B | D | compare_EQA_eonly_001.json | EQA_eonly_001.json | Compared to our first photo at the supermarket, who is missing this time? |
| 47 | D | D | C | compare_EQA_eonly_001.json | EQA_eonly_001.json | What food does Alice love to eat? |
| 101 | D | D | B | compare_EQA_eonly_002.json | EQA_eonly_002.json | What should I buy tomorrow |
| 129 | C | C | A | compare_EQA_eonly_002.json | EQA_eonly_002.json | The last time I walked into the kitchen, what did I do there? |
| 142 | A | A | D | compare_EQA_eonly_002.json | EQA_eonly_002.json | In the afternoon, who was putting on makeup in the living room |
| 207 | B | B | C | compare_EQA_eonly_003.json | EQA_eonly_003.json | The last time I walked in the mall hallway with Lucia and Alice, what were we discussing? |
| 214 | D | D | B | compare_EQA_eonly_003.json | EQA_eonly_003.json | Who was working with me in the room last time |
| 225 | A | A | D | compare_EQA_eonly_003.json | EQA_eonly_003.json | What do we plan to do with the mangoes |
| 226 | B | B | A | compare_EQA_eonly_003.json | EQA_eonly_003.json | Who used the knife last before me? |
| 233 | B | B | C | compare_EQA_eonly_003.json | EQA_eonly_003.json | When was the piping bag last used? |
| 315 | A | A | B | compare_EQA_eonly_004.json | EQA_eonly_004.json | Before we went to see the dog, who went with me to the second floor to find Tasha? |
| 318 | A | A | D | compare_EQA_eonly_004.json | EQA_eonly_004.json | Who was talking to me today while I was assembling the wooden crate in the yard? |
| 404 | D | D | B | compare_EQA_eonly_005.json | EQA_eonly_005.json | Who among us has drunk Douzhi? |
| 408 | D | D | C | compare_EQA_eonly_005.json | EQA_eonly_005.json | What should be arranged in Alice's room? |
| 414 | B | B | A | compare_EQA_eonly_005.json | EQA_eonly_005.json | Under what circumstances did I last inquire about going to the hospital? |
