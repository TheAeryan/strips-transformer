;;; Blocksworld problem

(define (problem blocksworld_0)
(:domain blocksworld)

(:objects b1 b2 b3 - block)

(:init
    (handempty)
    (ontable b1)
    (on b2 b1)
    (ontable b3)
    (clear b2)
    (clear b3)
)

;;; When generating traces we don't care about the goal
(:goal
    (and)
)
)