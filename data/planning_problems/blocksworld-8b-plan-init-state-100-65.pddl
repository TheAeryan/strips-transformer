

(define (problem BW-rand-8)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7 b8  - block)

(:init
(handempty)
(ontable b1)
(ontable b2)
(on b3 b2)
(ontable b4)
(on b5 b3)
(ontable b6)
(on b7 b6)
(on b8 b4)
(clear b1)
(clear b5)
(clear b7)
(clear b8)
)

(:goal
(and
(on b2 b5)
(on b3 b2)
(on b4 b7)
(on b5 b6)
(on b6 b8)
(on b7 b1)
(on b8 b4))
)
)


