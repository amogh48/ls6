# Milestone 5: close the engine and light it

Working notes. The approved scope, the choices made while building, and what is still open.

## Scope

- **Oil system:** pump with turning gears, pickup tube, windage tray, pan, filter.
- **Covers and front:** front, rear and valley covers, two valve covers, chain damper, cam retainer plate, four lifter trays.
- **Ignition:** eight plugs, coils and wires, two coil brackets.
- **Throttle body.**
- **Spark flash:** each plug's tip lights at the start of its power stroke.
- **Not included:** exhaust manifolds, water pump, belt, alternator, power steering pump, A/C compressor, clutch, sensors, wiring harness, dipstick, engine mounts.

## Rules

- Every dimension has a source and confidence in `data/ls6.toml`. Only estimates get adjusted.
- Size limits don't move: model 2.2 MB, site 3 MB.
- No test is loosened to get a pass.
- Commit locally after every step. Nothing is pushed or published until Amogh says so.

## Choices

1. **The block grew at both ends, not only the rear.** The plan moved the rear face back 0.55 in. That would have left the driver side head hanging past a block 20.43 in long. Moving the front face forward 0.33 in and the rear back 0.22 in keeps the listed length, fits the 21.66 in pan behind the balancer, and leaves more room for the oil pump. The front head bolts now sit inside the block instead of in bosses that stuck out into the timing cover. Everything measured from the front face, such as the balancer and crank bolt, moved with it.
2. **The chain damper stays, with a doubt on record.** GM sold one for the LS1 and LS6 (88958607). Owners disagree on which blocks had it, or even had the holes for it, from the factory. Nothing found settles it for a 2002 LS6, so its card says so.
3. **The pan drawing goes in as estimated.** It is labeled "Corvette LS1", and nothing found proves the 2002 LS6 pan matches it.
4. **The pump's offset is solved, not looked up.** The usual shortcut formula gives a pump 1.7% too small, so the offset comes from the chamber areas themselves.
5. **The valve cover bolts go into posts on the head,** between each cylinder's two rockers. The real ones are down the middle too, but their exact places and the posts are estimates.
6. **The windage tray hangs lower than first drawn.** The rods come within 0.02 in of a tray that sits right under the main cap bolts, so those bolts' heads got taller and the trough deeper. Rods now clear it by about 0.1 in.
7. **The intake's square throttle mount is now a three-bolt one,** matching the listed throttle body. Its flange is wider than the neck behind it. When both had the same radius, the CAD engine silently dropped the lower bolt ear, and only the bolt test noticed.
8. **The flash is painted, not added as light.** Added light disappears against the pale piston crowns. It is brightest at top center and gone 30 degrees later.
9. **Wires are red.** GM sold a red set for later LS6 engines, seen only in search results.
10. **Steps 3 to 6 are one commit.** The oil system, covers, ignition and flash share the same files, so splitting them would have meant committing states that were never tested.
11. **Exploded parts were spread further apart** at the front, rear and filter. Eight pairs touched when fully exploded, such as the balancer and oil pump.
12. **The oil pump's outer gear doesn't end a cycle where it began.** It ends 16 teeth on, which looks the same. The test that every part returns to its start skips this one, and a new test compares its teeth instead.

## Progress

- [x] Room made at the front and rear. 57,817 pairs, no overlaps, assembled or exploded.
- [x] Oil system, covers, small parts, ignition, throttle body and flash drawn, placed and tested part by part.
- [x] Full check: 111,948 pairs at every degree and the fully exploded view, no overlaps. Tightest gap that isn't meant to touch: 0.042 in, a head bolt to the valley cover.
- [x] Tests: 228 short, 13 long, the report test and 88 viewer tests pass. 5 viewer tests are skipped by design.
- [ ] Try it on a real iPhone. It draws about 820,000 triangles now, up from 720,000.
- [ ] Publish.
