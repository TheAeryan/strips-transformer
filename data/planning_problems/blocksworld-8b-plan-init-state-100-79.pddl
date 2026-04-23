

(define (problem BW-rand-8)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7 b8  - block)

(:init
(handempty)
(ontable b1)
(on b2 b3)
(on b3 b7)
(on b4 b1)
(on b5 b8)
(on b6 b5)
(on b7 b6)
(ontable b8)
(clear b2)
(clear b4)
)

(:goal
(and
(on b1 b7)
(on b2 b4)
(on b3 b2)
(on b4 b8)
(on b5 b3)
(on b7 b5)
(on b8 b6))
)
)


