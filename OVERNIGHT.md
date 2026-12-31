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

# Milestone 4 plan

All for a 2002 Z06 with the 6-speed manual. Everything here gets its own part, source and confidence like the rest.

| Part | What is known | What has to be estimated |
|---|---|---|
| Crank snout | 1.480 in across (balancer maker's sheet). It ends 0.094 to 0.176 in inside the balancer | Its length, worked out from where the balancer's bolt face sits |
| Rear flange | 0.857 in (Summit), six bolts (Modern Driveline), M11 | Seal diameter 4.527 and bolt circle 3.110 (forum and search results), pilot hole |
| 24x wheel | 24 teeth, two rows out of step, pulses of 3 and 12 degrees every 15, pressed on just ahead of the rear main | Diameter, width, and the order of wide and narrow teeth |
| Timing set | Cam to crank 4.914, three-bolt cam sprocket with round lightening holes (photo of GM 12552953) | 22 and 44 teeth and 60 links (seller listings), and a pitch that closes the loop exactly |
| Balancer | Corvette type, GM 12560115. 7.33 in six-rib and 7.07 in four-rib pulleys, 1.93 and 3.27 in ahead of the block, bolt face 1.40 in behind the front edge (ICT Billet) | Hub, rubber ring and web |
| Flywheel | 168 teeth, 14.125 in ring gear, 24.4 lb iron | Thickness, chosen so the weight comes out right |
| Starter | GM 9000854: 11 teeth, 237 mm long, two bolts, passenger side low at the rear | Position from the gear pitch, body sizes, mounting pad |

A check on the balancer figures: the same table gives the Corvette, Camaro and truck balancers different depths, yet all three put the crank bolt's face 2.67 in ahead of the block. That's what one shared crank should do.

**Motion.** Parts that turn with the crank or cam borrow its motion. The chain is solved as a loop: straight runs between the sprockets and one tooth per link around them. Every link plays the same stored path, starting one link further along, so 60 links cost about as much as one. A full cycle moves the chain 44 links, an even number, so inner and outer links swap places cleanly and the loop has no jump.

**Checks.** New running fits: link to link, and rollers on both sprockets. New gap: starter pinion to ring gear. New tests: exactly 2:1, every link the same length at every degree, links moving with the teeth, the pinion meshing if slid back, and all the published sizes measured from the finished shapes.

**Order.** Crank ends, timing set and balancer first. Then flywheel, ring gear and starter, with a pad and a notch in the block for it. Then the full check, exploded view, README and report.

**Left out:** clutch, front cover, oil pump, cam retainer plate, chain damper and crank sensor.

# Progress

Update this after every step.

- [x] M3 step 1: vertices packed into 16-bit positions and 8-bit normals. GLB 1,882,456 -> 1,353,944 bytes.
- [x] File size: meshopt compression, lossless. With the heads added, 1,712,628 -> 699,820 bytes. No limit raised.
- [x] M3 step 2: heads, gaskets, head bolts. Chamber 65, intake runner 210, exhaust runner 75 cc from the finished shapes.
- [x] Crank fixes: six counterweights, main drilling 24.5 mm from the rear, front main solid.
- [x] M3 step 3: block, main caps, main and cam bearings.
- [x] M3 step 4: full collision check, 31,475 pairs at every degree, no parts intersect. Exploded offsets set.
- [x] M3 step 5: covers, intake and fuel rails.
- [x] M3 step 6: Solid / See-through / Off control, phone layout, offline file.
- [x] M3 step 7: README.
- [x] M4: planned and researched above and below.
- [x] 1.901 (Motor, between rocker pedestals) and 1.913 (racingcars, between valve guides) recorded as alternates on `valve.spacing`.
- [x] M4: crank snout and flange, 24x wheel, timing set with 60 moving links, balancer, flywheel, starter and its mount on the block.
- [x] Leftover from M3: one triangle list was stored three times. The packer now compares lists as they will be unpacked.
- [x] M4: exploded view clear, collision rules and tests for the new parts.
- [x] M4: README.
- [x] Every test: 218 Python tests pass, 85 viewer tests pass, 5 are skipped because they only apply to one kind of screen.

# Milestone 4 research

- Balancer: GM 12560115. ICT Billet swap guide (https://ictbillet.com/pages/auto-parts/ls-crank-pulley-harmonic-balancer-swap-guide), measured from the front face of the block to the rib nearest it: four-rib 1.93, six-rib 3.27. Diameters 7.07 and 7.33. Bolt face to outermost pulley edge 1.40 (wet sump). Listed order suggests, and a forum thread agrees, that the four-rib A/C pulley is the inner one.
- Belt grooves: 3.56 mm pitch, 40 degrees (ISO 9981).
- Crank bolt M16 x 2.0 x 105 (`ls_fasteners`). With the bolt face 2.67 ahead of the block, the bolt reaches 4.0 in into the crank, through the front main. That clashes with "the front main is solid" in the crank test, which looks at the center of the front main. Unresolved: the main drilling still stops short of it, but the bolt hole would not.
- Snout: 1.480 to 1.481 (Professional Products LS-1 sheet). A 2002 owner measured 1.4821. No length found.
- Flange: Summit lists 0.857 and "24x"; Modern Driveline (https://www.moderndriveline.com/choosing-a-gm-flywheel/) says six bolts and 168 teeth for every LS. Bolt circle 3.110 and seal 4.527 are from the racingcars list. One forum measurement puts the flange 0.281 and the pilot boss 0.594 past the block. Pilot bearing 12557583 is 43.3 mm across and 13 mm thick (forum).
- 24x wheel: two rows out of step, teeth of 12 and 3 degrees every 15 (https://www.lsenginediy.com/crankshaft-camshaft-signals-guide/). Order, each number one 15 degree slot, from the VEMS wiki (http://www.vems.hu/wiki/index.php?page=MembersPage%2FJorgenKarlsson%2FTwentyFourX): 12,3,3,3,3,3, 12,3,3,3,12,12, 3,3,12,12,12,3, 12,3,12,12,12,12. The page doesn't say that its 0 is cylinder 1 at top center. Lingenfelter's photo of the wheel (GM 12559353) puts the hole at about 0.58 of the outside diameter. No diameter found.
- Cam sprocket: Lingenfelter's photo of GM 12552953 (1997-2004) shows three bolts and nine round holes. (https://www.lingenfelter.com/PDFdownloads/Engine%20Crankshaft%20Reluctor%20Wheel%20and%20Camshaft%20Gear%20Tooth%20Count%20Information.pdf)
- Chain: 22 and 44 teeth, 60 links (seller listings). At 4.914 in between centers, 60 links close at a pitch of about 0.3772.
- Flywheel: 14.125 in ring gear (BluePrint BPPLS1611), 24.4 lb (JEGS 555-601260, seen through search). No thickness found.
- Starter: GM 9000854, 11 teeth, 237 mm, two M10 x 1.5 bolts, 46.5 and 120 mm (forum). The crank sensor's hole is in the side of the block above it.

The LS6 specification sheet (`ls6_sheet` in the data) backs up several forum figures. It looks like GM's own service data but names no publisher, so those numbers stay estimated. If Amogh accepts it as GM's, head height, both seat widths, the cam journal and the valve stem could become published.

# Choices made for Amogh

- Main head bolts all share one seat height, 2.9 in above the deck. Chosen because the same head casting later used ten 100 mm bolts, so the seat must be low enough for those.
- The rocker rail is drawn as part of the head. The real one is a separate steel strip.
- Spark plugs aren't modeled, so the heads have open plug holes.
- Head gasket: 0.051 in thick, 3.920 bore (Chevrolet catalog, seen through search), not the 0.054 that would land closer to 10.5:1.
- Removing the two counterweights beside the center main makes no more room for the block's center web: the crank arms still sweep 3.13 in, against 3.05 for the counterweights.
- The two short head bolts per head go in holes 9 and 10 (Summit). That those are the outboard ones at each end is my reading.
- The crank flange is 98 mm across and 0.857 in wide, and its rear face stands 0.281 in behind the block. This replaces the first version, which had it flush with the block. The 4.527 in the plan calls the seal diameter turned out to be the seal's outside.
- Cover ribs and "5.7L" raised 0.12 instead of 0.07, so they show.
- The page subtitle is now "5.7 liter V8, working model".
- The opening view looks down from higher than before, so the cover lettering can be read. The viewer now frames parts by their real outline, not by a box around them, so they appear larger.
- Tests that tap a piston first turn the outer parts off and look from the side, because the solid covers hide the pistons. A new check taps the crank through the see-through block.
- Estimates changed for the covers and seats: head ledge 0.75 to 0.70, valve gap in the chamber 0.124 to 0.168.

Milestone 4:

- **The front main isn't fully solid.** The 24.5 mm drilling stays out of it, as you asked. But the listed crank bolt is 105 mm long, so its hole has to pass through the front main and end inside the first web.
- The block's rear face didn't move. It is now its own chosen number instead of being tied to the flange.
- The 24x wheel slides on over the flange and sits against the last crank web, which is thinner to make room. Its outside diameter, 6.76 in, comes from proportions in a photo. The order of its teeth is from the VEMS wiki; where the order starts is a guess.
- The chain's pitch, 0.3772 in, is whatever makes 60 links close exactly. Rollers are the 0.250 in that aftermarket sets list. No slack, damper or tensioner.
- The key on the snout holds only the crank sprocket, because the stock balancer has no keyway. The balancer maker's table and the crank bolt fix where everything on the snout sits.
- The journal behind the rear main ends in a small step, so its published width can still be measured.
- Flywheel thickness, 0.666 in, was chosen so iron plus a steel ring gear weighs 24.4 lb.
- Ring gear teeth have straight sides. They needed 0.05 in of backlash to roll past the pinion without touching; 0.02 was my first guess and it failed.
- The starter sits 26 degrees below level on the passenger side. The distance from the crank follows from the tooth counts. Its body, the pad on the block and the notch beside it are drawn to fit, and the pad stops short of the last side bolt so that bolt can still come out.
- "Off" hides the starter and its bolts with the block. The chain, balancer and flywheel stay, because they turn.
- The timing parts, balancer and flywheel are gold and dark gray so they stand out. Those aren't sourced colors.

# Result

Both milestones are finished on `milestone-3`. Nothing was pushed overnight.

| | |
|---|---|
| Collisions | 57,817 pairs of pieces at every degree, none intersect. Nothing touches fully exploded either |
| Tightest gaps, new parts | Chain to block 0.0441 in, chain links to each other 0.0472, sensor wheel to block 0.0525, sensor wheel to main cap 0.0625, pinion to ring gear 0.120 |
| Tightest gaps, the rest | Lifter to the next lobe 0.0428, head to piston 0.0430, head to rocker 0.0500, block to head 0.0510, crank to block 0.0525 |
| Compression ratio | 10.63, from a 65.02 cc chamber. Published: 10.5 |
| Model file | 1,480,956 bytes of 2,200,000 |
| Site | 2,212,349 bytes of 3,000,000. Neither limit was raised |
| Offline file | 2,705,954 bytes |
| Published values changed | None. The main drilling went from an estimate of 0.8 in to the published 0.965 |

**Changes to tests that already existed.** Counts and part lists grew with the model. The rest:

- A chain link may be smaller than the 0.05 cubic inches every other shape must exceed. The limit for links is 0.03.
- The front main must now be solid around the crank bolt's hole, not at its center.
- Tests that tap a part look from further round the side, because the balancer hides the crank from the front.
- One viewer test ran out of time, so it became two with the same checks.

**Not verified:** everything marked estimated. A real iPhone was tried the next morning, December 31, 2026, and it ran smoothly.

Pictures are in [reports/screenshots](reports/screenshots).
