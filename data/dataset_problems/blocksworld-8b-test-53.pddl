

(define (problem BW-rand-8)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7 b8  - block)

(:init
(handempty)
(on b1 b4)
(on b2 b1)
(ontable b3)
(ontable b4)
(on b5 b7)
(on b6 b5)
(on b7 b8)
(ontable b8)
(clear b2)
(clear b3)
(clear b6)
)

(:goal
(and
(on b2 b7)
(on b4 b3)
(on b5 b6)
(on b6 b8)
(on b7 b4)
(on b8 b2))
)
)


