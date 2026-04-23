

(define (problem BW-rand-8)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7 b8  - block)

(:init
(handempty)
(on b1 b4)
(ontable b2)
(ontable b3)
(ontable b4)
(on b5 b1)
(ontable b6)
(ontable b7)
(on b8 b6)
(clear b2)
(clear b3)
(clear b5)
(clear b7)
(clear b8)
)

(:goal
(and
(on b1 b8)
(on b2 b6)
(on b3 b4)
(on b5 b1)
(on b8 b2))
)
)


