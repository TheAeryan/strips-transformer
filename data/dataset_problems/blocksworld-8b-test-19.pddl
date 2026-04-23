

(define (problem BW-rand-8)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7 b8  - block)

(:init
(handempty)
(ontable b1)
(ontable b2)
(on b3 b4)
(ontable b4)
(on b5 b8)
(on b6 b1)
(on b7 b6)
(on b8 b3)
(clear b2)
(clear b5)
(clear b7)
)

(:goal
(and
(on b1 b5)
(on b2 b7)
(on b3 b2)
(on b5 b3)
(on b7 b6)
(on b8 b4))
)
)


