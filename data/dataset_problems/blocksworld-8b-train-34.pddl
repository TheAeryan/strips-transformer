

(define (problem BW-rand-8)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7 b8  - block)

(:init
(handempty)
(on b1 b6)
(on b2 b7)
(on b3 b8)
(on b4 b3)
(ontable b5)
(ontable b6)
(ontable b7)
(on b8 b5)
(clear b1)
(clear b2)
(clear b4)
)

(:goal
(and
(on b1 b5)
(on b2 b4)
(on b3 b2)
(on b5 b8)
(on b6 b3)
(on b7 b1)
(on b8 b6))
)
)


