

(define (problem BW-rand-8)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7 b8  - block)

(:init
(handempty)
(ontable b1)
(on b2 b7)
(ontable b3)
(on b4 b1)
(on b5 b6)
(on b6 b8)
(on b7 b3)
(ontable b8)
(clear b2)
(clear b4)
(clear b5)
)

(:goal
(and
(on b1 b5)
(on b3 b1)
(on b4 b3)
(on b5 b6)
(on b6 b8)
(on b7 b4))
)
)


