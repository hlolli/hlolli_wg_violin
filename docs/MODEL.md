# Model notes

This file records the facts that are easy to break while changing the model.
The tests are the final check.

## Signal path

Each handle owns four G, D, A, and E string states. A voice runs a two-rail
digital waveguide and returns a quiet direct signal. It also writes bridge
force into a hidden per-string lane. The force tap reads the bridge after
one-way travel from the bow. The bow reads the round-trip reflection.

The resonance opcode reads the four lanes from the prior Csound block. It
drives twenty-one body modes and returns wet stereo sound. A separate force
history carries string-to-string feedback across 128 samples or one engine
block, whichever is longer. Both paths work in either opcode order.

The plug-in ends at the direct and body outputs. Distance, microphone tone,
and room effects belong in the score or host.

## String state

Each string keeps:

- two travelling-wave rails and their loss filters
- pitch, stop position, and finger pressure
- bow state, contact memory, heat, and hair motion
- articulation and release state
- vibrato phase and pitch glide
- harmonic touch state
- pluck and wood-contact state
- bridge input and deterministic noise state

That state lives on the violin handle, not on one score note. A clean legato
handoff can therefore change opcode instances without restarting the string.

An exact handoff must not overlap. Direct arco keeps bow state. Tremolo also
keeps its stroke phase. A new bowed attack keeps the rails but rearms contact.
A falling trigger releases contact and starts the chosen rail damping.
An arco or détaché bow keeps its last speed and force while contact fades
with a 2 ms time constant.
Open strings played arco or détaché keep their normal rail losses and get
1 percent of the added release damping. A stopped arco or détaché string
holds its pitch when the controller or renderer asks to reopen it after
release. It reopens once its bridge RMS falls to 0.5 percent of its level at
release, or after 380 ms. A new bow stroke can change pitch at once.
Automatic reopening keeps the damping of the stopped note's tail.
On a stopped arco or détaché release, extra loss rises at lift, then eases
to let the stopped pitch ring. The normal release loss returns by 99 ms.

Short gaps step the missing samples. Medium gaps use a bounded state update.
Gaps longer than six seconds clear the rail. State must never remain frozen
through silence.

## Bow and exciters

The bow uses a main contact and a weaker second edge with a separate
stick-slip calculation and propagation delay. The second edge refines its
sliding force using the slip left after the string responds on ordinary notes.
A small contact-memory term, a heat state, and spring-damper hair motion add
history. Force, signed speed, and position remain live at k-rate.
On a stopped G, D or E string under a settled arco stroke, a small variation
in hair speed carries bow texture into the contact solver. On G, the variation
tapers as the vibrating length shortens. On E, it builds as the finger moves
away from the nut, then tapers as the stop approaches an octave above the open
string. Faster strokes also reduce it.
The rosin memory uses an implicit step during slip so it can relax toward
its target without stepping past it.
Light détaché strokes build bow contact more slowly as force drops.
Light détaché strokes near the bridge on shallow E-string stops briefly
take more bow pressure to start stick–slip motion.
When the finger shortens the string during a quick reattack in the same
bow direction, the stroke picks up from the contact left at the lift.
Slow arco strokes on the open A string also build contact more gradually.
On the open E string, the contact rise slows for light, slow arco strokes.
During an arco or détaché bow change, the contact dip follows the reversal
of the smoothed bow speed.
Arco and détaché bursts pass through a 6.5 kHz one-pole filter before they
excite the string. For ordinary arco and détaché notes the burst grows with
slip speed at the start of contact or at bow reversal.
When other strings are driving the bridge, a firm arco or détaché stroke
near the bridge takes less pressure on the open E string after a short lift.
The cap eases out by 55 ms of contact so the returning bow can settle into
one slip per cycle. The cap gives way near the solver's force limit.
Fast, firm returns near the bridge on open A and E also ease pressure during
the first 66 ms of contact. The same attack shape takes more pressure off a
shallow stop on the E string. After a shorter lift, a firm return on that
stop starts with still less pressure. The limit rises with bow speed.
When ordinary arco or détaché settles into regular extra slips, a 34 ms
pressure pulse helps the string return to one slip per cycle. The pulse eases
in and out over 12 ms. During firm partial contact it can ease pressure if
the bow is close to the solver's force limit. On the open D string, the pulse
adds less force at slow bow speeds. A firm stroke on a short stopped E string
can ease pressure farther during this pulse. The bow also takes less load
at first contact on these short stops. Both changes leave the travelling
waves in place. On D, A, and E the pulse can also raise partial contact
toward 0.50. The support fades as the bow lifts.
If recovery repeats within 100 ms and the string is slipping about halfway
through each cycle, the bow adds pressure around the early slip. That gives
the travelling wave time to return for one slip per cycle. On a shallow E
stop with a fast, firm stroke near the bridge, the repeat pulse eases the
load when other strings drive the bridge. Its force limit stays at or above
the estimated minimum for steady bowing.
On a shallow G-string stop under partial bow contact, slips about a third
of a cycle apart move this pressure rise earlier. The bow can do that on
the first recovery pulse.
On light strokes with the G string stopped closer to the nut, recovery
adds less pressure during the first 250 ms of contact.
A slow, settled stroke on a stopped G or D string can use more pressure when
the finger end reflects less than the bridge. The added pressure tapers out
as the bow moves faster and stays below the normal force limit.
Bow load reduces the modeled fingerboard clearance, up to the limit at
0.90 N. The clearance returns as the bow lifts.

The same rails also receive normal and left-hand pizzicato, Bartók pizzicato,
col legno battuto, and col legno tratto. One-shot sounds fire once per rising
edge. Their tail remains on the physical string after the edge ends.

