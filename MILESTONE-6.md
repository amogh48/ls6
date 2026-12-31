# Milestone 6: teach with it

Working notes. The approved scope, the choices made while building, and what is still open.

## Scope

An optional Learn tab in the same viewer. Lessons ask first, then let the real mechanism answer. Exploring stays the default, and nothing changes for people who only explore.

| Step | What it adds | State |
|---|---|---|
| 6.1 The question | Learn tab, lesson player, content checks, and the first five steps of "Which cylinder fires next?" | Built |
| 6.2 The full discovery | Both cylinders side by side, chalk marks on the sprockets, all eight in order, links that open a lesson | Built |
| 6.3 Four-stroke | "How does a four-stroke engine work?", with a labeled illustration of the gas | Next |
| | **First release** | |
| 6.4 Camshaft | "How does the camshaft open a valve?" | |
| 6.5 Component notes | A closed "How it works" row on 12 part cards | |
| | **Second release** | |
| 6.6 Phones | A compact version for small screens | |

In the list of lessons, the four-stroke one will come first, then "Which cylinder fires next?", then the camshaft.

## Rules

- No new parts, dependencies or backend. The size limits don't move: model 2.2 MB, site 3 MB.
- The viewer still contains no engine words. Lesson text, parts and cylinders live in `data/lessons`.
- Nothing a lesson says about the engine goes unchecked. Facts are compared with the exported model, and numbers in the text are filled in from it.
- A claim the model can't show needs a source.
- Commit after every step. Nothing is pushed or published until Amogh says so.

## Choices in 6.1

1. **Steps list the readouts they show, not the ones they hide.** The plan had a list of things to withhold. A step that forgot an entry would have given the answer away. Now anything not listed stays hidden.
2. **The view is straight on, through a longer lens.** The plan's view from slightly above made cylinder 6 look smaller and higher than cylinder 1. That undercuts "same height, moving together". A 10° lens from the front makes them match, and cylinder 1's open exhaust valve shows clearly below its intake valve.
3. **Speed is switched off during a guided turn.** Guided turns have their own pace, so the setting would have shown a speed that wasn't true. It still sets the speed of Play.
4. **The view keeps clear of the labels.** They first covered the spark plugs when the pistons were at the top.
5. **Leftover camera spin is dropped before the program moves the camera.** After a drag, the controls hold on to about 1° of turn and add it later. That made "Restore view" come back for no reason. Fit view is now exact too.
6. **More than one cylinder button can look pressed.** While a lesson is paused, 1 and 6 are both on show, so both are marked.
7. **The model was rebuilt once,** because its index now names the lessons file. Its shapes, motion and data came out identical. Only the fingerprint changed.

## Choices in 6.2

1. **Side by side is a choice in the first question, and the starting view for the swap.** Steps 2 and 3 open in the engine, so you still see where the cylinders are. Steps 4 and 5 open side by side, where the valves are easiest to compare.
2. **Side by side leaves room for the whole stroke.** It first framed only the pistons near the top. At the bottom they went behind their own names.
3. **The crank's mark is one painted tooth.** A longer mark ran into the slot for the key and bent over the hub. Marks now narrow with the surface they are on and skip gaps.
4. **Turning past a start by hand counts.** The row fills in only going forward and only in order, so dragging backward or jumping around can't skip one.
5. **"Next to fire" pressed early finishes the turn it is on.** Quick presses can't lose or repeat a cylinder.
6. **No reason is given for GM's change of firing order.** The lesson shows that swapping two pairs turns the older order into this one. A source supports that and the name "companion cylinders". None traced the reason to GM.
7. **Links always start at step 1.** Opening one in the middle would show an answer before its question.

## Sizes

| | Before | After 6.1 | After 6.2 | Limit |
|---|---|---|---|---|
| Model | 1,858,756 | 1,858,756 | 1,858,756 | 2,200,000 |
| Site | 2,593,407 | 2,618,855 | 2,632,619 | 3,000,000 |
| Lessons | | 5,858 | 10,038 | 120,000 |

## Progress

- [x] 6.1 built. 111,948 pairs checked again, no overlaps. Tests: 273 in Python and 114 in the browsers.
- [x] 6.2 built. The engine itself didn't change, so its collision report still stands.
- [x] Tests: 291 in Python and 125 in the browsers pass (76 more are skipped, each meant for another screen size).
- [x] Side by side runs at about 120 frames a second at 1920×1080 on an RTX 2080, the same as the single view.
- [ ] 6.1 and 6.2 tried by Amogh.
