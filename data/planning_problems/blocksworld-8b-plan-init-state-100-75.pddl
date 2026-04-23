

(define (problem BW-rand-8)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7 b8  - block)

(:init
(handempty)
(on b1 b8)
(on b2 b1)
(on b3 b4)
(ontable b4)
(on b5 b7)
(on b6 b3)
(ontable b7)
(on b8 b6)
(clear b2)
(clear b5)
)

(:goal
(and
(on b1 b7)
(on b2 b8)
(on b3 b2)
(on b4 b3)
(on b5 b4)
(on b6 b1)
(on b8 b6))
)
)


