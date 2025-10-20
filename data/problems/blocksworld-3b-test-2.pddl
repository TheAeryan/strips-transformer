;;; Blocksworld problem

(define (problem blocksworld_0)
(:domain blocksworld)

(:objects b1 b2 b3 - block)

(:init
    (holding b1)
    (ontable b2)
    (on b3 b2)
    (clear b3)
)

;;; When generating traces we don't care about the goal
(:goal
    (and)
)
)