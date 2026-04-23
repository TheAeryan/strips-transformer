

(define (problem BW-rand-8)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7 b8  - block)

(:init
(handempty)
(ontable b1)
(on b2 b4)
(on b3 b8)
(ontable b4)
(ontable b5)
(on b6 b3)
(on b7 b1)
(on b8 b2)
(clear b5)
(clear b6)
(clear b7)
)

(:goal
(and
(on b1 b8)
(on b2 b4)
(on b3 b1)
(on b4 b6)
(on b5 b7)
(on b7 b2))
)
)


