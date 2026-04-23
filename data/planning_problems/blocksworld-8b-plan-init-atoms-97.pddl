

(define (problem BW-rand-8)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7 b8  - block)

(:init
(handempty)
(ontable b1)
(ontable b2)
(on b3 b4)
(on b4 b6)
(on b5 b8)
(on b6 b2)
(on b7 b5)
(on b8 b3)
(clear b1)
(clear b7)
)

(:goal
(and
(on b3 b2)
(on b4 b3)
(on b5 b4)
(on b6 b5)
(on b7 b1)
(on b8 b7))
)
)


