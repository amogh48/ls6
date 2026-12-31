# Overnight instructions

Amogh's message, word for word:

```
FIRST: save this whole message to OVERNIGHT.md in the repo. Reread it
after every step and whenever your context gets compacted.

I'm going to sleep. You have my approval for all of milestone 3, the crank
fixes, and the milestone 4 parts below. Do them in that order.

How to work:
- Don't wait for me at STOP points and don't ask me questions. If
  something is ambiguous, pick the most reasonable option, write it down
  and continue. Milestone 4 needs a short written plan, not my approval.
- Don't end your turn until everything is done or you've truly run out
  of things you can do.
- If a part gets stuck after a few real attempts, commit it as is, move
  on, and come back to it at the end.
- Commit locally to milestone-3 after every step, even if tests fail. Then
  start the message with "WIP:" and list the failures. Use the same branch
  for milestone 4.

Crank fixes, before shaping the block's center main web:
- Stock cranks have 6 counterweights, not 8. Remove the two beside the
  center main (rear web of throw 2, front web of throw 3). Sources:
  Engine Builder, "LS Blocks, Main Caps & Bearings" (2021), and
  EngineLabs on the Dart SHP LS Next Pro. No LS6-specific source found.
- Main drilling is 24.5 mm (0.965 in), from the rear, through every main
  except the first. The front main is solid. Source: Engine Builder,
  "Clearing the Confusion Concerning GM Gen III Crankshafts" (2010).
- If the block is already built, recheck it against the corrected crank.

Milestone 4, all specific to a 2002 Z06 with the 6-speed manual:
- Crank ends: the real front snout, rear flange and 24x reluctor wheel.
- Timing chain with crank and cam sprockets. Exactly 2:1, turning with the
  crank and cam, with the links visibly traveling. Animate it cheaply: the
  motion repeats every link pitch. Leave the front cover off.
- Harmonic balancer: the Corvette version, not truck or Camaro.
- Flywheel with ring gear, not an automatic's flexplate. Clutch not needed.
- Starter motor, in its correct position on the block, pinion at rest and
  not touching the ring gear.
- Research tooth counts, diameters, offsets and positions. Same source and
  confidence rules. Never invent a number silently.
- Add them to the collision check, exploded view, part list and README.

File size: use meshopt compression on the site's GLB before coarsening
shapes. If it still doesn't fit, you may raise the site limit from 3 MB to
4 MB and the GLB limit from 2.2 MB to 3.2 MB. Tell me if you did.

Limits:
- Do not push, merge, deploy or publish anything.
- Leave my other files and projects alone. Temp folders, package caches
  and this project's usual tools are fine.
- Apart from those size limits, never loosen a test. Never change a
  published value to get a pass.

When done, leave me a morning report: what changed, test results,
clearances, compression ratio, file size, choices you made for me,
anything unfinished, and screenshots of all views plus the front and rear
of the engine.
```

The approved milestone 3 plan is in Claude Code's plan file, outside the repo.

# Progress

Update this after every step.

- [x] M3 step 1: vertices packed into 16-bit positions and 8-bit normals. GLB 1,882,456 -> 1,353,944 bytes.
- [x] File size: meshopt compression, lossless. With the heads added, 1,712,628 -> 699,820 bytes. No limit raised.
- [x] M3 step 2: heads, gaskets, head bolts. Chamber 65, intake runner 210, exhaust runner 75 cc from the finished shapes.
- [x] Crank fixes: six counterweights, main drilling 24.5 mm from the rear, front main solid.
- [x] M3 step 3: block, main caps, main and cam bearings.
- [x] M3 step 4: full collision check, 31,475 pairs at every degree, no parts intersect. Exploded offsets set.
- [ ] M3 step 5: covers, intake and fuel rails. Drafted outside the repo.

# Choices made for Amogh

- Main head bolts all share one seat height, 2.9 in above the deck. Chosen because the same head casting later used ten 100 mm bolts, so the seat must be low enough for those.
- The rocker rail is drawn as part of the head. The real one is a separate steel strip.
- Spark plugs aren't modeled, so the heads have open plug holes.
- Head gasket: 0.051 in thick, 3.920 bore (Chevrolet catalog, seen through search), not the 0.054 that would land closer to 10.5:1.
- Removing the two counterweights beside the center main makes no more room for the block's center web: the crank arms still sweep 3.13 in, against 3.05 for the counterweights.
- The two short head bolts per head go in holes 9 and 10 (Summit). That those are the outboard ones at each end is my reading.
- The crank flange is taken as the narrow one, 0.857 in past the rear main (forum), flush with the block's rear face.
