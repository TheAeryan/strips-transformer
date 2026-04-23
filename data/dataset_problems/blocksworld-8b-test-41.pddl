

(define (problem BW-rand-8)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7 b8  - block)

(:init
(handempty)
(on b1 b4)
(on b2 b3)
(on b3 b6)
(ontable b4)
(ontable b5)
(on b6 b1)
(on b7 b2)
(ontable b8)
(clear b5)
(clear b7)
(clear b8)
)

(:goal
(and
(on b4 b5)
(on b5 b7)
(on b8 b2))
)
)


