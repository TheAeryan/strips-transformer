

(define (problem BW-rand-8)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7 b8  - block)

(:init
(handempty)
(on b1 b3)
(on b2 b7)
(on b3 b5)
(on b4 b1)
(ontable b5)
(ontable b6)
(ontable b7)
(ontable b8)
(clear b2)
(clear b4)
(clear b6)
(clear b8)
)

(:goal
(and
(on b2 b5)
(on b6 b2)
(on b8 b3))
)
)


