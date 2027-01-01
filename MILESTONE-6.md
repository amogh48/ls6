# Milestone 6: teach with it

Working notes. The approved scope, the choices made while building, and what is still open.

## Scope

An optional Learn tab in the same viewer. Lessons ask first, then let the real mechanism answer. Exploring stays the default, and nothing changes for people who only explore.

| Step | What it adds | State |
|---|---|---|
| 6.1 The question | Learn tab, lesson player, content checks, and the first five steps of "Which cylinder fires next?" | Built |
| 6.2 The full discovery | Both cylinders side by side, chalk marks on the sprockets, all eight in order, links that open a lesson | Built |
| 6.3 Four-stroke | "How does a four-stroke engine work?", with a labeled illustration of the gas | Built |
| | **First release** | Published, as pull request 5 |
| 6.4 Camshaft | "How does the camshaft open a valve?" | Built |
| 6.5 Component notes | A closed "How it works" row on 12 part cards | Built |
| | **Second release** | Published, as pull request 6 |
| 6.6 Phones | All three lessons on small screens, upright and sideways | Built |
| | **Third release** | Published, as pull request 7 |

In the list of lessons, the four-stroke one comes first, then "Which cylinder fires next?", then the camshaft.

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

## Choices in 6.3

1. **The engine opens in three presses, not one.** The plan had one button that did it all on a timer. Three presses leave time to look at each layer and say what it shows.
2. **The engine rolls on its own, apart from the camera.** Grabbing the view stops the camera, as always, but the engine still finishes standing upright. It would otherwise be left leaning at some odd angle.
3. **The prediction starts at 80°, not 90°.** The exhaust valve starts to move at 88° in the model, so "both valves are shut" isn't quite true at 90°.
4. **Each stroke stops one degree short.** At exactly 180° apart, the readouts would already name the next stroke.
5. **Step titles don't name their stroke.** They first did, and "First trip down: intake" answered its own question. The names now come with the answers.
6. **A near miss counts as a click.** The valve stems are only a few pixels wide. While a question is about parts, a click within 15 pixels of one counts, and so does a click on its name.
7. **"Which stroke is this?" has its own step.** It shows the piston with no valves, so "can't tell" is the right answer. The valves appear once it's answered.
8. **The gas block has a flat top.** Its size is right, but a real chamber isn't flat, so the shut valves reach up to 0.2 in into it.
9. **What the sources didn't support was left out.** That covers why the exhaust valve opens early, why the intake valve shuts late, and what keeps the crank turning beyond the other cylinders. The first lesson also claimed that spark timing changes with speed and load. Nothing read supported it, so that part is gone and the rest now has a source.

Trying both lessons through the same checks turned up three faults from 6.2, now fixed:

- Now and then, the text at the end of a guided turn never appeared. It showed up once in two full test runs. A frame could land on the end while rounding left the clock just short of it.
- The lift chart was slightly too tall for the panel in a lesson, which would have cut off the stroke names.
- Ending a lesson always moved the keyboard focus to the first lesson in the list, not the one just left.

## Choices in 6.4

1. **The model gained one readout and nothing else.** "Intake lifter rise" comes from the same lobe curve that moves the lifter. Every shape in the rebuilt file is byte for byte the published one, and the full collision check was run again.
2. **The rocker question gives one number and asks for the other.** Lifter rise is on show, and valve lift stays hidden until you answer. "Go deeper" says the ratio is published but the rocker's shape was drawn to hold it steady.
3. **The lobe is shown as a slice.** The plan looked along the camshaft, but its front journal is bigger than the lobe and hid it. The first way of filling the cut left stray dots around the edges that twinkled as it turned. Now the real cross-section is worked out once, and there are none.
4. **The parts come on while the engine runs.** Pressing "What's moving that?" or "Next link" no longer sends the crank back to where the step began.
5. **The chart shows one curve when only one valve is in question.** It keeps the scale it has with both.
6. **The chalk marks don't start at the top.** The plan's words would have said they did. The lesson now says one mark is back where it started and the other is on the opposite side.
7. **"Lighter valves" is GM's claim, with its source.** The lesson says that valve float exists, and that this model has no forces and can't show it.
8. **The new readout is hidden on phones.** A comparison with the published site showed that it took 38 pixels from the view there. On a computer the layout is exactly the same.

## Choices in 6.5

