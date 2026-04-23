

(define (problem BW-rand-8)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7 b8  - block)

(:init
(handempty)
(ontable b1)
(on b2 b3)
(ontable b3)
(on b4 b6)
(ontable b5)
(on b6 b5)
(on b7 b8)
(on b8 b1)
(clear b2)
(clear b4)
(clear b7)
)

(:goal
(and
(on b1 b8)
(on b2 b6)
(on b4 b2)
(on b5 b1)
(on b6 b7)
(on b7 b5)
(on b8 b3))
)
)


