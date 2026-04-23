

(define (problem BW-rand-8)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7 b8  - block)

(:init
(handempty)
(on b1 b4)
(on b2 b5)
(ontable b3)
(on b4 b6)
(ontable b5)
(on b6 b3)
(ontable b7)
(on b8 b1)
(clear b2)
(clear b7)
(clear b8)
)

(:goal
(and
(on b2 b1)
(on b5 b4)
(on b6 b7)
(on b8 b2))
)
)