`kStrange = 0` is the normal path. Negative values make contact weaker and
airier. Positive values add more coupling, dispersion, a bounded subharmonic,
and a high-force squeal region. Every branch has finite and level limits.

## Harmonics and pitch

The voice input always gives the sounding pitch. For harmonic order `N`, the
model derives an internal string pitch of `kFrequency / N` and places the
touch at the matching node. The touch reflects and transmits waves along the
nut-side branch. Period-based filtering helps the requested partial speak on
rapid attacks. Natural and artificial harmonics use the same stored rails.

The model increases high-frequency loss at the stopped finger. The nut-side
reflection cutoff drops as the vibrating length shortens, up to a fixed
limit. On G and D, shallow stops retain more of the open-string cutoff.
The stopped D string adds a prompt reflection alongside the slower pad
response. Both components share the same loop gain.
The E string adds more loss through the first octave. Its open and shallow
stopped notes have less of that extra loss. The extra loss also tapers away
as the speaking length goes from one half to one quarter.
The pitch solver includes the phase of the reflection.
On ordinary bowed stops, vibrato moves the finger end of the speaking
length while keeping the bow-to-bridge distance set by the bow control.

The optional A4 constructor value retunes all pitch-linked state together.
The score still has to send note frequencies in the same tuning.

## Body

The body is a one-way bridge-force to radiation model. It has twenty-one complex
modes from 265 Hz to 4.01 kHz. Eighteen modes use separate input gains for each
string. The G string drives the 430 Hz, 810 Hz, 878 Hz, both modes near 1.1 kHz,
and the modes at 1.71 kHz and near 2 kHz more. It drives the 1.033 kHz mode
less. The A string drives the 810 Hz mode less. It adds phase-shifted drive
to the 878 Hz mode near its open second harmonic. Part of that phase shift
and the phase-shifted drive at 1.033 kHz fade near the nut as the finger
shortens the string. Part of the 1.033 kHz drive lasts into shallow stops. The G string drives two narrow modes around 665 Hz.
The lower narrow mode radiates in the opposite polarity.
The G string drives the broad 2.32 kHz mode less when a finger shortens it.
The renderer reads the G-, A-, and E-string finger positions from the same block
as the bridge force. The D string drives an opposing narrow mode near 2.35 kHz.
As the finger shortens the G string, this mode takes more of the drive
from the broad mode. A wider opposing mode near 2.35 kHz shares that drive
across middle stops on the G string. The broad mode regains some drive
as the wider mode fades on shorter speaking lengths. During that fade,
both modes also receive a phase-shifted part of the G-string drive.
The balance and phase of the drive around 2.35 kHz change as the finger
moves into and through this range. As the wider mode fades, the G-string
drive also changes phase at 1.71 kHz and changes level and phase at 3.3
and 4.01 kHz.
The E string drives the 665 Hz and 810 Hz modes less and the 3.3 kHz and
4.01 kHz modes more. On shallow stops around a quarter of its length,
the E string also adds phase-shifted drive at 878 Hz. With light bow load,
the extra drive after an open-string rest fades over 125 ms. The open E
string drives the 2.32 kHz mode harder
and the 3.3 kHz mode less. Bow load shapes this balance. The renderer
reads the load from the same block as the bridge force, and the change
fades as the finger shortens the string. The 4.01 kHz drive eases as the
bow takes load on the open E, then grows at medium load. Under medium load,
phase shifts in the E-string drive change how the body modes combine as
the pitch moves through vibrato. The two narrow modes near 665 Hz use
different proportions of displacement and velocity for each channel.
The modes at 430 Hz, 1.033 kHz, 3.3 kHz, and 4.01 kHz and the pairs near
665 Hz, 1.1 kHz, 2 kHz, and 2.35 kHz blend sine output with a velocity
projection. The lower mode near 2 kHz radiates in opposite polarity. The
1.71 kHz and 2.32 kHz modes use the velocity term alone, which has
zero response to steady force.
Mode phase, smoothed gain, and decay live on the handle.

`kBody` changes wet amount, tone, and decay. `kMute` lowers and darkens the
body and raises its modal loss. The body reads no impulse response at runtime.
The string feedback uses fixed coupling gains. A measured driving-point
admittance would be needed to model bridge loading and its effect on bow force.

## Fixed data

The checked JSON under `profiles/` is build input. A Python generator validates
it and replaces the marked C table in `src/hlolli_wg_violin.c`. Never edit that
generated block by hand.

The runtime reads no JSON. It checks the embedded values once when Csound
creates the plug-in manager.

## Safety rules

- Native and WASM builds use the same canonical C file.
- One handle owns one violin. Never share it between players.
- One renderer owns one handle's body.
- All user controls are checked and clamped before they reach the model.
- All long loops have fixed bounds.
- A bad state must recover to finite bounded values.
- Test-only opcodes must stay out of the release module.
- Fitted string loss belongs inside the waveguide. Do not add output tone EQ.
- A model change needs the matching native, worker, and WASM checks.

## Sources behind the design

- Julius O. Smith, *Synthesis of Bowed Strings* (1982).
- Matthias Demoucron, *On the Control of Virtual Violins* (2008).
- Galluzzo, Woodhouse, and Mansour on friction laws for bowed strings.
- Mansour, Woodhouse, and Scavone on minimum bow force.
- Serafin, Avanzini, and Rocchesso on elasto-plastic friction.
- Maestre, Spa, and Smith on hair and thermal friction.
- Holm and Välimäki on violin body modes.
- Karjalainen on position-dependent plucks.
- Bilbao and Torin on string and fingerboard collision.

The notes under [docs/research](research/) record recent local listening and
measurement work. They are reports, not runtime inputs.

[Research sources used](research/papers-used.md) gives links and states what
each source changed or checked.
