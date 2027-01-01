# Milestone 7: water pump and oil pump lesson

Working notes. The approved scope, the choices made while building, and what is still open.

## Scope

The water pump as real modeled parts, and a fourth lesson about the oil pump that was already in the model. Exhaust manifolds stay out.

| Step | What it adds | State |
|---|---|---|
| 7.1 Front of the engine | The block's front face 0.5 in further forward, with a pocket for the timing set | Built |
| 7.2 Water pump | Six parts in a new "Cooling" group: housing, impeller, pulley, gaskets, bolts and thermostat housing | Built |
| 7.3 Lesson | "How does the oil pump work?", seven steps, fourth in the list | Built |
| 7.4 Notes and records | A "How it works" note for the water pump, a lesson button on the oil pump's note, this file | Built |
| | **One release** | Next, once Amogh says so |

## Rules

- Only estimates move to make things fit. No published value changed, and no test was loosened.
- No new dependency or backend. The size limits don't move: model 2.2 MB, site 3 MB, lessons 120,000 bytes.
- The viewer still contains no engine words.
- Commit after every step. Nothing is pushed or published until Amogh says so.

## Choices in 7.1

1. **The pump didn't fit, and the front cover was the reason.** A drawing puts the pump's back 0.54 in from the block. The modeled cover was 1.2 in deep over the cam, and a listing gives the stock one about half an inch.
2. **The block moved, not the chain.** The timing chain, cam and oil pump are exactly where they were. The face in front of them came forward, and the balancer, seal and crank snout moved with it so their published distances from the block still hold.
3. **The pocket is inferred.** Two depths imply it. No drawing found shows it, and the README says so.
4. **Five exploded offsets grew by half an inch.** The longer crank snout touched the crank sprocket when the engine was pulled apart. The fully exploded test caught it.

## Choices in 7.2

1. **The housing is built from its passages outward.** Cool water goes in low on the passenger side, through the impeller and out of the lower ports. Hot water comes in through the upper ports and leaves at the top. The casting is the wall around those, so what shows in See-through is a route and not decoration. The two never meet, and a test checks it.
2. **The pulley turns at exactly 1.25.** Published pulley sizes give about that. With six vanes, the exact figure makes the impeller look the same when the cycle restarts.
3. **The bolts are published after all.** The plan had their length as an estimate. A retailer's kit for the LS1 and LS6 lists six, M8 by 80 mm.
4. **Two older parts got simpler meshes.** The pump took the site just past 2,850,000 bytes, the point where a higher limit would have been proposed. The crank's sensor wheel is buried in the block, and the cam sprocket was meshed finer than anyone can see. Coarser triangles on those two saved 17,424 bytes. Their shapes and dimensions are the same.

## Choices in 7.3

1. **The oil is a flat two-color ring inside the gears.** Its edges stay in the metal, so it shows only through the real spaces. It's labeled as an illustration, has a note and can be switched off. The gears around it are dimmed so the paler color isn't taken for metal.
2. **It doesn't show until the question is answered.** The colors would give away which side the oil comes in on.
3. **The lesson has no table or chart,** because the pump has no readout. Other lessons keep a strip free for theirs. This one gives that room to the picture and the card.
4. **A space is 14 times as big at its widest as at its tightest.** The first draft said 18, which left out the clearance between the teeth. The test on the exported gears caught it.
5. **Each claim is measured on the gears themselves.** Which way the ring falls behind, where the marked space is widest and tightest, which side grows, how tightly the teeth close each space, and the volume moved in one turn.
6. **Pressure is explained, never shown.** The last step follows the oil from the pan to the bearings. It says the passages, the pressure and the relief valve's spring aren't modeled, and names its sources.
7. **The sliced pump body was dropped.** Taking the body off shows the gears more clearly than cutting it in half.

The lesson script also let an answer light up a part that the step doesn't show. It refuses that now.

## Choices in 7.4

1. **The water pump's note says the belt is missing.** Otherwise a pulley that turns by itself looks like a mistake.
2. **The coolant's route comes from a forum post that quotes GM's installation guide.** The guide itself wasn't read, and the source's title says so.
3. **The oil pump's note opens the lesson at its first step.** That step takes the front of the engine apart, which is the quickest way to see the gears.

## Sizes

| | Before | After 7.1 | After 7.2 | After 7.4 | Limit |
|---|---|---|---|---|---|
| Model | 1,862,148 | 1,862,892 | 1,966,340 | 1,966,340 | 2,200,000 |
| Site | 2,706,220 | 2,706,964 | 2,810,508 | 2,844,576 | 3,000,000 |
| Lessons | 54,081 | 54,081 | 54,177 | 69,032 | 120,000 |

## Progress

- [x] 7.1 built. 111,948 pairs checked, no overlaps. Tests: 369 in Python and 170 in the browsers pass.
- [x] 7.2 built. 119,163 pairs checked, no overlaps. Tests: 382 in Python and 170 in the browsers pass.
- [x] On a simulated phone, the browser tests first couldn't find a spot on the crank to tap. There were 25, about as many as without the pump, but the search stepped over them. It now looks closer before giving up.
- [x] 7.3 and 7.4 built. The model is the one checked in 7.2.
- [x] Tests: 401 in Python and 180 in the browsers pass (156 more are skipped, each meant for another screen size).
- [x] Published, as pull request 8. All 180 browser tests pass against the live site too.
- [x] Testing the live site turned up two flaws in how the oil is labeled. The dots stood on a tooth whenever the gears stopped, and on a phone "Oil out" covered some of the oil. The dots now point into a space at every stop, and the view leaves room for names that come with an answer.
- [x] The water pump and the lesson tried by Amogh on an iPhone. The engine is still smooth, and the lesson went well and made sense.
- [ ] The lesson tried by someone new to engines. Can they say how two gears move oil, and do they take the two colors for a simulation? Not done, for the same reason as in Milestone 6.
