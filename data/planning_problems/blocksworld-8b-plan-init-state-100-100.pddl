

(define (problem BW-rand-8)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7 b8  - block)

(:init
(handempty)
(ontable b1)
(ontable b2)
(ontable b3)
(ontable b4)
(ontable b5)
(ontable b6)
(on b7 b8)
(on b8 b5)
(clear b1)
(clear b2)
(clear b3)
(clear b4)
(clear b6)
(clear b7)
)

(:goal
(and
(on b1 b6)
(on b2 b7)
(on b3 b2)
(on b6 b8)
(on b7 b5)
(on b8 b4))
)
)


