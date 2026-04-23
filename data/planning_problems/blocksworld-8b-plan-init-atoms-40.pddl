

(define (problem BW-rand-8)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7 b8  - block)

(:init
(handempty)
(ontable b1)
(ontable b2)
(ontable b3)
(on b4 b8)
(ontable b5)
(on b6 b3)
(on b7 b2)
(on b8 b7)
(clear b1)
(clear b4)
(clear b5)
(clear b6)
)

(:goal
(and
(on b2 b6)
(on b3 b7)
(on b5 b8)
(on b6 b4)
(on b7 b1)
(on b8 b2))
)
)


