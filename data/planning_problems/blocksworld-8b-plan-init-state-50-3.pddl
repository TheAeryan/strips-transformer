

(define (problem BW-rand-8)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7 b8  - block)

(:init
(handempty)
(on b1 b8)
(ontable b2)
(on b3 b4)
(on b4 b1)
(ontable b5)
(on b6 b2)
(on b7 b6)
(ontable b8)
(clear b3)
(clear b5)
(clear b7)
)

(:goal
(and
(on b1 b5)
(on b2 b3)
(on b3 b6)
(on b4 b2)
(on b6 b1)
(on b7 b8)
(on b8 b4))
)
)


