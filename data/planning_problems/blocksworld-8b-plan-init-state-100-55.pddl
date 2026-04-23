

(define (problem BW-rand-8)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7 b8  - block)

(:init
(handempty)
(ontable b1)
(on b2 b8)
(ontable b3)
(ontable b4)
(on b5 b2)
(on b6 b4)
(on b7 b5)
(on b8 b1)
(clear b3)
(clear b6)
(clear b7)
)

(:goal
(and
(on b4 b3)
(on b6 b5)
(on b7 b2)
(on b8 b4))
)
)


