

(define (problem BW-rand-8)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7 b8  - block)

(:init
(handempty)
(ontable b1)
(on b2 b1)
(on b3 b2)
(ontable b4)
(on b5 b4)
(on b6 b7)
(ontable b7)
(ontable b8)
(clear b3)
(clear b5)
(clear b6)
(clear b8)
)

(:goal
(and
(on b3 b7)
(on b4 b3)
(on b6 b2)
(on b7 b5)
(on b8 b4))
)
)


