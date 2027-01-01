# LS6 explorer

An interactive 3D model of the 2002 Corvette Z06's LS6 engine, from the oil pan to the red engine covers, with the crankshaft, camshaft, pistons, rods and valvetrain working inside. The water pump is bolted to the front, with the timing chain and oil pump turning behind the cover next to it. The flywheel and starter are at the back. Each spark plug flashes as its cylinder fires. One crank angle drives every part. Turn it through the full 720° cycle, pull the parts away from each other while they keep moving, or show one cylinder at a time. Tap any part to see its dimensions and where each number came from.

The page opens on the complete engine. **Solid**, **See-through** and **Off** decide how the block, heads and covers are drawn, so you can watch what happens inside. The flashes show in the last two.

Two charts follow the crank. One shows valve lift for the cylinder you picked. The other shows which stroke each of the eight is on, in firing order.

The **Learn** tab holds short lessons that use the model itself. The first shows why a four-stroke engine needs two turns of the crank. The second asks which of two cylinders fires next, and ends with the firing order of all eight. The third starts at one moving valve and follows the push back, part by part, to the camshaft and the crank. The fourth opens the front of the engine and shows how two gears move its oil. They work on phones too, held upright or sideways. [More about lessons](#lessons).

The cards of 13 main components also have a **How it works** row: what the part does, what drives it, what it drives, and what would go wrong without it. Most have a button that opens the lesson step where you can see it working.

It's a static page, built for desktop Chrome and iPhone Safari.

> [!IMPORTANT]
> **The tests prove that the model matches its own data file and that the mechanism holds together.** Displacement, valve lift, valve timing and piston height come out as listed, compression ratio and head volumes match the published ones, the cylinders fire in the right order, and nothing collides. **They do not prove that the estimated shapes match a real LS6.** 869 of the 971 dimensions are estimates, and [every one is listed below](#estimated-items).

**See it live:** <https://amogh48.github.io/ls6/>

**Status:** everything described above is finished. The engine has run smoothly on a real iPhone, and the lessons have been tried on one too. The exhaust manifolds, belt, belt-driven accessories and clutch aren't modeled.

This is an unofficial, personal project. Corvette and Z06 are trademarks of General Motors, which has no part in it.

## Run it

You need [Node.js](https://nodejs.org) 22.12 or newer. The 3D model is already in the repo, so Python isn't needed just to look at it.

```
npm ci
npm run build
npm run phone
```

Open <http://localhost:4173/ls6/>. To use a phone on the same network, open the `Network` address the last command prints. That command shares the page with your local network until you stop it with Ctrl+C.

`npm run build` also writes `dist/offline.html`, a single file that opens without a server.

To work on the viewer, use `npm run dev` and open <http://localhost:5173/ls6/>. It reloads as you edit.

Every change to `main` is built and published to GitHub Pages by [.github/workflows/pages.yml](.github/workflows/pages.yml). It doesn't run the tests, so run them before you merge.

### Change the model

You also need [uv](https://docs.astral.sh/uv/), which installs Python 3.12 by itself. The project is pinned to that version because the CAD library doesn't support the newest one, 3.15.

Every dimension is in [data/ls6.toml](data/ls6.toml). Edit it, then run these in order:

| Command | What it does |
|---|---|
| `uv sync` | Installs the Python tools. Only needed once |
| `uv run ls6-build` | Builds the shapes and motion into `viewer/public/models/ls6.glb`, and writes [reports/rocker.md](reports/rocker.md) |
| `uv run ls6-check` | Checks every pair of parts at every degree, and writes [reports/clearance.md](reports/clearance.md) |
| `uv run scripts/estimates.py` | Updates the list of estimates in this file |
| `uv run scripts/lessons.py` | Checks the lessons and notes against the new model and packs them. Always run it after `ls6-build` |
| `npm run build` | Rebuilds the site and the offline file |

Two settings at the top of the data file switch between sources that disagree:

- `lift_set` picks the cam lift: `summit` (0.555 / 0.551), `sdparts` (0.551 / 0.547) or `chevrolet` (0.550 / 0.550).
- `pushrod_length` picks how the listed 7.385 is measured: `gauge` or `overall`.

## Lessons

A lesson is a few steps. Each one sets up the engine, asks or shows something, and leaves every control working. Your own view is saved when a lesson starts and comes back exactly when it ends. The **Parts** tab pauses a lesson.

A lesson has its own link, such as `#learn/fires-next` at the end of the address. It opens at the first step.

On a phone, the engine stays on top with the crank slider and live values under it, and the lesson card scrolls below. Held sideways, the engine is on the left and the lesson on the right.

Each lesson is one file in [data/lessons](data/lessons). To add or change one:

1. Edit the file. Each step describes its whole scene: crank angle, cylinders, parts, camera and words. [fires-next.toml](data/lessons/fires-next.toml) is a complete example, and the top of [scripts/lessons.py](scripts/lessons.py) lists every setting.
2. Run `uv run scripts/lessons.py`. It stops at the first thing that's wrong and names the step.
3. Run `npm run build`, then open the Learn tab.

Two rules keep lessons honest. A decimal number can't be typed into the words. Write `{intake_lift 1@360}` and the script fills in cylinder 1's intake lift at 360° from the model, or `{crank.stroke}` for a published dimension. It refuses an estimated one. Everything a step claims about the engine also goes under `facts`, and the script checks each one. A claim the model can't show needs a `source`, which appears under **Go deeper**.

### Notes on parts

The **How it works** rows come from one file, [data/notes.toml](data/notes.toml). Every line names its sources, or says `model` when the model itself shows it. The same script checks and packs them, and refuses a line without a source, an estimated dimension, or a button to a step that never shows the part. A part without a note keeps its card as it was.

## Test it

```
uv run pytest
npx playwright install chromium webkit
npm run build
npm test
```

The second line downloads the test browsers and is only needed once. `npm test` checks the built site, so build first. On an 8-core PC, `uv run ls6-check` takes about nine minutes, `uv run pytest` about fifteen and `npm test` about five. On a smaller machine, use `uv run pytest -n 2`.

| What is tested | How |
|---|---|
| Displacement | All eight strokes are measured from the exported motion. They must add up to 345.8 cubic inches |
| Firing order | Each exported piston must reach top center with both valves shut in the order 1-8-7-2-6-5-4-3, 90° apart |
| Crank layout | A reversed crank, a wrong firing order or wrong cylinder numbering must be refused when two rods can't share a journal |
| Joints | Rods, wrist pins, lifters, pushrods, rockers and valves must stay connected in all eight cylinders, at every degree |
| Piston height | The top of cylinder 1's exported piston must sit 0.008 in above the deck at top center |
| Compression ratio | Worked out from the finished head, gasket, bore and stroke. It must round to 10.5 or 10.6; the published figure is 10.5 |
| Chamber and ports | The combustion chamber and both ports are measured from the finished head. Each must be within 1% of the published 65, 210 and 75 cc |
| Head bolts | The published lengths must pass through the head and reach thread without touching the bottom of the hole |
| Valve seats | All 16 valves must meet their seats when closed, clear them when open, and line up with the seat's full width |
| Valve lift and timing | A roller is run around all 16 exported cam lobes and then through the linkage. All three lift sets are tested |
| Rocker and pushrod | The linkage is rebuilt from the printed numbers in `reports/rocker.md` and must close within 0.002 in |
| Timing chain | The teeth on the finished sprockets are counted, 22 and 44, and the crank must turn exactly twice for each turn of the cam. All 60 links must stay one length and joined, with every pin on a sprocket sitting in a tooth gap |
| Oil pump | The spaces between the finished gears must open and close by 0.95 cubic inches a turn, within 2%. The outer gear must turn exactly 8/9 as fast as the crank |
| Water pump | The published depths, pulley and bolt spacing are measured from the exported shapes. All six bolts must end in solid block. The passages must lead from hose to port without leaking or joining each other, and the pulley must turn opposite to the crank |
| Oil pan | Its lengths and depths are measured on the exported shape, and it must sit flush with the back of the block |
| Cover bolts | Every bolt with a published length must reach thread without touching the bottom of its hole |
| Spark plugs and wires | The gap must measure 0.040 in, and each wire must join its own cylinder's plug and coil |
| Spark flash | Each plug may light only in the first 30° of its own power stroke, in firing order, with its piston at the top |
| Balancer, crank ends, flywheel | The published sizes and positions are measured from the finished shapes. The flywheel's volume must come to the listed 24.4 lb |
| 24x sensor wheel | Scanned a quarter of a degree at a time, the way a sensor sees it. Its two rows must fill each other's gaps |
| Starter | The pinion must rest clear of the ring gear, roll through a whole tooth freely if slid back, and jam if moved closer |
| No collisions | All 119,163 pairs of pieces, every degree, assembled. All drawn parts again, fully exploded |
| The checks themselves | A mistimed cam, one mistimed cylinder, a tight bearing, loose and tight ball sockets and a misplaced valve must all be caught |
| Covers | The lettering must read the right way round on both sides, with the fuel line slot on the driver cover and the oil hole on the passenger one |
| Packing | Every triangle and shading direction in the compressed file must match the shape it was made from |
| Lessons | The right answer, the swap after one turn, the crank and cam marks, the firing order, the four pairs and the numbers in the words are measured from the exported parts. Which valves are open in each stroke, the angles where they open and shut, and the size of the gas illustration are too. So are the camshaft lesson's lifter rise and valve lift, at every degree, and the one lobe in its slice. In the oil pump lesson, every space between the gears is measured at every degree: where it grows, where it shrinks and how tightly the teeth close it off. 99 kinds of mistake in a lesson or a note must be refused |
| Lessons in the page | Every step's scene and values, what stays hidden before you answer, pausing, resizing, links, the keyboard, and reduced motion. Ending from any step must put back the view, camera and controls exactly |
| Lessons on a phone | Every step of every lesson, upright and sideways. Back, Next, Play and the slider must stay in reach, no value may be cut off, and the engine must keep one size of window throughout. Pausing and ending must give back the exact view |
| Side by side | Each half must show only its own cylinder, from the same angle and lit the same way. A click must pick the cylinder in that half |
| A slice of a part | From four directions, whatever is drawn must be what a click there finds, and the cut faces must have the right area |
| Notes on parts | All 13 open on their cards with their sources, on a computer and on both phone sizes. Nothing is fetched until the first one opens. Each button must open its step, and ending the lesson must bring back the card and the exact view |
| Next to fire | Eight presses must give the published order, 90° apart, however fast they come |
| Data rules | Every number has a source and a confidence level, and calculated values are recomputed |
| Stale files | The model, the lessons, both reports and this file's estimates must match the current data and code |
| Viewer | Cylinder buttons, the Solid, See-through and Off views, both charts, taps, drags, pinches, layout and offline file, in Chromium and in WebKit at iPhone sizes. It must also run made-up assemblies, with and without repeated parts |

## How it works

`data/ls6.toml` → Python solves the motion and builds the shapes → one GLB file → the viewer plays it.

| Path | Contents |
|---|---|
| [data/ls6.toml](data/ls6.toml) | Every dimension, with its source, confidence and any conflicting values. Also names, colors and exploded offsets |
| [src/ls6/spec.py](src/ls6/spec.py) | Loads the data and enforces its rules |
| [src/ls6/cam.py](src/ls6/cam.py), [kinematics.py](src/ls6/kinematics.py) | Lobe shape, and crank angle to the position of every part in one cylinder |
| [src/ls6/layout.py](src/ls6/layout.py) | Where each cylinder sits, when it fires, and the angles of the crank's journals |
| [src/ls6/parts.py](src/ls6/parts.py) | The moving parts' shapes, in build123d |
| [src/ls6/block.py](src/ls6/block.py), [castings.py](src/ls6/castings.py), [covers.py](src/ls6/covers.py) | The block and its caps, the heads and gaskets, and the intake, fuel rails and covers |
| [src/ls6/oiling.py](src/ls6/oiling.py) | The oil pump, pickup tube, windage tray, pan and filter |
| [src/ls6/cooling.py](src/ls6/cooling.py) | The water pump, its pulley and gaskets, and the thermostat housing |
| [src/ls6/closeout.py](src/ls6/closeout.py) | The front, rear, valley and valve covers and what they hide, the ignition parts and the throttle body |
| [src/ls6/timing.py](src/ls6/timing.py) | The chain's path, its links and both sprockets |
| [src/ls6/ends.py](src/ls6/ends.py) | The crank's snout and flange, balancer, sensor wheel, flywheel and starter |
| [src/ls6/export.py](src/ls6/export.py), [glb.py](src/ls6/glb.py) | Writes the GLB |
| [scripts/meshopt.mjs](scripts/meshopt.mjs) | Compresses the GLB, and undoes it for the tests |
| [src/ls6/collide.py](src/ls6/collide.py) | The collision check |
| [data/lessons](data/lessons), [data/notes.toml](data/notes.toml), [scripts/lessons.py](scripts/lessons.py) | The lessons, the notes on parts, and the script that checks and packs both |
| [viewer/](viewer/) | The Three.js page and its tests |
| [lesson.js](viewer/src/lesson.js), [learn.js](viewer/src/learn.js), [labels.js](viewer/src/labels.js) | In `viewer/src`: runs a lesson, draws its card, and names parts in the view |
| [scripts/offline.mjs](scripts/offline.mjs) | Packs the site into one file |

Lengths are in inches. Crank angle 0 is cylinder 1 at top dead center, starting the power stroke. The crank turns clockwise seen from the front. Odd cylinders are on the driver side and even ones on the passenger side, with 1 and 2 at the front.

## Decisions

**Confidence levels.** *Published* means a manufacturer, retailer or magazine states it. *Calculated* means it follows only from published values. Everything else is *estimated*, including anything found only on a forum and anything worked out from another estimate. The loader enforces this, and marks a calculated value estimated as soon as one of its inputs is. When sources disagree, the other values are kept as alternates.

**Only estimates get adjusted.** When parts didn't fit or collided, an estimated shape changed. Published values never did.

**One source of motion.** Python works out every position once, at each degree, and stores it in the GLB. The viewer only plays it back, so what you see is what the tests checked.

**One cylinder is solved, then reused eight times.** Each cylinder is the same mechanism at a different point in the firing order. The passenger bank is the driver bank turned half round, not mirrored, so both use the same shapes. Only its rods and wrist pins need their own motion, because they lean the other way.

**The crank's shape comes from the firing order.** A rod journal points up its cylinder's bore at top center, and two rods share each journal. Counting clockwise from the front journal, that puts the four at 0°, 90°, 270° and 180°. The build stops if a pair can't share one. This doesn't prove the firing order: the older 1-8-4-3-6-5-7-2 fits the same crank, so the order rests on its sources.

**Each shape is stored once, then compressed.** Every cylinder points to the same shapes and the same motion. [meshoptimizer](https://github.com/zeux/meshoptimizer) then packs the file without rounding anything, and the browser unpacks it. Corner positions are stored in steps of at most 0.0006 in.

**Collision results are reused only when the motion matches.** Many of the 119,163 pairs repeat, such as each cylinder's piston and valve. Pairs with the same shapes and the same relative motion at all 720 degrees are tested once. Any pair that moves differently gets its own test.

**A real linkage.** Lift travels from lobe to roller, lifter, pushrod, rocker and valve. It isn't lobe lift times 1.7. The ratio does come out flat at 1.700, but only because the rocker estimates were chosen that way. It says nothing about a real rocker.

**Cam timing is 120° / 115°.** The published 117.5° lobe separation doesn't set timing by itself. These centerlines come from an unsourced forum table that averages to 117.5°.

**The lobe curve is the smoothest one that fits.** It passes through the listed lift and durations. GM's real profile isn't public.

**The pushrod's 7.385 is read as gauge length.** The source doesn't say how it's measured. One owner measured a stock rod at exactly 7.385 that way. The other reading moves only the lifter's seat height, by 0.033 in.

**The valves aren't centered on the bore.** The intake sits 0.83 in to one side and the exhaust 1.08 in to the other, from a forum reading of an aftermarket head. The intake is in front on the driver side, and the exhaust on the passenger side. An even split would push the intake valve 0.035 in into the bore wall.

**The combustion chamber has a step in its roof.** The exhaust valve's face sits 0.049 in lower than the intake's. A roof that follows only the intake valve would cut away half of the exhaust seat.

**Rocker spacing stays at 1.910 in.** Motor Magazine gives 1.901 between the rocker pedestals, and another list gives 1.913 between the valve guides. Neither is the distance between valves, so the model keeps the one that is.

**The crank has six counterweights.** The two beside the center main are left off, as on a stock crank. Its center drilling runs from the rear and stops before the front main. The long crank bolt's hole does pass through that main, from the front.

**The chain's pitch was solved, not looked up.** At the published 4.914 in between crank and cam, a loop of 60 links on 22 and 44 teeth closes only at 0.3772 in. A common 3/8 in chain would need 60.15 links. No slack is drawn, so both runs are straight.

**Every chain link plays the same path.** It is one trip around the sprockets, stored once, and each link starts one place further along. A full cycle moves the chain 44 links, an even number, so inner and outer links land on their own kind and the loop repeats without a jump.

**The balancer is the Corvette's.** Trucks and Camaros use other depths. Its belt grooves are placed from the front of the block, using a balancer maker's table. The same table puts the crank bolt's face in one place for all three cars, as one shared crank should.

**The crank flange stands 0.281 in behind the block,** from one owner's measurement. It is 98 mm across, the inside of the listed rear seal. The sensor wheel's hole is just wide enough to slide over it.

**The flywheel's thickness was chosen to give the listed 24.4 lb.** Only its weight, tooth count and ring gear diameter have sources.

**The starter's place comes from its gears.** 11 and 168 teeth fix how far it sits from the crank. Its angle and body are estimates. The pinion is drawn at rest, 0.12 in ahead of the ring gear.

**The chain damper is drawn, with a doubt.** GM listed one for the LS1 and LS6, but owners disagree on which blocks had it from the factory. Its card says so.

**The oil pump's gears were solved from its listed volume.** A seller lists 0.95 cubic inches a turn and a 10.7 mm gear. The distance between the two gears' centers follows from those. The usual shortcut formula comes out 1.7% low, so the volume is worked out from the spaces themselves. The tooth counts, 8 and 9, are listed only for the same maker's larger pump. The outer gear finishes each cycle 16 teeth on from where it began, so it looks the same and the loop repeats without a jump.

**The block's front and rear faces were placed to fit the oil pan.** A drawing gives a 21.66 in pan that ends flush with the back of the block. The block's own listed length stayed the same.

**The front of the block has a pocket for the timing chain.** A drawing puts the back of the water pump 0.54 in from the block, and a listing gives the stock front cover a depth of about half an inch. The chain can only fit under that cover if it sits mostly inside the block. So the front face is 0.5 in ahead of the pocket's floor, where the chain and oil pump are mounted. That's worked out from two depths. No drawing found shows the pocket itself.

**The water pump turns without its belt.** On a real engine, a belt runs over its smooth pulley and turns it the opposite way to the crank. Published pulley sizes give about 1.25 turns for each turn of the crank. The model uses exactly 1.25, because the pump's six vanes then look the same each time the cycle restarts. The cards say the belt isn't modeled.

**The water pump is hollow for a reason.** Its housing is drawn as walls around its two sets of passages: cool water in to the impeller and out of the lower ports, and hot water in through the upper ports and out to the radiator. A test checks that the two never meet. The route comes from GM's installation guide, as quoted on a forum.

**The spark is drawn later than a real one, and lasts longer.** A real plug fires a little before its piston reaches the top, by an amount that changes with speed and load. The flash starts at the top and fades over 30° so that you can see it.

**The covers are drawn from photos.** Their sizes and lettering are estimates. The metal covers, coils and wires go clear in See-through, because they sit in front of the rockers. The spark plugs stay.

**The piston rings are a separate part.** Their 0.002 in gaps are thinner than a pixel, so they showed as dashed lines when the rings matched the piston. Dark rings fix that without changing a dimension. "Color by confidence" darkens them too.

**The viewer knows nothing about engines.** Every name, color, range, cylinder number and stroke comes from the GLB, and every word of a lesson from its own file, so another assembly needs no viewer changes. The `/ls6/` address is set only in [viewer/vite.config.js](viewer/vite.config.js).

**A lesson step describes its whole scene, not a change from the last one.** Back, Resume and Restore view can then rebuild any step from nothing, whatever was on screen.

**Lessons hide an answer until you've had a go at it.** Stroke names, valve readings and the spark flash stay out of sight, and turning the crank past the answer counts as finding it. The valves themselves are never hidden, because they are the clue.

**The gas in the four-stroke lesson is an illustration, and says so.** Without it, "squeeze" is hard to see. It's one see-through block above the piston, sized by the published bore, stroke and compression ratio and tinted by stroke. Its label calls it an illustration, a line in the card says it isn't a simulation, and a checkbox removes it. It appears only in that lesson.

**The oil in the oil pump lesson is an illustration too.** It's a flat ring in two colors, hidden inside the metal of both gears, so it shows only where there really is a space. The colors stay put while the gears turn: one for the side where the spaces grow, one for the side where they shrink. It has the same kind of label, note and checkbox as the gas.

**Lessons look through a longer lens.** The two cylinders in "Which cylinder fires next?" sit at different distances from the front of the engine. Seen from further away, they come out the same size and height, so the only visible difference is the valves.

**Side by side is one engine drawn twice.** For the second half, the whole model is moved so cylinder 6 stands exactly where cylinder 1 does, and everything else is hidden. That works because every part of a cylinder shares one position and angle in the file. There is no second model to load or keep in step.

**Chalk marks are drawn by the viewer, not modeled.** They follow the surface of the part they are on and disappear when the step ends, so they never count as part of the engine.

**A note can open a lesson in the middle, but a link can't.** Someone reading about the pushrod has just been told what it does, so there's no answer left to give away. A shared link always starts at the first step.

**The slice of the camshaft is cut in the viewer, not modeled.** Seen from the front, the first bearing journal hides the lobe behind it. So one step shows only the piece as wide as that lobe. The flat faces where the cut goes through metal are worked out from the shape itself.

**The lifter rise readout is left out of the phone's usual readouts.** It would have added a third row and taken 38 pixels from the engine. The lesson that uses it shows it in its own table.

**On a phone, a lesson sits under the engine instead of sliding over it.** The parts list slides up over the controls, but a lesson needs the slider and the card at the same time. Held upright, the engine keeps about 40% of the height, the same at every step, and the buttons stay at the bottom while the card scrolls. Names go in a row under the engine when that lets it be drawn bigger.

**The GLB is in git and the built site isn't.** The page can then be built without the CAD tools. Each committed version adds about 2 MB to the history for good, so commit it at milestones.

**The site must stay under 3 MB, uncompressed.** The model is 2.0 MB of its 2.2 MB limit, and the whole site is 2.8 MB, so the next large part will need simpler shapes elsewhere or a higher limit. Lessons have their own limit of 120,000 bytes, shared with the notes, and load only when someone opens the Learn tab or a **How it works** row.

## Known limits

- **Most shapes are estimates.** Clearances in the report describe this model. Don't use them for a real engine.
- **The passenger side valve order is disputed.** One forum post puts the exhaust valve in front on that side, and the model follows it. A reply disagrees, but it also says both heads are identical, and turning a head round reverses its order.
- **The pushrod length has an unresolved conflict.** A forum post quotes GM's listing for part 10238852 as 7.325, not 7.385. Neither way of measuring explains the 0.060 difference.
- **The main journal width was only seen in search results.** The forum page with the 0.905 figure refused automated reading, so open it by hand to confirm.
- **Lifter seat height absorbs other errors.** It is set to whatever closes the linkage, so a mistake in any other valvetrain estimate ends up there.
- **The outsides of the castings are drawn, not measured.** The block, heads, intake and covers should look like an LS6, but only their working surfaces have sources: bores, decks, bearing housings, ports, chambers and bolts.
- **The oil pan may not be the LS6's own.** Its drawing is labeled "Corvette LS1". Nothing found proves the 2002 LS6 pan matches it, so its figures are marked estimated.
- **The water pump's height is scaled, and its casting is drawn from pictures.** Its depths, pulley, hose sizes and bolts have sources. How far it sits above the crank was read off a front view drawn to scale, and the bolt positions off a drawing of the pump. The bearing, seal and thermostat inside it aren't modeled.
- **The throttle doesn't move.** Its blade is drawn nearly shut.
- **The crank is simplified.** No source gave the real counterweight shapes, or the lengths of the snout and its key.
- **The sensor wheel's starting position is a guess.** The order of its wide and narrow teeth has a source, but which tooth passes the sensor at top dead center doesn't. No source gave its diameter either.
- **Some sizes were only seen in search results,** because the pages refused automated reading. Their entry in the list of sources says so, and each one is marked estimated.
- **Some parts aren't modeled.** Among them are the exhaust manifolds, belt, alternator, hoses, power steering pump, A/C compressor, clutch, sensors, wiring harness, dipstick and engine mounts. The block has no water jackets or oil passages, and the covers have no gaskets. The rocker rail is drawn as part of the head, though the real one is a separate steel strip.
- **Lessons show motion, not combustion.** The model has no gas, pressure or force. Lessons explain those in words and never claim the engine shows them. The block of gas in the four-stroke lesson follows the piston and nothing else. Its flat top ignores the shape of the combustion chamber, so the shut valves reach into it slightly. The oil pump lesson has no oil in it either, only two colors behind the gears. Oil passages, pressure and the relief valve are explained in words, with sources.
- **Lessons are tighter on a phone.** Longer steps have to be scrolled, and the speed setting is hidden until the lesson is paused or ended. The layout has been tried on one iPhone only.
- **No one new to engines has tried the lessons.** They are written for a beginner, but that hasn't been tested.
- **Parts are rigid.** There's no lifter hydraulics, valvetrain flex or valve float. The lifter rollers don't spin, and the rings stop just short of the bore wall.
- **Some parts pass through each other partway through the explode**, such as the rod and crank. They are clear when assembled and when fully apart.
- **Speed has been tried on one iPhone only.** The full engine was smooth there, water pump included. It draws about 830,000 triangles, or 970,000 in See-through. Older phones may not manage it, and see-through parts take the most work to draw. If a phone struggles, simplify the springs first. They are the largest share.
- **The automated iPhone tests are simulated.** They use WebKit on Windows with made-up touches, which isn't Safari on a phone. After changing the viewer, try it by hand: drag, pinch, tap a part, pick a cylinder, switch charts, rotate the phone, and switch apps and back.
- **A browser test hung once.** A click on a cylinder button timed out in the sideways phone tests. It hasn't happened again, including in 12 repeats, and the cause is unknown.
- **On a phone held sideways, the panel scrolls.** The whole firing-order chart doesn't fit under the lift chart.

## Next step

Measurements from a real LS6 would improve the model most. The ones that matter are the rocker's two arm lengths and pivot height, valve position along the crank, how far the pushrod sits up inside the lifter, and the valve order on each side.

At the ends and underneath, the most useful ones are the crank flange's distance behind the block, the oil pan's width and side pockets, the sensor wheel's diameter, and where the front cover's bolts sit.

After that, the exhaust manifolds and the belt with its accessories would fill the largest gaps on the outside. For the water pump, its height above the crank and its bolt positions matter most.

[MILESTONE-7.md](MILESTONE-7.md) records the choices behind the water pump and the oil pump lesson, and what is still open. [MILESTONE-6.md](MILESTONE-6.md) does the same for the first three lessons. [MILESTONE-5.md](MILESTONE-5.md) and [OVERNIGHT.md](OVERNIGHT.md) record how the engine itself was finished.

## Estimated items

This list is generated from the data file. *Chosen* means no source was found, so the value was picked to look right and to clear its neighbors. *Follows from other values* means it was worked out from other entries by a formula in the data file.

A few estimates aren't numbers:

- The overall outline of every part. The dimensions below set its size, but the form itself is a guess.
- The lobe curve between the listed durations.
- One rocker shape serves both valves, and its bolt is parallel to the valve stem.

<details>
<summary><b>Show every estimated dimension</b></summary>

<!-- estimates:start -->

**869 of the 971 dimensions are estimates.**

**Layout**

| Item | Value | Basis |
|---|---|---|
| Driver side valves, front to rear in each cylinder | intake-exhaust | From [LS1Tech, Valve layout](https://ls1tech.com/forums/generation-iii-internal-engine/1890587-valve-layout.html), [CorvetteForum and LS1Tech valve order threads](https://www.corvetteforum.com/forums/c5-tech/2826563-ls6-exhaust-intake-valve-which-are-which.html). |
| Passenger side valves, front to rear in each cylinder | exhaust-intake | From [LS1Tech, Valve layout](https://ls1tech.com/forums/generation-iii-internal-engine/1890587-valve-layout.html). A reply in that thread disagrees. It also says both heads are identical, and turning one round reverses its order. |

**Block**

| Item | Value | Basis |
|---|---|---|
| Bore length | 5.4 in | Chosen. |
| Block length | 20.43 in | From [Racing Cars wiki, LS1.R 366, street engine figures quoting LS1Tech](http://tech-racingcars.wikidot.com/chevrolet-small-block-iii-ls1-r-366). The source names no end points. |
| Block width | 18.11 in | From [Racing Cars wiki, LS1.R 366, street engine figures quoting LS1Tech](http://tech-racingcars.wikidot.com/chevrolet-small-block-iii-ls1-r-366). The source names no end points. |
| Block past the rear main | 1.0775 in | Chosen. Set so a 21.66 pan reaches from the rear face to just behind the balancer. |
| Block behind the rear main journal, inside the crankcase | 0.02 in | Chosen. |
| Deck past the bore center, outboard | 2.95 in | Chosen. |
| Bank outer wall | 3.6 in | Chosen. |
| Valley floor | 9.65 in | Chosen. |
| Skirt from center | 4.85 in | Chosen. |
| Top of the straight skirt | 0.2 in | Chosen. |
| Skirt depth | 2.6 in | Chosen. The skirt is known to reach below the crank. How far is chosen. |
| Ribs stand out | 0.18 in | Chosen. |
| Rib width | 0.8 in | Chosen. |
| Oil pan rail | 0.35 in | Chosen. |
| Transmission flange from center | 9.055 in | Follows from other values. |
| Transmission flange top | 9 in | Chosen. |
| Transmission flange shoulder | 3 in | Chosen. |
| Transmission flange top width, as a share of its full width | 0.42 | Chosen. |
| Transmission flange thickness | 0.5 in | Chosen. |
| Bulkhead thickness | 0.8 in | Chosen. All five alike. The crank's arms sweep past both sides of each one. |
| Crankcase bay | 4.2 in | Chosen. |
| Rear seal opening | 5.2 in | Chosen. |
| Opening behind the cam | 2.6 in | Chosen. |
| Bore sleeve wall below the block | 0.15 in | Chosen. |
| Bore sleeve modeled | 1.2 in | Chosen. |
| Lifter clearance in its bore, on diameter | 0.0025 in | Chosen. |
| Top of the lifter bores | 6.6 in | Chosen. |
| Lifter pocket width | 1.1 in | Chosen. |
| Lifter pocket past the bore center | 1.55 in | Chosen. |
| Bolt holes past the bolt | 0.15 in | Chosen. |
| Side bolt seats | 0.85 in | Chosen. |
| Core plugs | 1.6 in | Chosen. |
| Core plug recess | 0.12 in | Chosen. |
| Core plugs below deck | 2.4 in | Chosen. |
| Block past the front main | 0.8475 in | From [Racing Cars wiki, LS1.R 366, street engine figures quoting LS1Tech](http://tech-racingcars.wikidot.com/chevrolet-small-block-iii-ls1-r-366). What is left of the block's length. |
| Timing pocket depth | 0.5 in | Chosen. Inferred, not seen in any drawing. The chain can only fit under a cover half an inch deep if it sits mostly inside the block. |

**Main bearing caps and bolts**

| Item | Value | Basis |
|---|---|---|
| Inner main cap bolts from center | 1.85 in | Chosen. |
| Outer main cap bolts from center | 2.7 in | Chosen. |
| Main cap bolt seats | 2.05 in | Chosen. |
| Main cap half width | 3.75 in | Chosen. |
| Main cap in its slot, each side | 0.002 in | Chosen. |
| Main cap thickness | 0.78 in | Chosen. |
| Main cap depth | 2.35 in | Chosen. |
| Main cap shoulder | 1.6 in | Chosen. |
| Main cap flat, half width | 3.3 in | Chosen. |
| Main cap keel, half width | 1.35 in | Chosen. |
| Main cap bolt holes, each side | 0.02 in | Chosen. |
| Side bolts below the crank axis | 0.95 in | Chosen. |
| Side bolt seat | 4.35 in | Chosen. |
| Main cap bolt flange | 0.74 in | Chosen. |
| Main cap bolt hex, across corners | 0.68 in | Chosen. |
| Main cap bolt hex height | 0.4 in | Chosen. |
| Side bolt flange | 0.66 in | Chosen. |
| Side bolt hex, across corners | 0.51 in | Chosen. |
| Side bolt hex height | 0.3 in | Chosen. |
| Outer main cap bolt stud tips | 8 mm | Chosen. The windage tray hangs on them. |
| Outer main cap bolt stud tip length | 0.55 in | Chosen. |
| Outer main cap bolt hex height | 0.62 in | Chosen. Taller than the inner ones, to hold the windage tray clear of the rods. |

**Main bearings**

| Item | Value | Basis |
|---|---|---|
| Main bearing width | 0.76 in | Chosen. |
| Main bearing clearance, on diameter | 0.0015 in | Chosen. Chosen to match the rod bearings. The LS6 sheet allows 0.0008 to 0.0021. |

**Cam bearings**

| Item | Value | Basis |
|---|---|---|
| Cam bearing width | 0.74 in | Chosen. |
| Cam bearing clearance, on diameter | 0.002 in | Chosen. |

**Cylinder head**

| Item | Value | Basis |
|---|---|---|
| Head height | 4.732 in | From [Racing Cars wiki, LS1.R 366, street engine figures quoting LS1Tech](http://tech-racingcars.wikidot.com/chevrolet-small-block-iii-ls1-r-366), [Engine Mechanical Specifications LS6, a sheet hosted by a Corvette club that names no publisher](https://www.vetteclub.org/warehouse/tech/C5%20&%20C6/LS6Specs.pdf). |
| Head past its end bolts | 0.62 in | Chosen. |
| Deck face, inboard edge | 4.9 in | Chosen. |
| Intake face inboard | 4.35 in | Chosen. |
| Exhaust face outboard | 2.95 in | Chosen. |
| Exhaust face height | 2.4 in | Chosen. |
| Inboard ledge | 0.7 in | Chosen. |
| Shelf outside the valve cover | 2.75 in | Chosen. |
| Valve cover surface, outboard edge | 0.95 in | Chosen. |
| Valve cover surface corners | 0.6 in | Chosen. |
| Valve cover rail | 0.33 in | Chosen. |
| Floor under the valve cover | 2.9 in | Chosen. |
| Chamber, plug side | 1.9 in | Chosen. Set so the chamber holds its published volume. |
| Chamber corner, plug side | 1.2 in | Chosen. |
| Chamber wall to valve head | 0.168 in | Chosen. |
| Chamber inside the gasket bore | 0.005 in | Chosen. |
| Valve face below the chamber roof | 0.042 in | Chosen. |
| Valve seat in from the valve's edge | 0.015 in | Chosen. |
| Clearance around the closed valve's edge | 0.03 in | Chosen. |
| Intake valve seat width | 0.04 in | From [Racing Cars wiki, LS1.R 366, street engine figures quoting LS1Tech](http://tech-racingcars.wikidot.com/chevrolet-small-block-iii-ls1-r-366), [Engine Mechanical Specifications LS6, a sheet hosted by a Corvette club that names no publisher](https://www.vetteclub.org/warehouse/tech/C5%20&%20C6/LS6Specs.pdf). |
| Exhaust valve seat width | 0.07 in | From [Racing Cars wiki, LS1.R 366, street engine figures quoting LS1Tech](http://tech-racingcars.wikidot.com/chevrolet-small-block-iii-ls1-r-366), [Engine Mechanical Specifications LS6, a sheet hosted by a Corvette club that names no publisher](https://www.vetteclub.org/warehouse/tech/C5%20&%20C6/LS6Specs.pdf). |
| Valve seat top cut | 30° | From [LS1Tech, LS1/LS6 Engine Dimensions & Clearances](https://ls1tech.com/forums/showthread.php?p=12096747). Seen only as quoted in search results. |
| Valve seat throat cut | 60° | From [LS1Tech, LS1/LS6 Engine Dimensions & Clearances](https://ls1tech.com/forums/showthread.php?p=12096747). Seen only as quoted in search results. |
| Intake throat, as a share of the valve head | 0.88 | Chosen. |
| Exhaust throat, as a share of the valve head | 0.88 | Chosen. |
| Intake port height | 3.125 in | From [The LSX Doctor, A Look into LS Cylinder Heads](http://www.thelsxdr.com/look-ls-cylinder-heads/). |
| Intake port width | 1 in | From [The LSX Doctor, A Look into LS Cylinder Heads](http://www.thelsxdr.com/look-ls-cylinder-heads/). |
| Intake port center above deck | 2.35 in | Chosen. |
| Intake port forward of bore | -0.29 in | Chosen. Midway between the cylinder's two pushrods. |
| Intake port top corners | 0.45 in | Chosen. |
| Intake port bottom corners | 0.2 in | Chosen. |
| Intake runner's fall at the bowl | 14° | Chosen. |
| Intake bowl center | 0.95 in | Chosen. |
| Intake runner width at the bowl | 1.37 in | Chosen. Set so the runner holds its published volume. |
| Intake runner height at the bowl | 1.45 in | Chosen. |
| Intake runner corners at the bowl | 0.5 in | Chosen. |
| Exhaust port height | 1.25 in | Chosen. |
| Exhaust port width | 1.35 in | Chosen. |
| Exhaust port center above deck | 1.68 in | Chosen. |
| Exhaust port forward of bore | -1.08 in | Chosen. In line with the exhaust valve. |
| Exhaust port top corners | 0.6 in | Chosen. An arch over a flat floor makes the D shape. |
| Exhaust port bottom corners | 0.15 in | Chosen. |
| Exhaust runner's rise at the bowl | 22° | Chosen. |
| Exhaust bowl center | 0.8 in | Chosen. |
| Exhaust runner width at the bowl | 1.1 in | Chosen. Set so the runner holds its published volume. |
| Exhaust runner height at the bowl | 0.95 in | Chosen. |
| Exhaust runner corners at the bowl | 0.4 in | Chosen. |
| Wall around the intake runner | 0.15 in | Chosen. |
| Valve guide outside | 0.5 in | Chosen. |
| Valve guide above spring seat | 0.682 in | From [LS1Tech, LS1/LS6 Engine Dimensions & Clearances](https://ls1tech.com/forums/showthread.php?p=12096747). Seen only as quoted in search results. |
| Intake guide, lower end | 1.45 in | Chosen. |
| Exhaust guide, lower end | 1.25 in | Chosen. |
| Valve stem clearance, on diameter | 0.0015 in | Chosen. |
| Spring seat | 1.48 in | Chosen. |
| Rocker stand, along the crank | 0.5 in | Chosen. Fits inside the rocker's center slot. |
| Rocker stand half width, across the head | 0.18 in | Chosen. |
| Rocker stand height | 0.55 in | Chosen. |
| Rocker rail half width | 0.3 in | Chosen. The real rail is a separate steel strip under each head's rockers. Drawn here as part of the head. |
| Rocker rail under each rocker | 1.2 in | Chosen. |
| Rocker bolt hole past the bolt | 0.1 in | Chosen. |
| Gap shown between a bolt and its threads | 0.003 in | Chosen. Threads are drawn as smooth holes. |
| Pushrod hole | 0.48 in | Chosen. |
| Main head bolt rows | 2.25 in | Chosen. |
| Main head bolt seat | 2.9 in | Chosen. Low enough for the published short bolts to reach their threads. |
| Main head bolt boss | 0.96 in | Chosen. |
| Clear space around a main bolt's head | 0.92 in | Chosen. |
| Main head bolt hole | 0.475 in | Chosen. |
| Small head bolt row | 4.63 in | Chosen. |
| Small head bolt hole | 0.35 in | Chosen. |
| Spark plug thread | 0.551 in | Chosen. M14. |
| Spark plug seat | 0.86 in | Chosen. |
| Spark plug seat from the chamber | 0.708 in | Chosen. The length of the plug thread. Listings run from 0.69 to 0.71. |
| Spark plug above the deck | 35° | Chosen. |
| Spark plug tip outboard | 1.45 in | Chosen. |
| Spark plug tip above deck | 0.65 in | Chosen. |
| Spark plug forward of bore | 0.25 in | Chosen. |

**Head bolts**

| Item | Value | Basis |
|---|---|---|
| Main bolt flange | 0.86 in | Chosen. |
| Bolt flange thickness | 0.09 in | Chosen. |
| Main bolt hex, across corners | 0.68 in | Chosen. |
| Main bolt hex height | 0.42 in | Chosen. |
| Small bolt flange | 0.47 in | Chosen. |
| Small bolt hex, across corners | 0.45 in | Chosen. |
| Small bolt hex height | 0.3 in | Chosen. |

**Head gasket**

| Item | Value | Basis |
|---|---|---|
| Head gasket, compressed | 0.051 in | From [Chevrolet Performance head gaskets, 12498544](https://chevrolet.com/performance-parts/components/engine/ls-lt-lsx-series-blocks/cylinder-head-gaskets-and-bolt-kits). Seen only as quoted in search results. |
| Head gasket bore | 3.92 in | From [Chevrolet Performance head gaskets, 12498544](https://chevrolet.com/performance-parts/components/engine/ls-lt-lsx-series-blocks/cylinder-head-gaskets-and-bolt-kits). Seen only as quoted in search results. |

**Crankshaft**

| Item | Value | Basis |
|---|---|---|
| Rod journal width | 1.902 in | From [LS1Tech, LS1/LS6 Engine Dimensions & Clearances](https://ls1tech.com/forums/showthread.php?p=12096747). Forum list only. Carries two rods. |
| Main journal width | 0.905 in | From [LS1Tech, LS1/LS6 Engine Dimensions & Clearances](https://ls1tech.com/forums/showthread.php?p=12096747). Seen only as quoted in search results, because the page refused automated reading. Used for all five, though the thrust journal differs in a real engine. |
| Counterweight radius | 3.05 in | Chosen. Limited by piston skirt clearance at bottom center. |
| Thrust face height on webs | 0.03 in | Chosen. |
| Rod journal fillet | 0.06 in | Chosen. |
| Web radius around rod journal | 1.32 in | Chosen. |
| Web radius around main journal | 1.6 in | Chosen. |
| Counterweight half angle | 62° | Chosen. |
| Crank flange width | 0.857 in | From [LS1Tech, Gen III GM Small Block, a repost of an Engine Builder article by Doug Anderson](https://ls1tech.com/forums/new-ls1-owners-newbie-tech/599078-gen-iii-gm-small-block.html), [Summit Racing, Chevy LS6 Engine Specs](https://help.summitracing.com/knowledgebase/article/he-04815/en-us). Listed as the narrow flange, 0.857. What it is measured between is assumed. |
| Crank flange past the block | 0.2812 in | From [LS1Tech, measurements of a 2002 LS1 crank](https://ls1tech.com/forums/generation-iii-internal-engine/1849447-i-need-measurement-ls1-crank-please.html). One owner's measurement, 9/32. |
| Crank flange | 98 mm | From [Autodoc, crankshaft seals for the 1997 to 2004 Corvette 5.7, seen only in search results](https://www.autodoc.co.uk/car-parts/crankshaft-seal-10889/chevrolet/corvette/corvette-1997/8365-5-7). The inside of a 98 by 115 mm seal listed for this engine. A forum list gives the seal 4.527 in, which is the 115. |
| Flywheel bolt size | 11 mm | From [Racing Cars wiki, LS1.R 366, street engine figures quoting LS1Tech](http://tech-racingcars.wikidot.com/chevrolet-small-block-iii-ls1-r-366). M11 x 1.5. |
| Flywheel bolt circle | 3.11 in | From [Racing Cars wiki, LS1.R 366, street engine figures quoting LS1Tech](http://tech-racingcars.wikidot.com/chevrolet-small-block-iii-ls1-r-366). Drawn evenly spaced. |
| Crank between rear journal and flange | 2.5 in | Chosen. Just under the journal, which is ground and ends in a step. |
| Crank boss that centers the flywheel | 2.06 in | From [LS1Tech, measurements of a 2002 LS1 crank](https://ls1tech.com/forums/generation-iii-internal-engine/1849447-i-need-measurement-ls1-crank-please.html). From one post about a 2.0625 opening. |
| Crank boss past the flange | 0.3125 in | From [LS1Tech, measurements of a 2002 LS1 crank](https://ls1tech.com/forums/generation-iii-internal-engine/1849447-i-need-measurement-ls1-crank-please.html). The same owner measured 19/32 from the block. |
| Pilot bearing bore | 43.3 mm | From [LS1Tech, measurements of a 2002 LS1 crank](https://ls1tech.com/forums/generation-iii-internal-engine/1849447-i-need-measurement-ls1-crank-please.html). The outside of pilot bearing 12557583. |
| Pilot bearing bore depth | 0.75 in | Chosen. Holds the 13 mm bearing, which isn't drawn. |
| Crank snout length | 3.3825 in | From [ICT Billet, LS Crank Pulley and Harmonic Balancer Swap Guide](https://ictbillet.com/pages/auto-parts/ls-crank-pulley-harmonic-balancer-swap-guide). |
| Snout key width | 0.1875 in | From [Professional Products, LS-1 damper instructions](https://cdn.shopify.com/s/files/1/0624/0183/9350/files/LS-1_Instructions_Rev_11_08_22.pdf). The key a keyed aftermarket damper uses. It holds only the timing sprocket here, because the stock balancer has no keyway. |
| Snout key above the snout | 0.09 in | Chosen. |
| Snout key length | 1.1 in | Chosen. |
| Rod journal oil hole | 0.19 in | Chosen. |

**Connecting rod**

| Item | Value | Basis |
|---|---|---|
| Rod side clearance | 0.012 in | From [LS1Tech, LS1/LS6 Engine Dimensions & Clearances](https://ls1tech.com/forums/showthread.php?p=12096747). Listed range is 0.0043 to 0.020. |
| Rod big end width | 0.945 in | Follows from other values. |
| Rod bearing clearance, on diameter | 0.0015 in | Chosen. Listed range is 0.0006 to 0.0025. |
| Big end outside | 2.72 in | Chosen. |
| Big end chamfer, web side | 0.08 in | Chosen. Clears the journal fillet. |
| Rod bolt | 0.354 in | Chosen. M9. |
| Rod bolt from big end center | 1.27 in | Chosen. |
| Rod bolt head | 0.5 in | Chosen. |
| Rod bolt head height | 0.21 in | Chosen. |
| Rod bolt past the shoulder, as a share of its diameter | 0.25 | Chosen. |
| Shoulder half height | 0.6 in | Chosen. |
| Small end outside | 1.38 in | Chosen. |
| Beam width at big end | 1.16 in | Chosen. |
| Beam width at small end | 0.84 in | Chosen. |
| Beam depth, fore and aft | 0.7 in | Chosen. |
| Beam web thickness | 0.17 in | Chosen. |
| Beam flange thickness | 0.14 in | Chosen. |
| Beam pocket from each end, in flange thicknesses | 2 | Chosen. |

**Piston**

| Item | Value | Basis |
|---|---|---|
| Piston above deck at top center | 0.008 in | From [LS1Tech, LS1/LS6 Engine Dimensions & Clearances](https://ls1tech.com/forums/showthread.php?p=12096747), [Motor Magazine, Performance Perspectives, October 2010](https://motor.com/magazine/pdfs/102010_07.pdf). Motor gives 0.006 to 0.008 as common for this engine family. |
| Compression height | 1.339 in | From [Summit Racing, Chevy LS6 Engine Specs](https://help.summitracing.com/knowledgebase/article/he-04815/en-us), [LS1Tech, LS1/LS6 Engine Dimensions & Clearances](https://ls1tech.com/forums/showthread.php?p=12096747). |
| Piston diameter | 3.8965 in | Chosen. |
| Skirt below pin | 0.85 in | Chosen. |
| Wrist pin offset | 0 in | Chosen. No source found. Zero agrees with the other piston figures. |
| Crown thickness | 0.32 in | Chosen. |
| Ring belt height | 0.78 in | Chosen. |
| Wall behind skirt and rings | 0.26 in | Chosen. |
| Top land height | 0.15 in | Chosen. |
| Second land height | 0.16 in | Chosen. |
| Third land height | 0.1 in | Chosen. |
| Compression ring height | 0.059 in | Chosen. 1.5 mm. |
| Oil ring height | 0.118 in | Chosen. 3 mm. |
| Ring groove depth | 0.16 in | Chosen. |
| Ring outside | 3.8974 in | Chosen. Rings touch the bore in a real engine. This leaves an oil film. |
| Ring clearance, sides and back | 0.002 in | Chosen. |
| Gap between pin bosses | 1.1 in | Chosen. |
| Width over pin bosses | 2.5 in | Chosen. |
| Pin boss radius | 0.72 in | Chosen. |
| Skirt panel thickness | 0.14 in | Chosen. |

**Wrist pin**

| Item | Value | Basis |
|---|---|---|
| Wrist pin length | 2.4 in | Chosen. |
| Wrist pin inside | 0.62 in | Chosen. |
| Wrist pin clearance in piston, on diameter | 0.0006 in | Chosen. |
| Wrist pin end chamfer | 0.03 in | Chosen. |

**Camshaft**

| Item | Value | Basis |
|---|---|---|
| Cam journal | 2.165 in | From [LS1Tech, LS1/LS6 Engine Dimensions & Clearances](https://ls1tech.com/forums/showthread.php?p=12096747), [Engine Mechanical Specifications LS6, a sheet hosted by a Corvette club that names no publisher](https://www.vetteclub.org/warehouse/tech/C5%20&%20C6/LS6Specs.pdf). The lobe tip must pass through this bearing. |
| Lobe base circle | 0.748 in | From [LS1Tech, LS1/LS6 Engine Dimensions & Clearances](https://ls1tech.com/forums/showthread.php?p=12096747). The source calls it base circle. It only fits the cam journal if it is a radius. |
| Cam journal width | 0.9 in | Chosen. |
| Lobe width | 0.47 in | Chosen. Covers the 0.44 roller and clears the lifter of the opposite bank. |
| Intake centerline, after top center | 120° | From [LS1Tech, LS6 camshaft specs, post 7](https://ls1tech.com/forums/generation-iii-internal-engine/432672-ls6-camshaft-specs.html). Lobe separation alone does not set timing. Unsourced forum table, but it averages to 117.5. |
| Exhaust centerline, before top center | 115° | From [LS1Tech, LS6 camshaft specs, post 7](https://ls1tech.com/forums/generation-iii-internal-engine/432672-ls6-camshaft-specs.html). |
| Intake duration at 0.006 | 270° | From [LS1Tech, LS6 camshaft specs, post 7](https://ls1tech.com/forums/generation-iii-internal-engine/432672-ls6-camshaft-specs.html). |
| Exhaust duration at 0.006 | 277° | From [LS1Tech, LS6 camshaft specs, post 7](https://ls1tech.com/forums/generation-iii-internal-engine/432672-ls6-camshaft-specs.html). |
| Intake duration at 0.200 | 125° | From [LS1Tech, LS6 camshaft specs, post 7](https://ls1tech.com/forums/generation-iii-internal-engine/432672-ls6-camshaft-specs.html). |
| Exhaust duration at 0.200 | 135° | From [LS1Tech, LS6 camshaft specs, post 7](https://ls1tech.com/forums/generation-iii-internal-engine/432672-ls6-camshaft-specs.html). |
| Lobe half-width at zero lift, cam degrees | 80° | Chosen. |
| Cam core | 1.15 in | Chosen. |
| Cam center drilling | 0.62 in | Chosen. |
| Cam end behind the timing pocket floor | 0.02 in | Chosen. The retainer plate on that floor keeps the cam from sliding forward. |

**Lifter**

| Item | Value | Basis |
|---|---|---|
| Lifter roller | 0.7 in | From [LS1Tech, LS1/LS6 Engine Dimensions & Clearances](https://ls1tech.com/forums/showthread.php?p=12096747). |
| Lifter bore angle from vertical | 45° | Follows from other values. Assumed parallel to the cylinder and through the cam axis. No source found. |
| Lifter to rocker, along the crank | 0.1 in | Chosen. |
| Lifter seat height | 2.551 in | Follows from other values. Closes the linkage. It absorbs error in every other estimate. |
| Roller width | 0.44 in | Chosen. The roller's corners must stay inside the lifter body, which allows 0.468 at most. |
| Roller side clearance | 0.012 in | Chosen. |
| Roller axle | 0.28 in | Chosen. |
| Body below roller axle | 0.1 in | Chosen. |
| Body rim above ball center | 0.06 in | Chosen. |
| Body bore at the top | 0.62 in | Chosen. |
| Across the guide flats | 0.74 in | Chosen. |
| Guide flat length | 0.62 in | Chosen. |
| Oil band height | 0.18 in | Chosen. |
| Oil band depth | 0.03 in | Chosen. |

**Pushrod**

| Item | Value | Basis |
|---|---|---|
| Pushrod length measuring point | 0.1397 in | From [LS1Tech, Stock LS1 pushrod length](https://ls1tech.com/forums/generation-iii-internal-engine/898968-stock-ls1-pushrod-length.html), [Engine Professional, Valvetrain Geometry](https://engineprofessional.com/magazine/valvetrain-geometry/). Reads 7.385 as gauge length. One owner measured exactly that. |
| Pushrod ball centers | 7.1056 in | From [LS1Tech, Stock LS1 pushrod length](https://ls1tech.com/forums/generation-iii-internal-engine/898968-stock-ls1-pushrod-length.html). |
| Pushrod tube | 0.3125 in | Chosen. 5/16. |
| Neck behind the ball | 0.24 in | Chosen. |
| Neck length | 0.3 in | Chosen. |
| Pushrod oil hole | 0.1 in | Chosen. |
| Oil film in the ball sockets | 0.0002 in | Chosen. Sockets share the ball's center. Keeps contact surfaces distinct. |

**Rocker, trunnion and bolt**

| Item | Value | Basis |
|---|---|---|
| Lift the rocker is laid out for | 0.555 in | From [Summit Racing, Chevy LS6 Engine Specs](https://help.summitracing.com/knowledgebase/article/he-04815/en-us). Fixed, so changing cams does not change the rocker. |
| Valve-side arm | 1.6 in | Chosen. |
| Pushrod-side arm | 0.941 in | Chosen. Solved so the linkage reaches the design lift. |
| Tip pad radius | 0.35 in | Chosen. |
| Pushrod ball below pivot, valve closed | 0.1831 in | Chosen. Chosen so the ratio stays flat through the lift. |
| Tip pad center above deck | 5.496 in | Follows from other values. |
| Tip pad center inboard | 1.2521 in | Follows from other values. |
| Pivot above deck | 4.8201 in | Follows from other values. |
| Pivot inboard | 2.7023 in | Follows from other values. |
| Upper pushrod ball inboard | 3.6253 in | Follows from other values. |
| Hub outside | 0.84 in | Chosen. |
| Width at the hub | 0.94 in | Chosen. |
| Top edge over the pivot, as a share of hub radius | 0.95 | Chosen. |
| Underside corner, pushrod side, as a share of hub radius | 0.65 | Chosen. The same distance across and down. |
| Underside corner, valve side, across, as a share of hub radius | 0.36 | Chosen. |
| Underside corner, valve side, down, as a share of hub radius | 0.88 | Chosen. |
| Center slot for the bolt | 0.6 in | Chosen. |
| Center slot half length | 0.44 in | Chosen. |
| Width at the valve tip | 0.36 in | Chosen. |
| Nose height | 0.3 in | Chosen. |
| Tip pad arc, each way from its middle | 45° | Chosen. |
| Nose top corner past the pad center, as a share of pad radius | 0.6 | Chosen. |
| Width at the pushrod | 0.52 in | Chosen. |
| Pushrod socket outside | 0.5 in | Chosen. |
| Trunnion | 0.56 in | Chosen. |
| Trunnion length | 1.06 in | Chosen. |
| Trunnion clearance, on diameter | 0.001 in | Chosen. |
| Rocker bolt | 0.315 in | Chosen. 8 mm. |
| Rocker bolt head | 0.54 in | Chosen. |
| Rocker bolt head height | 0.24 in | Chosen. |
| Bolt seat above pivot | 0.19 in | Chosen. |
| Bolt shown below pivot | 0.95 in | Chosen. Bolt assumed parallel to the valve stem. |

**Valve**

| Item | Value | Basis |
|---|---|---|
| Valve stem | 0.3135 in | From [LS1Tech, LS1/LS6 Engine Dimensions & Clearances](https://ls1tech.com/forums/showthread.php?p=12096747), [Engine Mechanical Specifications LS6, a sheet hosted by a Corvette club that names no publisher](https://www.vetteclub.org/warehouse/tech/C5%20&%20C6/LS6Specs.pdf). Listed as 7.955 to 7.976 mm. |
| Valve head edge thickness | 0.05 in | Chosen. |
| Valve spacing | 1.91 in | From [LS1Tech, OEM valve spacing, posts 3 and 5](https://ls1tech.com/forums/advanced-engineering-tech/1818345-oem-valve-spacing.html). Motor gives 1.901 between the rocker pedestals, which are not the valves. The wiki gives 1.913 between the valve guides. |
| Intake valve forward of bore | 0.83 in | From [LS1Tech, OEM valve spacing, posts 3 and 5](https://ls1tech.com/forums/advanced-engineering-tech/1818345-oem-valve-spacing.html), [CorvetteForum and LS1Tech valve order threads](https://www.corvetteforum.com/forums/c5-tech/2826563-ls6-exhaust-intake-valve-which-are-which.html). A forum reading of an aftermarket cathedral casting. An even 0.955 split would cut 0.035 into the bore. |
| Exhaust valve rearward of bore | 1.08 in | From [LS1Tech, OEM valve spacing, posts 3 and 5](https://ls1tech.com/forums/advanced-engineering-tech/1818345-oem-valve-spacing.html), [CorvetteForum and LS1Tech valve order threads](https://www.corvetteforum.com/forums/c5-tech/2826563-ls6-exhaust-intake-valve-which-are-which.html). |
| Intake valve face above deck | 0.45 in | Chosen. |
| Intake valve face inboard | -0.1 in | Chosen. Negative is outboard. The forum casting note hints the valve axis may cross the deck within 0.011 of the bore axis, which would put this near +0.11 to +0.13. |
| Exhaust valve face above deck | 0.4027 in | Follows from other values. Set so both stem tips sit at the same height. |
| Exhaust valve face inboard | -0.1127 in | Follows from other values. |
| Seat face width, along the stem | 0.09 in | Chosen. 45 degree face. |
| Tulip height, as a share of head radius | 1 | Chosen. |
| Tulip curve leaving the seat, across, as a share of its width | 0.55 | Chosen. |
| Tulip curve leaving the seat, up, as a share of its height | 0.1 | Chosen. |
| Tulip curve meeting the stem, as a share of its height | 0.35 | Chosen. |
| Stem tip chamfer | 0.025 in | Chosen. |
| Lock groove depth | 0.028 in | Chosen. |
| Lock groove height | 0.075 in | Chosen. |
| Lock groove below tip | 0.23 in | Chosen. |

**Spring, retainer and locks**

| Item | Value | Basis |
|---|---|---|
| Spring outside diameter, base | 1.29 in | From [JEGS, COMP 26915 beehive spring (aftermarket equivalent)](https://www.jegs.com/i/comp-cams-249-26915-1-beehive-valve-spring-chevy-ls1-ls2-ls6). Aftermarket equivalent. |
| Spring outside diameter, top | 1.06 in | Chosen. |
| Spring wire | 0.155 in | Chosen. |
| Total coils | 6.5 | Chosen. |
| Closed coil pitch, as a share of the wire | 1.01 | Chosen. Keeps closed coils just apart. |
| Closed turns at each end | 0.7 | Chosen. |
| Turns from closed to open pitch | 0.6 | Chosen. |
| Where the taper starts, as a share of all coils | 0.6 | Chosen. |
| Stem tip to spring | 0.3 in | Chosen. |
| Retainer | 1.08 in | Chosen. |
| Retainer thickness | 0.14 in | Chosen. |
| Wire ground off each end | 0.055 in | Chosen. |
| Retainer hub | 0.72 in | Chosen. |
| Retainer hub above flange | 0.03 in | Chosen. |
| Retainer step inside the spring | 0.07 in | Chosen. |
| Locks above retainer | 0.02 in | Chosen. |
| Locks outside, at the top | 0.47 in | Chosen. |
| Gap between lock halves | 0.04 in | Chosen. |
| Lock to stem gap | 0.0002 in | Chosen. |

**24x crank sensor wheel**

| Item | Value | Basis |
|---|---|---|
| Order of the teeth | 12-3-3-3-3-3-12-3-3-3-12-12-3-3-12-12-12-3-12-3-12-12-12-12 | From [VEMS wiki, Twenty Four X](http://www.vems.hu/wiki/index.php?page=MembersPage%2FJorgenKarlsson%2FTwentyFourX). In the order a sensor sees them. Where the wheel sits when cylinder 1 is at top center isn't stated, so that is chosen. |
| Sensor wheel hole | 3.92 in | Chosen. The wheel is fitted from the rear, so it must pass over the crank flange. |
| Sensor wheel | 6.76 in | From [Lingenfelter, Engine Crankshaft Reluctor Wheel and Camshaft Gear Tooth Count Information](https://www.lingenfelter.com/PDFdownloads/Engine%20Crankshaft%20Reluctor%20Wheel%20and%20Camshaft%20Gear%20Tooth%20Count%20Information.pdf). In a photo the hole is 0.58 of the outside. |
| Sensor wheel width | 0.36 in | Chosen. |
| Sensor wheel tooth row | 0.15 in | Chosen. |
| Sensor wheel tooth depth | 0.2 in | From [Lingenfelter, Engine Crankshaft Reluctor Wheel and Camshaft Gear Tooth Count Information](https://www.lingenfelter.com/PDFdownloads/Engine%20Crankshaft%20Reluctor%20Wheel%20and%20Camshaft%20Gear%20Tooth%20Count%20Information.pdf). Scaled from the photo. |
| Sensor wheel disc | 0.16 in | Chosen. |
| Sensor wheel rim under the teeth | 0.12 in | Chosen. |
| Sensor wheel inner lip | 0.17 in | From [Lingenfelter, Engine Crankshaft Reluctor Wheel and Camshaft Gear Tooth Count Information](https://www.lingenfelter.com/PDFdownloads/Engine%20Crankshaft%20Reluctor%20Wheel%20and%20Camshaft%20Gear%20Tooth%20Count%20Information.pdf). Scaled from the photo. |
| Large holes in the sensor wheel | 5 | From [Lingenfelter, Engine Crankshaft Reluctor Wheel and Camshaft Gear Tooth Count Information](https://www.lingenfelter.com/PDFdownloads/Engine%20Crankshaft%20Reluctor%20Wheel%20and%20Camshaft%20Gear%20Tooth%20Count%20Information.pdf). Counted in the photo. Small rivets and two smaller holes aren't drawn. |
| Large sensor wheel holes | 0.7 in | From [Lingenfelter, Engine Crankshaft Reluctor Wheel and Camshaft Gear Tooth Count Information](https://www.lingenfelter.com/PDFdownloads/Engine%20Crankshaft%20Reluctor%20Wheel%20and%20Camshaft%20Gear%20Tooth%20Count%20Information.pdf). Scaled from the photo. |
| Large sensor wheel hole circle | 5.24 in | From [Lingenfelter, Engine Crankshaft Reluctor Wheel and Camshaft Gear Tooth Count Information](https://www.lingenfelter.com/PDFdownloads/Engine%20Crankshaft%20Reluctor%20Wheel%20and%20Camshaft%20Gear%20Tooth%20Count%20Information.pdf). Scaled from the photo. |
| Large sensor wheel holes apart | 22° | From [Lingenfelter, Engine Crankshaft Reluctor Wheel and Camshaft Gear Tooth Count Information](https://www.lingenfelter.com/PDFdownloads/Engine%20Crankshaft%20Reluctor%20Wheel%20and%20Camshaft%20Gear%20Tooth%20Count%20Information.pdf). Scaled from the photo. |

**Timing chain**

| Item | Value | Basis |
|---|---|---|
| Timing chain links | 60 | Chosen. |
| Cam sprocket teeth | 44 | From [Lingenfelter, Engine Crankshaft Reluctor Wheel and Camshaft Gear Tooth Count Information](https://www.lingenfelter.com/PDFdownloads/Engine%20Crankshaft%20Reluctor%20Wheel%20and%20Camshaft%20Gear%20Tooth%20Count%20Information.pdf). Counted on a photo of GM 12552953. Sellers list the same. |
| Crank sprocket teeth | 22 | Follows from other values. Half the cam's, so the cam turns once for every two turns of the crank. |
| Timing chain pitch | 0.3772 in | Chosen. Worked out so 60 links fit snugly around both sprockets at the published 4.914. A 3/8 in chain would need 60.15. |
| Timing chain roller | 0.25 in | Chosen. The size aftermarket LS sets list. |
| Chain roller in the sprocket | 0.003 in | Chosen. |
| Timing chain, between inner plates | 0.25 in | Chosen. |
| Timing chain plate | 0.05 in | Chosen. |
| Timing chain plate height | 0.33 in | Chosen. |
| Between chain plates | 0.004 in | Chosen. |
| Timing chain pin | 0.14 in | Chosen. |
| Chain pin clearance, on diameter | 0.003 in | Chosen. |
| Chain pin past its plate | 0.03 in | Chosen. |
| Timing chain ahead of the pocket floor | 0.43 in | Chosen. Leaves room for the cam retainer plate behind it and the oil pump in front. |

**Timing sprockets**

| Item | Value | Basis |
|---|---|---|
| Sprocket tooth width | 0.22 in | Chosen. |
| Sprocket teeth above the pitch circle | 0.09 in | Chosen. |
| Sprocket tooth flank angle | 20° | Chosen. Checked so every roller leaves its tooth without touching. |
| Crank sprocket hub | 2 in | Chosen. |
| Crank sprocket length | 1.7 in | Chosen. Reaches through the oil pump, whose inner gear it turns. |
| Key in the crank sprocket | 0.003 in | Chosen. |
| Cam sprocket hub | 1.8 in | Chosen. |
| Cam sprocket center hole | 0.47 in | From [Lingenfelter, Engine Crankshaft Reluctor Wheel and Camshaft Gear Tooth Count Information](https://www.lingenfelter.com/PDFdownloads/Engine%20Crankshaft%20Reluctor%20Wheel%20and%20Camshaft%20Gear%20Tooth%20Count%20Information.pdf). Scaled from the photo. |
| Cam sprocket lightening holes | 9 | From [Lingenfelter, Engine Crankshaft Reluctor Wheel and Camshaft Gear Tooth Count Information](https://www.lingenfelter.com/PDFdownloads/Engine%20Crankshaft%20Reluctor%20Wheel%20and%20Camshaft%20Gear%20Tooth%20Count%20Information.pdf). Counted in the photo. |
| Cam sprocket lightening holes, size | 0.8 in | From [Lingenfelter, Engine Crankshaft Reluctor Wheel and Camshaft Gear Tooth Count Information](https://www.lingenfelter.com/PDFdownloads/Engine%20Crankshaft%20Reluctor%20Wheel%20and%20Camshaft%20Gear%20Tooth%20Count%20Information.pdf). Scaled from the photo. |
| Cam sprocket lightening hole circle | 3.62 in | From [Lingenfelter, Engine Crankshaft Reluctor Wheel and Camshaft Gear Tooth Count Information](https://www.lingenfelter.com/PDFdownloads/Engine%20Crankshaft%20Reluctor%20Wheel%20and%20Camshaft%20Gear%20Tooth%20Count%20Information.pdf). Scaled from the photo. |
| Cam sprocket bolts | 3 | From [Lingenfelter, Engine Crankshaft Reluctor Wheel and Camshaft Gear Tooth Count Information](https://www.lingenfelter.com/PDFdownloads/Engine%20Crankshaft%20Reluctor%20Wheel%20and%20Camshaft%20Gear%20Tooth%20Count%20Information.pdf). Counted in the photo. Later engines use one. |
| Cam sprocket bolt circle | 1.18 in | From [Lingenfelter, Engine Crankshaft Reluctor Wheel and Camshaft Gear Tooth Count Information](https://www.lingenfelter.com/PDFdownloads/Engine%20Crankshaft%20Reluctor%20Wheel%20and%20Camshaft%20Gear%20Tooth%20Count%20Information.pdf). Scaled from the photo. |
| Cam sprocket bolt size | 8 mm | Chosen. |
| Cam sprocket bolt length | 35 mm | Chosen. |
| Cam sprocket bolt hex, across corners | 0.45 in | Chosen. |
| Cam sprocket bolt flange | 0.52 in | Chosen. |
| Cam sprocket bolt hex height | 0.2 in | Chosen. |

**Front crank seal**

| Item | Value | Basis |
|---|---|---|
| Front seal, inside | 54.1 mm | Chosen. Seen only in search results. |
| Front seal, outside | 71.7 mm | Chosen. Listings run from 71.7 to 72.3. |
| Front seal width | 8.46 mm | Chosen. |
| Front seal ahead of the block | 1.58 in | Chosen. |
| Seal edges on the crank | 0.0015 in | Chosen. |
| Front seal channel, half width | 0.07 in | Chosen. |

**Harmonic balancer and crank bolt**

| Item | Value | Basis |
|---|---|---|
| Face under the crank bolt | 2.67 in | From [ICT Billet, LS Crank Pulley and Harmonic Balancer Swap Guide](https://ictbillet.com/pages/auto-parts/ls-crank-pulley-harmonic-balancer-swap-guide). Worked out from the belt and depth figures. The guide's Camaro and truck figures lead to the same spot. |
| Crank end behind that face | 0.135 in | From [ICT Billet, LS Crank Pulley and Harmonic Balancer Swap Guide](https://ictbillet.com/pages/auto-parts/ls-crank-pulley-harmonic-balancer-swap-guide). The middle of a listed 0.094 to 0.176. |
| Belt rib spacing | 3.56 mm | Chosen. |
| Belt groove angle | 40° | Chosen. |
| Belt groove depth | 0.11 in | Chosen. |
| Flat between belt grooves | 0.028 in | Chosen. |
| Balancer hub | 2.1299 in | Follows from other values. The inside of the front seal that runs on it. |
| Balancer web | 0.45 in | Chosen. |
| Balancer web behind the bolt face | 0.12 in | Chosen. |
| Balancer inner rim | 0.3 in | Chosen. |
| Balancer inner rim width | 1.3 in | Chosen. |
| Balancer rubber ring | 0.14 in | Chosen. |
| Balancer outer ring, inside | 5.8 in | Chosen. |
| Balancer between the pulleys | 6.6 in | Chosen. |
| Balancer puller hole circle | 3.3 in | Chosen. |
| Crank bolt flange | 1.9 in | Chosen. Wider than the snout, so it presses on the balancer. |
| Crank bolt flange thickness | 0.2 in | Chosen. |
| Crank bolt hex, across corners | 1.09 in | Chosen. 24 mm across flats. |
| Crank bolt hex height | 0.4 in | Chosen. |

**Flywheel and ring gear**

| Item | Value | Basis |
|---|---|---|
| Flywheel weight | 24.4 lb | From [JEGS, 555-601260 nodular iron flywheel, seen only in search results](https://www.jegs.com/i/JEGS/555/601260/10002/-1). Nodular iron. Used to choose the thickness. |
| Flywheel thickness | 0.666 in | Chosen. No figure found. This makes the finished shape weigh 24.4 lb. |
| Flywheel under the ring gear | 13.1 in | Chosen. |
| Ring gear width | 0.42 in | Chosen. |
| Ring gear teeth per inch of diameter | 12 | Chosen. 168 teeth then sit on a 14.000 in circle, just inside the published 14.125. |
| Gear teeth below the pitch circle | 0.09 in | Chosen. |
| Gear tooth flank angle | 20° | Chosen. Flanks are drawn straight. |
| Ring gear backlash | 0.05 in | Chosen. The least that lets straight-sided teeth roll through each other without touching. |
| Flywheel on the crank's boss, on diameter | 0.004 in | Chosen. |
| Flywheel bolt length | 1.25 in | Chosen. |
| Flywheel bolt flange | 0.86 in | Chosen. |
| Flywheel bolt hex, across corners | 0.72 in | Chosen. |
| Flywheel bolt hex height | 0.28 in | Chosen. |

**Starter motor**

| Item | Value | Basis |
|---|---|---|
| Starter pinion teeth | 11 | Chosen. Starter 9000854. |
| Starter length | 237 mm | Chosen. The listing names no end points. |
| Starter from the crank | 7.4583 in | Follows from other values. Where the pinion would mesh with the ring gear. |
| Starter below the crank | 26° | Chosen. The starter is on the passenger side, low, at the rear. How low is chosen, so it clears the skirt. |
| Pinion at rest, ahead of the ring gear | 0.12 in | Chosen. |
| Starter pinion width | 0.55 in | Chosen. |
| Starter shaft | 0.5 in | Chosen. |
| Starter shaft between nose and pinion | 0.2 in | Chosen. |
| Starter nose | 2.3 in | Chosen. |
| Starter nose length | 1.3 in | Chosen. |
| Starter motor | 2.8 in | Chosen. |
| Starter motor end cap | 0.5 in | Chosen. |
| Starter motor end cap, smaller all round | 0.06 in | Chosen. |
| Starter solenoid | 1.9 in | Chosen. |
| Starter solenoid length | 3.6 in | Chosen. |
| Solenoid around the motor, from straight up | 45° | Chosen. Toward the outside of the engine. |
| Starter mounting face above its axis | 1.9 in | Chosen. |
| Starter bolts | 10 mm | From [CorvetteForum, proper starter alignment](https://www.corvetteforum.com/forums/c5-general/3726055-proper-starter-alignment.html). M10 x 1.5, up into the block. One post says 11 mm. |
| Inboard starter bolt | 120 mm | From [CorvetteForum, proper starter alignment](https://www.corvetteforum.com/forums/c5-general/3726055-proper-starter-alignment.html). |
| Outboard starter bolt | 46.5 mm | From [CorvetteForum, proper starter alignment](https://www.corvetteforum.com/forums/c5-general/3726055-proper-starter-alignment.html). |
| Inboard starter bolt from its axis | 1.25 in | Chosen. |
| Outboard starter bolt from its axis | 1.3 in | Chosen. |
| Starter bolts into the block | 1.3 in | Chosen. |
| Starter bolt flange | 0.74 in | Chosen. |
| Starter bolt hex, across corners | 0.6 in | Chosen. |
| Starter bolt hex height | 0.32 in | Chosen. |
| Starter mounting ears around a bolt | 0.36 in | Chosen. |
| Starter pad on the block past the bolts | 0.45 in | Chosen. |
| Starter pad on the block, height | 2 in | Chosen. |
| Starter pad on the block, along the crank | 0.84 in | Chosen. Stops short of the last side bolt, so that bolt can still be fitted. |
| Starter bolts ahead of the block's rear face | 0.44 in | Chosen. |
| Starter nose around the pinion | 0.15 in | Chosen. |
| Block notch beside the starter | 0.06 in | Chosen. |

**Small bolts**

| Item | Value | Basis |
|---|---|---|
| Small bolts, M8 flange | 0.6 in | Chosen. |
| Small bolts, M8 flange thickness | 0.09 in | Chosen. |
| Small bolts, M8 hex across corners | 0.45 in | Chosen. |
| Small bolts, M8 hex height | 0.22 in | Chosen. |
| Small bolts, M6 flange | 0.48 in | Chosen. |
| Small bolts, M6 flange thickness | 0.07 in | Chosen. |
| Small bolts, M6 hex across corners | 0.36 in | Chosen. |
| Small bolts, M6 hex height | 0.18 in | Chosen. |

**Oil pump**

| Item | Value | Basis |
|---|---|---|
| Pump inner gear teeth | 8 | From [Lingenfelter, high volume oil pump kit L200315297](https://lingenfelter.com/product/L200315297.html). Listed only for the same maker's high volume gears. |
| Pump outer ring teeth | 9 | From [Lingenfelter, high volume oil pump kit L200315297](https://lingenfelter.com/product/L200315297.html). Listed only for the same maker's high volume gears. |
| Pump inner gear, bottom of the teeth | 1.27 in | Chosen. |
| Pump outer ring, roundness of the teeth | 0.35 in | Chosen. |
| Pump gear centers | 0.1303 in | Chosen. Solved so the gears move the listed volume in one turn. |
| Direction of the outer ring's center | 135° | Chosen. From the driver side, counterclockwise. Set so the gaps open on the side the pickup tube is on. |
| Pump gear teeth | 0.003 in | Chosen. |
| Pump gears in the body, each side | 0.0015 in | Chosen. |
| Outer ring in the body | 0.003 in | Chosen. |
| Pump inner gear on the crank sprocket | 0.0015 in | Chosen. The real ones have splines, not drawn. |
| Pump outer ring | 3.72 in | Chosen. |
| Pump body | 4.17 in | Chosen. |
| Oil pump ahead of the timing pocket floor | 0.74 in | Chosen. Just clear of the timing chain. |
| Pump back plate | 0.12 in | Chosen. |
| Pump front wall | 0.16 in | Chosen. |
| Pump body around the crank, each side | 0.05 in | Chosen. |
| Pump legs | 0.6 in | Chosen. |
| Pump legs, where they meet the body | 0.8 in | Chosen. |
| Lower pump bolts from center | 3.05 in | Chosen. Outside the outer main cap bolts. |
| Lower pump bolts height | 0.45 in | Chosen. |
| Upper pump bolts from center | 2.4 in | Chosen. |
| Upper pump bolts height | 1.7 in | Chosen. |
| Pump bolt seats | 0.95 in | Chosen. |
| Oil pump bolts | 8 mm | From [LS Torque Values and OE Block Fastener Sizes, pages 189 and 190 of an LS engine book, hosted by a parts seller](https://cdn.shopify.com/s/files/1/2588/6562/files/bolt-torque-specs.pdf). The table gives only their torque, which matches the other M8 bolts. |
| Oil pump bolt length | 40 mm | Chosen. |
| Pump inlet from center | 2.1 in | Chosen. |
| Pump inlet below center | 1.55 in | Chosen. |
| Pump inlet boss | 0.95 in | Chosen. |
| Pickup tube in the pump | 0.45 in | Chosen. |
| Pump relief valve housing | 0.6 in | Chosen. |
| Pump relief valve below center | 1.95 in | Chosen. |
| Pump relief valve, passenger end | 0.4 in | Chosen. |
| Pump relief valve, driver end | 1.7 in | Chosen. |

**Oil pickup tube**

| Item | Value | Basis |
|---|---|---|
| Pickup tube | 0.625 in | Chosen. |
| Pickup tube in the pump, each side | 0.002 in | Chosen. |
| Pickup tube bends | 0.6 in | Chosen. |
| Pickup tube drop | 0.6 in | Chosen. |
| Pickup tube under the tray | 3.75 in | Chosen. |
| Pickup screen ahead of the block rear | 8 in | Chosen. |
| Pickup screen depth | 4.35 in | Chosen. |
| Pickup screen | 2.6 in | Chosen. |
| Pickup screen housing height | 0.5 in | Chosen. |
| Pickup screen rim | 0.14 in | Chosen. |

**Windage tray**

| Item | Value | Basis |
|---|---|---|
| Windage tray | 0.06 in | Chosen. |
| Windage tray past the end main caps | 0.35 in | Chosen. |
| Windage tray depth | 3.44 in | Chosen. Just below the lowest the crank and rods reach. |
| Windage tray bottom, half width | 1.45 in | Chosen. |
| Windage tray side height | 3.02 in | Chosen. |
| Windage tray side | 2.2 in | Chosen. |
| Windage tray edge, inside | 2.33 in | Chosen. |
| Windage tray edge, outside | 3.04 in | Chosen. |
| Windage tray lip | 0.2 in | Chosen. |
| Windage tray nut, across corners | 0.51 in | Chosen. |
| Windage tray nut height | 0.3 in | Chosen. |
| Windage tray nut flange | 0.54 in | Chosen. |

**Oil pan**

| Item | Value | Basis |
|---|---|---|
| Oil pan length | 21.66 in | From [ICT Billet, LS Oil Pan Swap Guide, the drawing labeled Corvette LS1](https://www.ictbillet.com/pages/auto-parts/ls-oil-pan-swap-guide). The drawing is labeled Corvette LS1. Nothing found proves the 2002 LS6 pan matches it. |
| Oil pan body length | 21.03 in | From [ICT Billet, LS Oil Pan Swap Guide, the drawing labeled Corvette LS1](https://www.ictbillet.com/pages/auto-parts/ls-oil-pan-swap-guide). |
| Oil pan depth at the front | 1.88 in | From [ICT Billet, LS Oil Pan Swap Guide, the drawing labeled Corvette LS1](https://www.ictbillet.com/pages/auto-parts/ls-oil-pan-swap-guide). |
| Oil pan shallow part, level to | 15.97 in | From [ICT Billet, LS Oil Pan Swap Guide, the drawing labeled Corvette LS1](https://www.ictbillet.com/pages/auto-parts/ls-oil-pan-swap-guide). |
| Oil pan depth ahead of the sump | 2.71 in | From [ICT Billet, LS Oil Pan Swap Guide, the drawing labeled Corvette LS1](https://www.ictbillet.com/pages/auto-parts/ls-oil-pan-swap-guide). |
| Oil pan sump length | 13.37 in | From [ICT Billet, LS Oil Pan Swap Guide, the drawing labeled Corvette LS1](https://www.ictbillet.com/pages/auto-parts/ls-oil-pan-swap-guide). |
| Oil pan depth | 4.89 in | From [ICT Billet, LS Oil Pan Swap Guide, the drawing labeled Corvette LS1](https://www.ictbillet.com/pages/auto-parts/ls-oil-pan-swap-guide). |
| Oil pan depth at the rear | 4.65 in | From [ICT Billet, LS Oil Pan Swap Guide, the drawing labeled Corvette LS1](https://www.ictbillet.com/pages/auto-parts/ls-oil-pan-swap-guide). |
| Oil pan depth at the front of the sump | 4.5 in | From [ICT Billet, LS Oil Pan Swap Guide, the drawing labeled Corvette LS1](https://www.ictbillet.com/pages/auto-parts/ls-oil-pan-swap-guide). Scaled from the drawing. |
| Oil pan deepest part, front | 10.2 in | From [ICT Billet, LS Oil Pan Swap Guide, the drawing labeled Corvette LS1](https://www.ictbillet.com/pages/auto-parts/ls-oil-pan-swap-guide). Scaled from the drawing. |
| Oil pan deepest part, rear | 6.2 in | From [ICT Billet, LS Oil Pan Swap Guide, the drawing labeled Corvette LS1](https://www.ictbillet.com/pages/auto-parts/ls-oil-pan-swap-guide). Scaled from the drawing. |
| Oil pan half width | 4.15 in | Chosen. |
| Oil pan rail half width | 4.97 in | Chosen. |
| Oil pan rail thickness | 0.35 in | Chosen. |
| Oil pan wall | 0.18 in | Chosen. |
| Oil pan ledge under the rear cover | 0.85 in | Chosen. |
| Oil pan wings from center | 7 in | Chosen. |
| Oil pan wing top, inboard | 1.7 in | From [ICT Billet, LS Oil Pan Swap Guide, the drawing labeled Corvette LS1](https://www.ictbillet.com/pages/auto-parts/ls-oil-pan-swap-guide). Scaled from the drawing. |
| Oil pan wing slope | 0.9 in | Chosen. |
| Oil pan wing bottom | 3.9 in | From [ICT Billet, LS Oil Pan Swap Guide, the drawing labeled Corvette LS1](https://www.ictbillet.com/pages/auto-parts/ls-oil-pan-swap-guide). Scaled from the drawing. |
| Driver side wing, rear | 6.3 in | From [ICT Billet, LS Oil Pan Swap Guide, the drawing labeled Corvette LS1](https://www.ictbillet.com/pages/auto-parts/ls-oil-pan-swap-guide). Scaled from the drawing. |
| Driver side wing, front | 11.1 in | From [ICT Billet, LS Oil Pan Swap Guide, the drawing labeled Corvette LS1](https://www.ictbillet.com/pages/auto-parts/ls-oil-pan-swap-guide). Scaled from the drawing. |
| Passenger side wing, rear | 9.4 in | Chosen. Just ahead of the starter. |
| Passenger side wing, front | 13 in | Chosen. |
| Oil filter mount past the filter | 0.1 in | Chosen. |
| Oil filter mount | 0.6 in | Chosen. |
| Oil pan ribs | 0.18 in | Chosen. |
| Oil pan ribs stand out | 0.55 in | Chosen. |
| Oil pan ribs depth | 1.6 in | Chosen. |
| Oil pan side bolts from center | 4.55 in | Chosen. |
| Oil pan bolt length | 25 mm | Chosen. |
| Oil pan front bolts from center | 3.1 in | Chosen. |
| Oil pan rear bolts from center | 3.2 in | Chosen. |
| Oil pan rear bolts ahead of the block rear | 0.5 in | Chosen. |
| Oil pan rear bolt length | 20 mm | Chosen. |
| Oil pan rear bolt shafts | 0.6 in | Chosen. |
| Oil drain plug | 0.9 in | Chosen. |
| Oil drain plug hex, across corners | 0.66 in | Chosen. |
| Oil drain plug depth | 4.1 in | Chosen. |
| Oil drain plug flange | 0.12 in | Chosen. |

**Oil filter**

| Item | Value | Basis |
|---|---|---|
| Oil filter | 2.92 in | Chosen. |
| Oil filter height | 3.4 in | Chosen. Listed for the UPF44. The outside size is chosen. |
| Oil filter from center | 5.8 in | Chosen. |
| Oil filter ahead of the block rear | 2.8 in | From [ICT Billet, LS Oil Pan Swap Guide, the drawing labeled Corvette LS1](https://www.ictbillet.com/pages/auto-parts/ls-oil-pan-swap-guide). Scaled from the drawing. |
| Oil filter top | 1.5 in | From [ICT Billet, LS Oil Pan Swap Guide, the drawing labeled Corvette LS1](https://www.ictbillet.com/pages/auto-parts/ls-oil-pan-swap-guide). Scaled from the drawing. |
| Oil filter rim | 0.1 in | Chosen. |
| Oil filter bottom corner | 0.35 in | Chosen. |

**Cam retainer plate**

| Item | Value | Basis |
|---|---|---|
| Cam retainer plate | 0.12 in | Chosen. |
| Cam retainer plate hole | 1.9 in | Chosen. Smaller than the cam's journal, so it holds the cam in. |
| Cam retainer plate corners | 0.3 in | Chosen. |
| Cam retainer plate bolt circle | 3 in | Chosen. |
| Cam retainer plate bolt heads | 0.55 in | Chosen. |
| Cam retainer plate bolt head height | 0.15 in | Chosen. Low enough to pass behind the cam sprocket. |

**Timing chain damper**

| Item | Value | Basis |
|---|---|---|
| Chain damper bottom | 1.5 in | Chosen. |
| Chain damper top | 2.05 in | Chosen. GM listed a damper for the LS1 and LS6. Owners disagree on which blocks had one from the factory, and nothing found settles it for 2002. |
| Chain damper half width | 1.55 in | Chosen. |
| Chain damper bar | 0.35 in | Chosen. |
| Chain damper pads | 0.25 in | Chosen. |
| Chain damper pads ahead of the pocket floor | 0.65 in | Chosen. |
| Chain damper bolts from center | 0.9 in | Chosen. |
| Chain damper bolt seats | 0.2 in | Chosen. |
| Chain damper bolt recesses | 0.66 in | Chosen. |

**Front cover**

| Item | Value | Basis |
|---|---|---|
| Front cover inside, around the cam sprocket | 2.87 in | Chosen. |
| Front cover inside half width at the pan | 3.95 in | Chosen. |
| Front cover wall | 0.11 in | Chosen. |
| Front cover flange | 0.18 in | Chosen. Thin enough that the bolt heads stay behind the water pump. |
| Front cover flange past the space inside | 0.38 in | Chosen. |
| Front cover bolt lugs | 0.66 in | Chosen. |
| Front cover depth | 1.18 in | Chosen. |
| Front cover depth over the cam | 0.49 in | From [Race Tools Direct, a front cover kit that gives the stock cover's depth](https://racetoolsdirect.com/product/gm-performance-parts-timing-cover-ls-front-distributor-drive-cover-1-piece-aluminum-gm-ls-series-kit/). A seller puts the stock cover at approximately half an inch. The water pump sits right in front of it. |
| Front cover step height | 2.9 in | Chosen. |
| Front cover bottom bar | 0.25 in | Chosen. |
| Front cover bottom bar width | 0.6 in | Chosen. |
| Front cover bosses for the pan bolts | 0.6 in | Chosen. |
| Front cover bosses for the pan bolts, height | 1 in | Chosen. |
| Front cover seal boss | 3.24 in | Chosen. |
| Front cover seal boss, front | 1.95 in | Chosen. |
| Front cover top bolts from center | 0.95 in | Chosen. |
| Front cover top bolts height | 8.16 in | Chosen. |
| Front cover upper bolts from center | 3.4 in | Chosen. |
| Front cover upper bolts height | 5.2 in | Chosen. |
| Front cover lower bolts from center | 4 in | Chosen. |
| Front cover lower bolts height | 1 in | Chosen. |
| Front cover bottom bolts from center | 4.42 in | Chosen. |
| Front cover bottom bolts height | -1.9 in | Chosen. |

**Rear cover**

| Item | Value | Basis |
|---|---|---|
| Rear cover inside the block rear | 0.25 in | Chosen. |
| Rear cover | 0.5 in | Chosen. |
| Rear cover in its recess | 0.06 in | Chosen. |
| Rear cover half width at the pan | 4.4 in | Chosen. |
| Rear cover lower corner from center | 4.4 in | Chosen. |
| Rear cover lower corner height | -1.4 in | Chosen. |
| Rear cover side from center | 3.55 in | Chosen. |
| Rear cover side height | 0.6 in | Chosen. |
| Rear cover shoulder from center | 2.95 in | Chosen. |
| Rear cover shoulder height | 2.2 in | Chosen. |
| Rear cover top corner from center | 1.35 in | Chosen. |
| Rear cover top corner height | 3.3 in | Chosen. |
| Rear cover top bolts from center | 1 in | Chosen. |
| Rear cover top bolts height | 2.9 in | Chosen. |
| Rear cover upper bolts from center | 2.6 in | Chosen. |
| Rear cover upper bolts height | 1.9 in | Chosen. |
| Rear cover lower bolts from center | 3.2 in | Chosen. |
| Rear cover lower bolts height | 0.35 in | Chosen. |
| Rear cover bottom bolts from center | 4.05 in | Chosen. |
| Rear cover bottom bolts height | -1.8 in | Chosen. |

**Rear crank seal**

| Item | Value | Basis |
|---|---|---|
| Rear seal, outside | 115 mm | From [Autodoc, crankshaft seals for the 1997 to 2004 Corvette 5.7, seen only in search results](https://www.autodoc.co.uk/car-parts/crankshaft-seal-10889/chevrolet/corvette/corvette-1997/8365-5-7). Listed with an inside of 98 mm, the size of the crank flange. |
| Rear seal width | 0.33 in | Chosen. |
| Rear seal inside its cover | 0.05 in | Chosen. |
| Rear seal channel, half width | 0.08 in | Chosen. |

**Valley cover**

| Item | Value | Basis |
|---|---|---|
| Valley cover | 0.2 in | Chosen. |
| Valley cover half width | 2.82 in | Chosen. |
| Valley cover past its end bolts | 0.4 in | Chosen. |
| Valley cover raised panel, half width | 1.6 in | Chosen. |
| Valley cover raised panel | 0.1 in | Chosen. |
| Valley floor half width | 1.2 in | Chosen. |
| Valley bottom | 7.4 in | Chosen. |
| Valley opening half width | 2.2 in | Chosen. |
| Valley opening inside the end main bearings | 0.45 in | Chosen. |
| Valley cover bolts from center | 2.5 in | Chosen. |

**Lifter trays**

| Item | Value | Basis |
|---|---|---|
| Lifter tray in its pocket | 0.02 in | Chosen. |
| Lifter tray guide height | 0.31 in | Chosen. Above where the lifters' round part reaches at full lift. |
| Lifter tray height | 0.85 in | Chosen. |
| Lifter tray around the lifter body | 0.05 in | Chosen. |
| Lifter tray on the lifter flats, each side | 0.006 in | Chosen. |
| Lifter tray bolt seat | 0.25 in | Chosen. |
| Lifter tray bolt recess | 0.6 in | Chosen. |

**Valve covers**

| Item | Value | Basis |
|---|---|---|
| Valve cover inside height | 1.085 in | Chosen. Worked back from a tall cover listed as 1.625, 0.54 more than stock. |
| Valve cover wall | 0.13 in | Chosen. |
| Valve cover flange | 0.2 in | Chosen. |
| Valve cover flange past its side | 0.15 in | Chosen. |
| Valve cover top edge | 0.25 in | Chosen. |
| Valve cover bolts inboard | 1.7 in | Chosen. |
| Valve cover bolt recesses | 0.6 in | Chosen. |
| Valve cover bolt recess depth | 0.25 in | Chosen. |
| Valve cover bolt posts | 0.42 in | Chosen. |
| Head posts above the valve cover surface | 0.25 in | Chosen. |
| Valve cover above the head posts | 0.03 in | Chosen. |
| Valve cover bolts | 6 mm | From [LS Torque Values and OE Block Fastener Sizes, pages 189 and 190 of an LS engine book, hosted by a parts seller](https://cdn.shopify.com/s/files/1/2588/6562/files/bolt-torque-specs.pdf). The table gives only their torque, which matches the other M6 bolts. |
| Valve cover bolt length | 40 mm | Chosen. |

**Oil filler**

| Item | Value | Basis |
|---|---|---|
| Oil filler tube | 0.7 in | Chosen. |
| Oil filler start inboard | 3.4 in | Chosen. |
| Oil filler start below the valve cover top | 0.36 in | Chosen. |
| Oil filler bend height | 15.9 in | Chosen. |
| Oil filler bend | 0.6 in | Chosen. |
| Oil filler cap height | 16.6 in | Chosen. |
| Oil filler cap | 1.24 in | Chosen. |
| Oil filler cap thickness | 0.3 in | Chosen. |
| Oil filler cap grip | 0.22 in | Chosen. |

**Coil brackets**

| Item | Value | Basis |
|---|---|---|
| Coil bracket inboard | 3 in | Chosen. |
| Coil bracket width | 1.8 in | Chosen. |
| Coil bracket | 0.1 in | Chosen. |
| Coil bracket past its end bolts | 0.35 in | Chosen. |
| Coil bracket bolts | 6 mm | From [LS Torque Values and OE Block Fastener Sizes, pages 189 and 190 of an LS engine book, hosted by a parts seller](https://cdn.shopify.com/s/files/1/2588/6562/files/bolt-torque-specs.pdf). The table gives only their torque, which matches the other M6 bolts. |
| Coil bracket bolt length | 16 mm | Chosen. |

**Ignition coils**

| Item | Value | Basis |
|---|---|---|
| Coil width | 1.3 in | Chosen. |
| Coil length | 1.9 in | Chosen. |
| Coil height | 0.9 in | Chosen. |
| Coil corners | 0.2 in | Chosen. |
| Coil feet | 0.15 in | Chosen. |
| Coil feet width | 0.5 in | Chosen. |
| Coil tower | 0.5 in | Chosen. |
| Coil tower above the bracket | 0.42 in | Chosen. |
| Coil tower length | 0.75 in | Chosen. |
| Coil connector | 0.3 in | Chosen. |

**Spark plugs**

| Item | Value | Basis |
|---|---|---|
| Spark plug gap | 0.04 in | From [Engine Mechanical Specifications LS6, a sheet hosted by a Corvette club that names no publisher](https://www.vetteclub.org/warehouse/tech/C5%20&%20C6/LS6Specs.pdf). |
| Spark plug hex, across flats | 0.625 in | Chosen. |
| Spark plug seat | 0.76 in | Chosen. |
| Spark plug seat height | 0.12 in | Chosen. |
| Spark plug hex, top | 0.45 in | Chosen. |
| Spark plug insulator | 0.4 in | Chosen. |
| Spark plug insulator, top | 0.95 in | Chosen. |
| Spark plug terminal | 0.25 in | Chosen. |
| Spark plug height | 1.25 in | Chosen. |
| Spark plug center electrode | 0.1 in | Chosen. |
| Spark plug center electrode past the threads | 0.11 in | Chosen. |
| Spark plug ground strap | 0.05 in | Chosen. |
| Flash starts | 0° | Chosen. With the piston at the top. The real spark comes a little earlier, by an amount that changes with engine speed and load, so it is not shown. |
| Flash has faded by | 30° | Chosen. Chosen to be easy to see. The real spark lasts a fraction of this. |
| Flash size | 3 in | Chosen. |

**Spark plug wires**

| Item | Value | Basis |
|---|---|---|
| Spark plug wire boots | 0.68 in | Chosen. |
| Spark plug wire boots on their posts, each side | 0.01 in | Chosen. |
| Boot over the coil tower | 0.6 in | Chosen. |
| Boot over the plug | 0.75 in | Chosen. |
| Boots past their posts | 0.45 in | Chosen. |
| Spark plug wire bend outboard | 2.6 in | Chosen. |
| Spark plug wire bend height | 2.7 in | Chosen. |

**Throttle body**

| Item | Value | Basis |
|---|---|---|
| Throttle body wall | 0.17 in | Chosen. |
| Throttle body length | 2.3 in | Chosen. |
| Throttle body flange | 0.35 in | Chosen. |
| Throttle body lip | 0.12 in | Chosen. |
| Throttle body bolt circle | 4.1 in | Chosen. |
| Throttle body flange corners | 0.76 in | Chosen. |
| Throttle body bolts, size | 6 mm | From [LS Torque Values and OE Block Fastener Sizes, pages 189 and 190 of an LS engine book, hosted by a parts seller](https://cdn.shopify.com/s/files/1/2588/6562/files/bolt-torque-specs.pdf). The table gives only their torque, which matches the other M6 bolts. |
| Throttle body bolt length | 20 mm | Chosen. |
| Throttle shaft ahead of the manifold | 1.2 in | Chosen. |
| Throttle shaft | 0.35 in | Chosen. |
| Throttle blade | 0.08 in | Chosen. |
| Throttle blade angle | 8° | Chosen. Nearly shut. It does not move in this model. |
| Throttle blade in its bore | 0.006 in | Chosen. |
| Throttle motor housing height | 1.1 in | Chosen. |
| Throttle position sensor | 0.55 in | Chosen. |
| Throttle motor housing past the body | 1 in | Chosen. |
| Throttle motor below the shaft | 0.9 in | Chosen. |

**Water pump**

| Item | Value | Basis |
|---|---|---|
| Water pump above the crank | 7.3 in | From [ICT Billet, LS swap guide for brackets, a front view drawn to scale](https://www.ictbillet.com/pages/subcategory/ict-billet-ls-swap-guide-for-bracket-locator). Scaled from the drawing, where it reads between 7.2 and 7.4. No printed figure was found. |
| Water pump turns for each crank turn | 1.25 | From [ICT Billet, LS Crank Pulley and Harmonic Balancer Swap Guide](https://ictbillet.com/pages/auto-parts/ls-crank-pulley-harmonic-balancer-swap-guide), [ICT Billet, LS Water Pump Swap Guide, the drawing labeled LS1 Corvette](https://www.ictbillet.com/pages/swap-guide/ls-water-pump-swap-guide). Opposite to the crank. The two pulleys and a belt about 0.03 thick at its cords give 1.247. |
| Water pump impeller | 3.75 in | Chosen. Listed for a later Corvette pump. |
| Water pump bolt seats | 2.45 in | From [ICT Billet, LS Water Pump Swap Guide, the drawing labeled LS1 Corvette](https://www.ictbillet.com/pages/swap-guide/ls-water-pump-swap-guide). Scaled from the drawing. |
| Water pump upper bolts, sideways | 3.24 in | From [ICT Billet, LS Water Pump Swap Guide, the drawing labeled LS1 Corvette](https://www.ictbillet.com/pages/swap-guide/ls-water-pump-swap-guide). Scaled from the drawing. |
| Water pump upper bolts, upward | 1.73 in | From [ICT Billet, LS Water Pump Swap Guide, the drawing labeled LS1 Corvette](https://www.ictbillet.com/pages/swap-guide/ls-water-pump-swap-guide). Scaled from the drawing. |
| Water pump outer bolts, sideways | 4.84 in | From [ICT Billet, LS Water Pump Swap Guide, the drawing labeled LS1 Corvette](https://www.ictbillet.com/pages/swap-guide/ls-water-pump-swap-guide). Scaled from the drawing, then moved 0.05 to clear the head bolts. |
| Water pump outer bolts, upward | 0.13 in | From [ICT Billet, LS Water Pump Swap Guide, the drawing labeled LS1 Corvette](https://www.ictbillet.com/pages/swap-guide/ls-water-pump-swap-guide). Scaled from the drawing, then moved 0.05 to clear the head bolts. |
| Water pump lower bolts, sideways | 3.56 in | From [ICT Billet, LS Water Pump Swap Guide, the drawing labeled LS1 Corvette](https://www.ictbillet.com/pages/swap-guide/ls-water-pump-swap-guide). Scaled from the drawing, then moved 0.05 to clear the head bolts. |
| Water pump lower bolts, upward | -1.16 in | From [ICT Billet, LS Water Pump Swap Guide, the drawing labeled LS1 Corvette](https://www.ictbillet.com/pages/swap-guide/ls-water-pump-swap-guide). Scaled from the drawing, then moved 0.05 to clear the head bolts. |
| Water pump bolt bosses | 0.66 in | From [ICT Billet, LS Water Pump Swap Guide, the drawing labeled LS1 Corvette](https://www.ictbillet.com/pages/swap-guide/ls-water-pump-swap-guide). Scaled from the drawing. |
| Water pump pads around their bolts | 0.42 in | Chosen. |
| Water pump gaskets | 0.05 in | Chosen. |
| Water pump wall | 0.14 in | Chosen. |
| Water pump webs | 0.55 in | Chosen. |
| Water pump webs ahead of the block | 0.8 in | Chosen. |
| Water pump web corner at the outlet | 0.5 in | Chosen. |
| Water pump impeller chamber | 4.1 in | Chosen. |
| Water pump chamber front | 1.45 in | Chosen. |
| Water pump back plate | 0.14 in | Chosen. |
| Water pump opening to the impeller | 1.9 in | Chosen. |
| Water pump inlet passage at the impeller | 2.05 in | Chosen. |
| Water pump upper ports | 0.9 in | Chosen. |
| Water pump upper ports, sideways | 3.75 in | Chosen. |
| Water pump upper ports, upward | 0.95 in | Chosen. |
| Water pump lower ports | 0.8 in | Chosen. Square. Owners describe the lower openings in the block that way. |
| Water pump lower ports, sideways | 3.95 in | Chosen. |
| Water pump lower ports, upward | -0.15 in | Chosen. |
| Water pump ports in the pads | 0.7 in | Chosen. |
| Water ports in the block | 0.3 in | Chosen. Shallow recesses. The passages behind them are not modeled. |
| Water pump side passages | 0.72 in | Chosen. |
| Water pump side passages ahead of the block | 1.07 in | Chosen. |
| Water pump side passage bends | 0.55 in | Chosen. |
| Water pump driver return passage, sideways | 2.55 in | Chosen. |
| Water pump driver return passage, upward | 1.2 in | Chosen. |
| Water pump return passage over the top, sideways | 1.3 in | Chosen. |
| Water pump return passage over the top, upward | 2.85 in | Chosen. |
| Water pump passenger return passage, sideways | 4.25 in | Chosen. |
| Water pump passenger return passage, upward | 1.9 in | Chosen. |
| Water pump outlet tower | 1.7 in | From [ICT Billet, LS Water Pump Swap Guide, the drawing labeled LS1 Corvette](https://www.ictbillet.com/pages/swap-guide/ls-water-pump-swap-guide). Scaled from the drawing. |
| Water pump outlet tower, sideways | 3.5 in | From [ICT Billet, LS Water Pump Swap Guide, the drawing labeled LS1 Corvette](https://www.ictbillet.com/pages/swap-guide/ls-water-pump-swap-guide). Scaled from the drawing. |
| Water pump outlet tower ahead of the block | 1.69 in | From [ICT Billet, LS Water Pump Swap Guide, the drawing labeled LS1 Corvette](https://www.ictbillet.com/pages/swap-guide/ls-water-pump-swap-guide). Scaled from the drawing. |
| Water pump outlet tower top | 3.92 in | From [ICT Billet, LS Water Pump Swap Guide, the drawing labeled LS1 Corvette](https://www.ictbillet.com/pages/swap-guide/ls-water-pump-swap-guide). Scaled from the drawing. |
| Water pump outlet tower bottom | 2.4 in | Chosen. |
| Water pump outlet, sideways | 2.9 in | From [ICT Billet, LS Water Pump Swap Guide, the drawing labeled LS1 Corvette](https://www.ictbillet.com/pages/swap-guide/ls-water-pump-swap-guide). Scaled from the drawing. |
| Water pump outlet, upward | 3.19 in | From [ICT Billet, LS Water Pump Swap Guide, the drawing labeled LS1 Corvette](https://www.ictbillet.com/pages/swap-guide/ls-water-pump-swap-guide). Scaled from the drawing. |
| Water pump outlet ahead of the block | 5.4 in | From [ICT Billet, LS Water Pump Swap Guide, the drawing labeled LS1 Corvette](https://www.ictbillet.com/pages/swap-guide/ls-water-pump-swap-guide). Scaled from the drawing. |
| Water pump hose tube wall | 0.08 in | Chosen. |
| Water pump inlet, sideways | 7.54 in | From [ICT Billet, LS Water Pump Swap Guide, the drawing labeled LS1 Corvette](https://www.ictbillet.com/pages/swap-guide/ls-water-pump-swap-guide). Scaled from the drawing. |
| Water pump inlet, upward | -2.05 in | From [ICT Billet, LS Water Pump Swap Guide, the drawing labeled LS1 Corvette](https://www.ictbillet.com/pages/swap-guide/ls-water-pump-swap-guide). Scaled from the drawing. |
| Water pump inlet face | 1.75 in | Chosen. |
| Water pump inlet passage | 1 in | Chosen. |
| Water pump inlet passage bends | 0.7 in | Chosen. |
| Water pump inlet passage ahead of the block | 1 in | Chosen. |
| Water pump inlet passage, level part | 5.2 in | Chosen. |
| Water pump inlet passage, last bend | 1.6 in | Chosen. |
| Water pump snout | 1.7 in | Chosen. |
| Water pump snout ahead of the block | 4.4 in | Chosen. It carries the shaft inside the pulley. The bearing and seal are not modeled. |
| Water pump shaft | 0.75 in | Chosen. |
| Water pump shaft in the housing, each side | 0.002 in | Chosen. |
| Water pump impeller ahead of the block | 0.74 in | Chosen. |
| Water pump impeller depth | 0.62 in | Chosen. |
| Water pump impeller disc | 0.1 in | Chosen. |
| Water pump impeller hub | 1.1 in | Chosen. |
| Water pump impeller vane | 0.1 in | Chosen. |
| Water pump impeller vanes start | 0.5 in | Chosen. |
| Water pump impeller vane sweep | 40° | Chosen. How far each vane trails from its root to its tip. |
| Water pump pulley wall | 0.12 in | Chosen. |
| Water pump pulley face | 6.22 in | From [ICT Billet, LS Water Pump Swap Guide, the drawing labeled LS1 Corvette](https://www.ictbillet.com/pages/swap-guide/ls-water-pump-swap-guide). Scaled from the drawing. |
| Water pump pulley, where its round shoulder ends | 2 in | From [ICT Billet, LS Water Pump Swap Guide, the drawing labeled LS1 Corvette](https://www.ictbillet.com/pages/swap-guide/ls-water-pump-swap-guide). Scaled from the drawing. |
| Water pump pulley shoulder, front | 5.92 in | From [ICT Billet, LS Water Pump Swap Guide, the drawing labeled LS1 Corvette](https://www.ictbillet.com/pages/swap-guide/ls-water-pump-swap-guide). Scaled from the drawing. |
| Water pump pulley, flat around the hub | 0.77 in | From [ICT Billet, LS Water Pump Swap Guide, the drawing labeled LS1 Corvette](https://www.ictbillet.com/pages/swap-guide/ls-water-pump-swap-guide). Scaled from the drawing. |
| Water pump hub hex, across corners | 1.06 in | From [ICT Billet, LS Water Pump Swap Guide, the drawing labeled LS1 Corvette](https://www.ictbillet.com/pages/swap-guide/ls-water-pump-swap-guide). Scaled from the drawing. |
| Water pump hub hex, front | 7 in | From [ICT Billet, LS Water Pump Swap Guide, the drawing labeled LS1 Corvette](https://www.ictbillet.com/pages/swap-guide/ls-water-pump-swap-guide). Scaled from the drawing. |
| Water pump ears | 0.3 in | From [ICT Billet, LS Water Pump Swap Guide, the drawing labeled LS1 Corvette](https://www.ictbillet.com/pages/swap-guide/ls-water-pump-swap-guide). Scaled from the drawing. |
| Water pump ear holes | 0.33 in | From [ICT Billet, LS Water Pump Swap Guide, the drawing labeled LS1 Corvette](https://www.ictbillet.com/pages/swap-guide/ls-water-pump-swap-guide). Scaled from the drawing. |
| Water pump upper ear, sideways | 5.05 in | From [ICT Billet, LS Water Pump Swap Guide, the drawing labeled LS1 Corvette](https://www.ictbillet.com/pages/swap-guide/ls-water-pump-swap-guide). Scaled from the drawing. |
| Water pump upper ear, upward | 2.82 in | From [ICT Billet, LS Water Pump Swap Guide, the drawing labeled LS1 Corvette](https://www.ictbillet.com/pages/swap-guide/ls-water-pump-swap-guide). Scaled from the drawing. |
| Water pump lower ear, sideways | 7.02 in | From [ICT Billet, LS Water Pump Swap Guide, the drawing labeled LS1 Corvette](https://www.ictbillet.com/pages/swap-guide/ls-water-pump-swap-guide). Scaled from the drawing. |
| Water pump lower ear, upward | 0.87 in | From [ICT Billet, LS Water Pump Swap Guide, the drawing labeled LS1 Corvette](https://www.ictbillet.com/pages/swap-guide/ls-water-pump-swap-guide). Scaled from the drawing. |
| Heater hose tube, upper | 0.62 in | Chosen. |
| Heater hose tube, lower | 0.75 in | Chosen. |
| Heater hose tube, upper, upward | -1.55 in | Chosen. |
| Heater hose tube, lower, upward | -2.5 in | Chosen. |
| Heater hose tubes ahead of the block | 0.85 in | Chosen. |
| Heater hose tubes, outer end | 9.9 in | Chosen. |
| Heater hose tubes, depth of the hole | 0.6 in | Chosen. Blind. Where they join the passages is not modeled. |

**Thermostat housing**

| Item | Value | Basis |
|---|---|---|
| Thermostat housing bolts, slant | 50° | From [ICT Billet, LS Water Pump Swap Guide, the drawing labeled LS1 Corvette](https://www.ictbillet.com/pages/swap-guide/ls-water-pump-swap-guide). Scaled from the drawing. |
| Thermostat housing bolts, size | 6 mm | Chosen. |
| Thermostat housing bolt length | 20 mm | Chosen. |
| Thermostat housing flange | 0.3 in | Chosen. |
| Thermostat housing bolt lugs | 0.36 in | Chosen. |
| Thermostat housing tube ahead of the block | 2.8 in | From [ICT Billet, LS Water Pump Swap Guide, the drawing labeled LS1 Corvette](https://www.ictbillet.com/pages/swap-guide/ls-water-pump-swap-guide). Scaled from the drawing. |
| Thermostat housing tube, outer end | 10.44 in | From [ICT Billet, LS Water Pump Swap Guide, the drawing labeled LS1 Corvette](https://www.ictbillet.com/pages/swap-guide/ls-water-pump-swap-guide). Scaled from the drawing. |
| Thermostat housing elbow | 0.95 in | Chosen. |
| Thermostat housing bead | 0.05 in | Chosen. Keeps the hose on. |

**Intake**

| Item | Value | Basis |
|---|---|---|
| Intake manifold wall | 0.14 in | Chosen. |
| Intake manifold flange | 0.4 in | Chosen. |
| Intake plenum front | 1.7 in | Chosen. |
| Intake plenum rear | -14.9 in | Chosen. |
| Intake plenum half width | 3.1 in | Chosen. |
| Intake plenum side slope | 0.9 in | Chosen. |
| Intake plenum bottom | 10.25 in | Chosen. |
| Intake plenum top | 14.6 in | Chosen. |
| Intake plenum shoulder | 0.8 in | Chosen. |
| Intake runner end from center | 0.6 in | Chosen. |
| Intake runner height | 15.15 in | Chosen. |
| Intake runner width at the plenum | 1.6 in | Chosen. |
| Intake runner height at the plenum | 1.5 in | Chosen. |
| Intake runner corners at the plenum | 0.4 in | Chosen. |
| Intake flange below the port center | 0.95 in | Chosen. |
| Intake flange above the port center | 1.8 in | Chosen. |
| Injector boss | 0.95 in | Chosen. |
| Injector boss length | 1 in | Chosen. |
| Throttle opening | 2.95 in | Chosen. 75 mm, the size usually quoted for this throttle body. No source recorded. |
| Throttle height | 13.1 in | Chosen. |
| Intake ridge width | 2.4 in | Chosen. |
| Intake runner above the head's ledge | 0.03 in | Chosen. |
| Throttle neck | 3.7 in | Chosen. |
| Throttle mount face | 3.3 in | Chosen. |

**Fuel_rail**

| Item | Value | Basis |
|---|---|---|
| Fuel rail from center | 6 in | Chosen. |
| Fuel rail height | 14.75 in | Chosen. |
| Fuel rail width | 0.8 in | Chosen. |
| Fuel rail depth | 0.7 in | Chosen. |
| Fuel rail corners | 0.22 in | Chosen. |
| Fuel rail past the end injectors | 0.9 in | Chosen. |
| Injector lean | 35° | Chosen. |
| Injector | 0.42 in | Chosen. |
| Injector length | 1.5 in | Chosen. |
| Injector body | 0.6 in | Chosen. |
| Injector body length | 0.5 in | Chosen. |

**Cover**

| Item | Value | Basis |
|---|---|---|
| Engine cover length | 19.4 in | Chosen. |
| Engine cover front | 3.75 in | Chosen. |
| Engine cover wall | 0.12 in | Chosen. |
| Engine cover edge depth | 0.5 in | Chosen. |
| Engine cover corners | 1.1 in | Chosen. |
| Engine cover inboard edge | 2.3 in | Chosen. |
| Engine cover inboard edge height | 17 in | Chosen. |
| Engine cover slope, inboard edge | 0° | Chosen. |
| Engine cover shoulder | 7.6 in | Chosen. |
| Engine cover shoulder height | 16.25 in | Chosen. |
| Engine cover outboard edge | 11 in | Chosen. |
| Engine cover outboard edge height | 12.6 in | Chosen. |
| Engine cover slope, outboard edge | 62° | Chosen. |
| Letter slant | 14° | Chosen. |
| Name height | 1.2 in | Chosen. |
| Name position | 4.6 in | Chosen. |
| Name from the front edge | 0.9 in | Chosen. |
| Name recess | 0.05 in | Chosen. |
| Name inlay | 0.02 in | Chosen. |
| Rib and engine size relief | 0.12 in | Chosen. |
| Ribs in each set | 4 | Chosen. |
| First rib | 6.4 in | Chosen. |
| Rib spacing | 0.62 in | Chosen. |
| Rib width | 0.24 in | Chosen. |
| Rib length | 5.6 in | Chosen. |
| Space between the rib sets | 4.2 in | Chosen. |
| Engine size height | 1.25 in | Chosen. |
| Engine size position | 7.35 in | Chosen. |
| Cover hole from center | 3.75 in | Chosen. |
| Cover hole from the end of the cover | 1.25 in | Chosen. |
| Oil filler hole | 1.7 in | Chosen. |
| Fuel line keyhole | 0.9 in | Chosen. |
| Fuel line slot | 0.45 in | Chosen. |
| Notch from the front edge | 2.6 in | Chosen. |
| Notch length | 2.4 in | Chosen. |
| Notch depth | 0.7 in | Chosen. |
| Notch corners | 0.3 in | Chosen. |
| Cover posts | 0.36 in | Chosen. |

<!-- estimates:end -->
</details>

## License

[MIT](LICENSE)
