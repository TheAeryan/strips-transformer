;;; Blocksworld problem

(define (problem blocksworld_0)
(:domain blocksworld)

(:objects b1 b2 - block)

(:init
    (handempty)
    (ontable b2)
    (on b1 b2)
    (clear b1)
)

;;; When generating traces we don't care about the goal
(:goal
    (and)
)
)