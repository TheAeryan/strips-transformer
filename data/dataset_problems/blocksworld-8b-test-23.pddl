

(define (problem BW-rand-8)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7 b8  - block)

(:init
(handempty)
(ontable b1)
(ontable b2)
(on b3 b5)
(ontable b4)
(on b5 b7)
(on b6 b3)
(on b7 b8)
(ontable b8)
(clear b1)
(clear b2)
(clear b4)
(clear b6)
)

(:goal
(and
(on b3 b7)
(on b5 b2)
(on b6 b3)
(on b7 b1)
(on b8 b5))
)
)


