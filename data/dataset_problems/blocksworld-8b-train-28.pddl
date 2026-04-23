

(define (problem BW-rand-8)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7 b8  - block)

(:init
(handempty)
(on b1 b6)
(on b2 b5)
(on b3 b1)
(ontable b4)
(on b5 b8)
(ontable b6)
(ontable b7)
(on b8 b7)
(clear b2)
(clear b3)
(clear b4)
)

(:goal
(and
(on b1 b7)
(on b2 b6)
(on b4 b3)
(on b5 b4)
(on b6 b5)
(on b8 b2))
)
)


