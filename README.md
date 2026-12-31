# LS6 explorer

An interactive 3D model of the 2002 Corvette Z06's LS6 engine, starting with cylinder 1 and its valvetrain. One crank angle drives every part. Turn it through the full 720° cycle, pull the parts away from each other while they keep moving, and tap any part to see its dimensions and where each number came from.

It's a static page, built for desktop Chrome and iPhone Safari.

> [!IMPORTANT]
> **The tests prove that the model matches its own data file and that the mechanism holds together.** Displacement, valve lift, valve timing and piston height come out as listed, and nothing collides. **They do not prove that the estimated shapes match a real LS6.** 156 of the 188 dimensions are estimates, and [every one is listed below](#estimated-items).

**See it live:** <https://amogh48.github.io/ls6/>

**Status:** cylinder 1 is finished, and it works on a real iPhone.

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
| `npm run build` | Rebuilds the site and the offline file |

Two settings at the top of the data file switch between sources that disagree:

- `lift_set` picks the cam lift: `summit` (0.555 / 0.551), `sdparts` (0.551 / 0.547) or `chevrolet` (0.550 / 0.550).
- `pushrod_length` picks how the listed 7.385 is measured: `gauge` or `overall`.

## Test it

```
uv run pytest
npx playwright install chromium webkit
npm run build
npm test
```

The second line downloads the test browsers and is only needed once. `npm test` checks the built site, so build first. Each suite takes about a minute and a half on an 8-core PC. On a smaller machine, use `uv run pytest -n 2`.

| What is tested | How |
|---|---|
| Displacement | The stroke is measured from the exported motion. It must give 345.8 cubic inches |
| Piston height | The top of the exported piston must sit 0.008 in above the deck at top center |
| Valve lift and timing | A roller is run around the cam lobe's mesh and then through the linkage, for all three lift sets |
| Rocker and pushrod | The linkage is rebuilt from the printed numbers in `reports/rocker.md` and must close within 0.002 in |
| No collisions | All 190 pairs of parts, every degree, assembled. All drawn parts again, fully exploded |
| The checks themselves | A mistimed cam, a tight bearing, loose and tight ball sockets and a misplaced valve must all be caught |
| Data rules | Every number has a source and a confidence level, and calculated values are recomputed |
| Stale files | The model, both reports and this file's estimates must match the current data and code |
| Viewer | Controls, taps, drags, pinches, layout and offline file, in Chromium and in WebKit at iPhone sizes. It must also run a made-up assembly |

## How it works

`data/ls6.toml` → Python solves the motion and builds the shapes → one GLB file → the viewer plays it.

| Path | Contents |
|---|---|
| [data/ls6.toml](data/ls6.toml) | Every dimension, with its source, confidence and any conflicting values. Also names, colors and exploded offsets |
| [src/ls6/spec.py](src/ls6/spec.py) | Loads the data and enforces its rules |
| [src/ls6/cam.py](src/ls6/cam.py), [kinematics.py](src/ls6/kinematics.py) | Lobe shape, and crank angle to the position of every part |
| [src/ls6/parts.py](src/ls6/parts.py) | The shapes, in build123d |
| [src/ls6/export.py](src/ls6/export.py), [glb.py](src/ls6/glb.py) | Writes the GLB |
| [src/ls6/collide.py](src/ls6/collide.py) | The collision check |
| [viewer/](viewer/) | The Three.js page and its tests |
| [scripts/offline.mjs](scripts/offline.mjs) | Packs the site into one file |

Lengths are in inches. Crank angle 0 is cylinder 1 at top dead center, starting the power stroke. The crank turns clockwise seen from the front.

## Decisions

**Confidence levels.** *Published* means a manufacturer, retailer, reference or the original project brief states it. *Calculated* means it follows only from published values. Everything else is *estimated*, including anything found only on a forum and anything worked out from another estimate. The loader enforces this. When sources disagree, the other values are kept as alternates.

**Only estimates get adjusted.** When parts didn't fit or collided, an estimated shape changed. Published values never did.

**One source of motion.** Python works out every position once, at each degree, and stores it in the GLB. The viewer only plays it back, so what you see is what the tests checked.

**A real linkage.** Lift travels from lobe to roller, lifter, pushrod, rocker and valve. It isn't lobe lift times 1.7. The ratio does come out flat at 1.700, but only because the rocker estimates were chosen that way. It says nothing about a real rocker.

**Cam timing is 120° / 115°.** The published 117.5° lobe separation doesn't set timing by itself. These centerlines come from an unsourced forum table that averages to 117.5°.

**The lobe curve is the smoothest one that fits.** It passes through the listed lift and durations. GM's real profile isn't public.

**The pushrod's 7.385 is read as gauge length.** The source doesn't say how it's measured. One owner measured a stock rod at exactly 7.385 that way. The other reading moves only the lifter's seat height, by 0.033 in.

**The valves aren't centered on the bore.** The intake sits 0.83 in forward and the exhaust 1.08 in rearward, from a forum reading of an aftermarket head. An even split would push the intake valve 0.035 in into the bore wall.

**The viewer knows nothing about engines.** Every name, color, range and readout comes from the GLB, so another assembly needs no viewer changes. The `/ls6/` address is set only in [viewer/vite.config.js](viewer/vite.config.js).

**The GLB is in git and the built site isn't.** The page can then be built without the CAD tools. Each committed version adds about 2 MB to the history for good, so commit it at milestones.

**The site must stay under 3 MB, uncompressed.** The real download is smaller: GitHub Pages compresses the files, so a first visit fetches about 1.1 MB.

## Known limits

- **Most shapes are estimates.** Clearances in the report describe this model. Don't use them for a real engine.
- **The pushrod length has an unresolved conflict.** A forum post quotes GM's listing for part 10238852 as 7.325, not 7.385. Neither way of measuring explains the 0.060 difference.
- **Lifter seat height absorbs other errors.** It is set to whatever closes the linkage, so a mistake in any other valvetrain estimate ends up there.
- **Only the bore and deck stand in for the block and head.** Valve guides, lifter bores, ports and the combustion chamber aren't modeled, so nothing is checked against them.
- **Parts are rigid.** There's no lifter hydraulics, valvetrain flex or valve float. The lifter rollers don't spin, and the rings stop just short of the bore wall.
- **Some parts pass through each other partway through the explode**, such as the rod and crank. They are clear when assembled and when fully apart.
- **The automated iPhone tests are simulated.** They use WebKit on Windows with made-up touches, which isn't Safari on a phone. It has been tried by hand on one iPhone, so try it again after changing the viewer: drag, pinch, tap a part, rotate the phone, and switch apps and back.
- **There's little room left.** The site is 2.8 MB uncompressed, against its 3 MB limit.

## Next step

**Add the other seven cylinders.** Copying cylinder 1 would break the size limit: shapes take 1.8 MB and motion 0.2 MB per cylinder. The cylinders need to share one set of shapes, and one set of motion shifted by firing order.

Measurements from a real LS6 would improve the model most. The ones that matter are the rocker's two arm lengths and pivot height, valve position along the crank, and how far the pushrod sits up inside the lifter.

## Estimated items

This list is generated from the data file. *Chosen* means no source was found, so the value was picked to look right and to clear its neighbors. *Follows from other values* means it was worked out from other entries by a formula in the data file.

A few estimates aren't numbers:

- The overall outline of every part. The dimensions below set its size, but the form itself is a guess.
- The lobe curve between the listed durations.
- One rocker shape serves both valves, and its bolt is parallel to the valve stem.
- The intake valve is the one toward the front. This comes from forum threads.

<details>
<summary><b>Show every estimated dimension</b></summary>

<!-- estimates:start -->

**156 of the 188 dimensions are estimates.**

**Block (bore and deck)**

| Item | Value | Basis |
|---|---|---|
| Bore length shown | 5.4 in | Chosen. |
| Deck thickness in the intersection check | 0.5 in | Chosen. Not drawn. |
| Deck shown past the bore | 0.55 in | Chosen. |

**Crankshaft**

| Item | Value | Basis |
|---|---|---|
| Rod journal width | 1.902 in | From [LS1Tech, LS1/LS6 Engine Dimensions & Clearances](https://ls1tech.com/forums/showthread.php?p=12096747). Forum list only. Carries two rods. |
| Main journal width | 1.05 in | Chosen. |
| Counterweight radius | 3.05 in | Chosen. Limited by piston skirt clearance at bottom center. |
| Thrust face height on webs | 0.03 in | Chosen. |
| Rod journal fillet | 0.06 in | Chosen. |
| Web radius around rod journal | 1.32 in | Chosen. |
| Web radius around main journal | 1.6 in | Chosen. |
| Counterweight half angle | 62° | Chosen. |
| Main journal drilling | 0.8 in | Chosen. |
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
| Piston diameter | 3.8965 in | Chosen. |
| Skirt below pin | 0.85 in | Chosen. |
| Wrist pin offset | 0 in | Chosen. No source found. Zero matches the rest of the brief. |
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
| Cam journal | 2.165 in | From [LS1Tech, LS1/LS6 Engine Dimensions & Clearances](https://ls1tech.com/forums/showthread.php?p=12096747). The lobe tip must pass through this bearing. |
| Lobe base circle | 0.748 in | From [LS1Tech, LS1/LS6 Engine Dimensions & Clearances](https://ls1tech.com/forums/showthread.php?p=12096747). The source calls it base circle. It only fits the cam journal if it is a radius. |
| Lobe width | 0.55 in | Chosen. |
| Intake centerline, after top center | 120° | From [LS1Tech, LS6 camshaft specs, post 7](https://ls1tech.com/forums/generation-iii-internal-engine/432672-ls6-camshaft-specs.html). Lobe separation alone does not set timing. Unsourced forum table, but it averages to 117.5. |
| Exhaust centerline, before top center | 115° | From [LS1Tech, LS6 camshaft specs, post 7](https://ls1tech.com/forums/generation-iii-internal-engine/432672-ls6-camshaft-specs.html). |
| Intake duration at 0.006 | 270° | From [LS1Tech, LS6 camshaft specs, post 7](https://ls1tech.com/forums/generation-iii-internal-engine/432672-ls6-camshaft-specs.html). |
| Exhaust duration at 0.006 | 277° | From [LS1Tech, LS6 camshaft specs, post 7](https://ls1tech.com/forums/generation-iii-internal-engine/432672-ls6-camshaft-specs.html). |
| Intake duration at 0.200 | 125° | From [LS1Tech, LS6 camshaft specs, post 7](https://ls1tech.com/forums/generation-iii-internal-engine/432672-ls6-camshaft-specs.html). |
| Exhaust duration at 0.200 | 135° | From [LS1Tech, LS6 camshaft specs, post 7](https://ls1tech.com/forums/generation-iii-internal-engine/432672-ls6-camshaft-specs.html). |
| Lobe half-width at zero lift, cam degrees | 80° | Chosen. |
| Cam core | 1.15 in | Chosen. |
| Cam center drilling | 0.62 in | Chosen. |
| Core past the lobes | 0.3 in | Chosen. |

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
| Valve stem | 0.3135 in | From [LS1Tech, LS1/LS6 Engine Dimensions & Clearances](https://ls1tech.com/forums/showthread.php?p=12096747). Listed as 7.955 to 7.976 mm. |
| Valve head edge thickness | 0.05 in | Chosen. |
| Valve spacing | 1.91 in | From [LS1Tech, OEM valve spacing, posts 3 and 5](https://ls1tech.com/forums/advanced-engineering-tech/1818345-oem-valve-spacing.html). |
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

<!-- estimates:end -->
</details>

## License

[MIT](LICENSE)
