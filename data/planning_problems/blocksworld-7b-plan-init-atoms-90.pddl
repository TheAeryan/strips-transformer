

(define (problem BW-rand-7)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7  - block)

(:init
(handempty)
(on b1 b7)
(ontable b2)
(on b3 b2)
(on b4 b3)
(ontable b5)
(ontable b6)
(ontable b7)
(clear b1)
(clear b4)
(clear b5)
(clear b6)
)

(:goal
(and
(on b5 b4)
(on b7 b2))
)
)


