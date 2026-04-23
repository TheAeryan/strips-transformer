

(define (problem BW-rand-7)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7  - block)

(:init
(handempty)
(ontable b1)
(ontable b2)
(on b3 b5)
(ontable b4)
(ontable b5)
(ontable b6)
(ontable b7)
(clear b1)
(clear b2)
(clear b3)
(clear b4)
(clear b6)
(clear b7)
)

(:goal
(and
(on b2 b3)
(on b3 b1)
(on b4 b7)
(on b5 b6)
(on b6 b2))
)
)


