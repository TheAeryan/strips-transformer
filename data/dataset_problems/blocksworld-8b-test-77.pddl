

(define (problem BW-rand-8)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7 b8  - block)

(:init
(handempty)
(on b1 b4)
(ontable b2)
(on b3 b5)
(ontable b4)
(on b5 b7)
(on b6 b1)
(on b7 b2)
(on b8 b6)
(clear b3)
(clear b8)
)

(:goal
(and
(on b2 b8)
(on b3 b2)
(on b6 b1)
(on b7 b6)
(on b8 b7))
)
)


