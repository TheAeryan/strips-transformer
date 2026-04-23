

(define (problem BW-rand-8)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7 b8  - block)

(:init
(handempty)
(on b1 b6)
(on b2 b1)
(on b3 b8)
(on b4 b2)
(on b5 b7)
(ontable b6)
(on b7 b3)
(on b8 b4)
(clear b5)
)

(:goal
(and
(on b1 b5)
(on b2 b1)
(on b4 b8)
(on b5 b3)
(on b7 b6)
(on b8 b7))
)
)


