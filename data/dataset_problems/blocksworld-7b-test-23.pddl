

(define (problem BW-rand-7)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7  - block)

(:init
(handempty)
(ontable b1)
(on b2 b4)
(ontable b3)
(on b4 b6)
(on b5 b2)
(on b6 b1)
(on b7 b5)
(clear b3)
(clear b7)
)

(:goal
(and
(on b2 b1)
(on b3 b2)
(on b6 b3))
)
)


