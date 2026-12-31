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

## Progress

- [x] Room made at the front and rear. 57,817 pairs, no overlaps, assembled or exploded.
