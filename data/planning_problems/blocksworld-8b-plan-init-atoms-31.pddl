

(define (problem BW-rand-8)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7 b8  - block)

(:init
(handempty)
(on b1 b7)
(on b2 b8)
(on b3 b5)
(ontable b4)
(on b5 b2)
(on b6 b1)
(ontable b7)
(on b8 b4)
(clear b3)
(clear b6)
)

(:goal
(and
(on b3 b7)
(on b4 b3)
(on b5 b6)
(on b6 b1)
(on b7 b2)
(on b8 b4))
)
)


