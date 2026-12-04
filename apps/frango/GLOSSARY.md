# frango

A coach for weight training: it holds the plan, guides a session set by set, records
what was actually lifted, and recommends the next load from what came before. Two
users, one gym, one rotation each.

The words below are the ones the code and the issues use. They are English because
everything written down here is; the bot speaks Brazilian Portuguese, and the
`_pt-BR_` line is the word it says out loud. Two of those words collide with each
other in gym Portuguese, which is why they are written down — see *Set* and *Workout*.

## Language

### Movements and equipment

**Exercise**:
A movement pattern, named independently of the implement it is performed on —
"supino inclinado", never "supino na máquina da esquerda".
_pt-BR_: exercício
_Avoid_: movement, lift

**Equipment instance**:
One specific implement that loads are recorded against: a particular machine, a
particular dumbbell rack, a barbell. Two machines of the same model are two
instances, and both users share a single catalog of them.
_pt-BR_: aparelho
_Avoid_: machine, station, equipment

**Load**:
The number a set was performed at. Its reading depends on the implement: real
kilos on a bar or a dumbbell, a stack position on a pin machine, and on a
bodyweight exercise the weight *added* to bodyweight, absent when there is none.
A load is only ever meaningful against the same equipment instance.
_pt-BR_: carga
_Avoid_: weight, resistance

### Doing the work

**Session**:
One stretch of training that actually happened. It sets out from one or more
workouts in the rotation and carries the prescriptions it intended to do, so what
was planned stays visible even after the plan changes.
_pt-BR_: treino de hoje
_Avoid_: workout, session log, training day

**Set**:
One contiguous run of repetitions at one load. Every set carries a role.
_pt-BR_: série — note that in everyday gym Portuguese *série* also means a whole
program ("minha série"); the bot uses it only for a single set, and says *treino*
for the program.
_Avoid_: round, rep set

**Working set**:
A set performed at the intended load. The only role progressive overload reads.
_pt-BR_: série valendo
_Avoid_: real set, main set

**Warm-up set**:
A lighter set performed before the working sets, in practice only on the first
exercise of a session. Recorded when the user mentions one, never asked for.
_pt-BR_: aquecimento
_Avoid_: prep set

**Drop set**:
A set taken immediately after another at a reduced load, with no rest. Each drop
is its own set; a "drop set" is therefore two or three sets, not one.
_pt-BR_: drop
_Avoid_: strip set, descending set

**RIR**:
Reps in reserve — how many more repetitions the user could have done at the end of
a set. The subjective half of what a set records, next to load and repetitions.
_pt-BR_: how many were left over ("sobrou umas duas")
_Avoid_: RPE, effort, intensity

### The plan

**Plan**:
A user's rotation of workouts, in order. It advances by training rather than by the
calendar, so a skipped day costs nothing and leaves no hole to pay back.
_pt-BR_: plano
_Avoid_: program, split, schedule, routine

**Workout**:
One entry in the rotation: an ordered list of prescriptions. Identified by its
position in the rotation (A, B, C), never by a day of the week.
_pt-BR_: treino A
_Avoid_: workout day, split day, training day

**Prescription**:
What a workout asks for on one exercise: sets, repetitions and a load. It attaches
to the exercise, not to each individual set.
_pt-BR_: prescrição
_Avoid_: target, goal, prescribed set

**Deviation**:
Any difference between the prescriptions a session set out with and what was
actually done — fewer sets than asked, a heavier load after an easy first set, an
exercise not reached. It is signal about the next session, not a failure.
_pt-BR_: the bot describes it in words; it has no label
_Avoid_: miss, skip, failure, non-compliance

**Substitution**:
A deviation in which one exercise is replaced by another, usually because the
equipment was occupied. The original prescription remains, unfulfilled and naming
what replaced it, while the substitute's sets enter its own history as any other
sets would.
_pt-BR_: substituição
_Avoid_: swap, alternative, replacement exercise

### Progress

**Baseline**:
A user's current reference performance for one pairing of exercise and equipment
instance — what the next prescription is computed from.
_pt-BR_: referência
_Avoid_: PR, max, personal best, starting point

**Baseline fork**:
A deliberate break in a baseline, created only when the user confirms that
something changed which makes earlier loads no longer comparable. The earlier
baseline is kept, and nothing reads across a fork, so a fork can never be read as
a regression.
_pt-BR_: the bot asks whether something changed; the break itself has no name
_Avoid_: reset, restart, new baseline

**Performance history**:
Every working set one user has recorded for one pairing of exercise and equipment
instance. Progressive overload reads only the part of it since the current baseline
fork.
_pt-BR_: histórico
_Avoid_: log, records, stats, progress
