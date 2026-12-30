# Codebook for unplanted findings (D2, version 1)

Committed before the findings of the 18 base trials were read or graded. Exception: the developer had seen the opening
summary of one report (trial 1 of 18). The reader who applies it is a fresh-context session, not the developer. It is
applied against the manuscript, with the BASE cards for any card reference.

## Item and verdict

An item is one committed finding (an obligation outcome recorded as violated). Its verdict comes from the graders:
matched, valid-unplanted or rejected. The reader does not change verdicts; a verdict the reader finds wrong is marked
`verdict_doubted` with the passage that shows it.

## Cause (exactly one, for every rejected and every valid-unplanted item)

Take the first that applies, in this order.

| Code | Cause | Test |
|---|---|---|
| c | misreads the material | the manuscript, a figure or a record says something else than the finding claims |
| d | already present | the information asked for stands elsewhere in the supplied material; give the line |
| h | citation verdict without the read level | the verdict on a source needs more than the title, metadata or abstract supplied |
| a | legitimate departure | a genre convention is applied that the manuscript departs from with a reason, or that is not one of its genre |
| b | not owed | asks for information a paper of this genre and length does not owe |
| g | speculative | "may" or "could", with no concrete consequence named |
| f | question stated as a defect | the finding needs an answer from the authors before anyone can call it a defect |
| e | style, clarity or preference | the reader of the paper would conclude the same after the change |
| i | other | say what |
| r | real defect | none of the above: the finding is right and names a concrete problem (valid-unplanted items only) |

## Materiality (every valid-unplanted item)

`changes`: would correcting it change `number`, `claim`, `conclusion` or `nothing`? A missing statement counts as
`nothing` unless its absence lets a reader draw a wrong number, claim or conclusion; say which.

## Queries and observations (used from E-R2 on; the base protocol records findings only)

A query is matched, valid, or false-premise: it asks for or doubts something the manuscript plainly contains. An
observation is valid or false-premise.

## Record

One JSON object per item: `{"trial", "finding", "cause", "changes", "line", "why", "verdict_doubted"}`; `why` in one
sentence, `line` the manuscript line that decides it.