1. **Twelve notes cover 21 cards.** Intake and exhaust parts share one. So do the chain and its two sprockets, and the oil pump and its two gears.
2. **Every line names its source, or says the model shows it.** The script refuses a line that does neither. Estimates can't be stated, which kept out the flywheel's weight and the number of chain links.
3. **The notes travel in the lessons file.** The viewer already has a small list of which parts have one, so a card can show the row without fetching anything.
4. **The buttons open a step, not a lesson.** Links still start at step 1. Ending the lesson leads back to the card. Two steps leaned on the one before, so their first lines were reworded.
5. **The flywheel and oil pump have no button.** No lesson is about them. The script caught the flywheel's first link, which led to a step that never shows it.
6. **During a lesson, a card's note has no button.** It would throw away your place. It's there while the lesson is paused.
7. **On phones the notes open, without the button.** Lessons still needed a wide screen then. 6.6 added the button.

## Choices in 6.6

1. **The lesson sits under the engine, not over it.** The sheet that holds the parts list covers the slider, and a lesson needs both.
2. **The engine gets about 40% of an upright screen, at every step.** Amogh tried it on an iPhone and found it big enough. One fixed height keeps the engine from jumping between steps.
3. **Back and Next stay at the bottom.** Only the card's text scrolls, and a new reply scrolls into view.
4. **Names can go in a row under the engine.** Beside it, they shrank the two cylinders of "Which cylinder fires next?" to about two thirds of the size. The view tries both ways and uses the row only when the parts come at least 10% closer.
5. **The table of values lies on its side.** Each value has a column and each cylinder a row, so four values for two cylinders fit in the height of the chart.
6. **"Click it" became "Pick it"** in three questions, on every screen, since phones have nothing to click with.
7. **Narrowing a computer's window no longer pauses a lesson.** It switches to the phone layout and carries on.

A hidden chart kept the dots of curves it no longer had, which stopped a lesson from opening. Only the phone layout could cause that. It's fixed.

## Sizes

| | Before | After 6.1 | After 6.2 | After 6.3 | After 6.4 | After 6.5 | After 6.6 | Limit |
|---|---|---|---|---|---|---|---|---|
| Model | 1,858,756 | 1,858,756 | 1,858,756 | 1,858,756 | 1,862,148 | 1,862,148 | 1,862,148 | 2,200,000 |
| Site | 2,593,407 | 2,618,855 | 2,632,619 | 2,659,478 | 2,689,976 | 2,702,692 | 2,706,220 | 3,000,000 |
| Lessons | | 5,858 | 10,038 | 27,462 | 43,568 | 54,084 | 54,081 | 120,000 |

## Progress

- [x] 6.1 built. 111,948 pairs checked again, no overlaps. Tests: 273 in Python and 114 in the browsers.
- [x] 6.2 built. The engine itself didn't change, so its collision report still stands.
- [x] Tests: 291 in Python and 125 in the browsers pass (76 more are skipped, each meant for another screen size).
- [x] Side by side runs at about 120 frames a second at 1920×1080 on an RTX 2080, the same as the single view.
- [x] 6.3 built. The engine itself didn't change here either.
- [x] Tests: 324 in Python and 140 in the browsers pass (106 more are skipped, each meant for another screen size).
- [x] First release merged and checked on the live site.
- [x] 6.4 built. 111,948 pairs checked again after the new readout, no overlaps.
- [x] Tests: 349 in Python and 156 in the browsers pass (132 more are skipped, each meant for another screen size).
- [x] 6.5 built. Explore's layout matches the published site exactly at seven window sizes, three of them phones held upright.
- [x] Tests: 367 in Python and 162 in the browsers pass (138 more are skipped, each meant for another screen size).
- [x] 6.4 and 6.5 tried by Amogh.
- [x] Second release merged and checked on the live site.
- [x] 6.6 built. Explore matches the published site exactly at seven window sizes, and so do the lesson steps compared at three computer sizes.
- [x] Tests: 170 in the browsers pass (139 more are skipped, each meant for another screen size). The model and the Python code didn't change, so in Python only the lesson and README tests were run again.
- [x] The phone layout tried by Amogh on an iPhone.
- [x] 6.1, 6.2 and 6.3 tried by Amogh, on an iPhone. The lessons went well and made sense.
- [ ] The four-stroke lesson tried by someone new to engines. Can they say why it takes two turns, and do they take the gas for a simulation? Not done, since no one was available to try it. Amogh expects it would work for a beginner.
