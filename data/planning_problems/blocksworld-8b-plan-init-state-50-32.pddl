

(define (problem BW-rand-8)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7 b8  - block)

(:init
(handempty)
(ontable b1)
(ontable b2)
(on b3 b7)
(on b4 b1)
(on b5 b6)
(on b6 b3)
(on b7 b4)
(on b8 b5)
(clear b2)
(clear b8)
)

(:goal
(and
(on b1 b5)
(on b2 b1)
(on b3 b4)
(on b4 b2)
(on b5 b6)
(on b7 b8))
)
)


