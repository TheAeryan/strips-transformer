;;; Blocksworld problem

(define (problem blocksworld_0)
(:domain blocksworld)

(:objects b1 b2 b3 - block)

(:init
    (handempty)
    (ontable b1)
    (ontable b2)
    (ontable b3)
    (clear b1)
    (clear b2)
    (clear b3)
)

;;; When generating traces we don't care about the goal
(:goal
    (and)
)
)