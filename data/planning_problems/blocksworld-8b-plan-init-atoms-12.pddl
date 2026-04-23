

(define (problem BW-rand-8)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7 b8  - block)

(:init
(handempty)
(ontable b1)
(on b2 b8)
(ontable b3)
(on b4 b7)
(ontable b5)
(ontable b6)
(on b7 b2)
(on b8 b5)
(clear b1)
(clear b3)
(clear b4)
(clear b6)
)

(:goal
(and
(on b2 b7)
(on b3 b4)
(on b6 b3)
(on b7 b6)
(on b8 b5))
)
)


