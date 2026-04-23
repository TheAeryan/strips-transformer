

(define (problem BW-rand-8)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7 b8  - block)

(:init
(handempty)
(ontable b1)
(on b2 b8)
(ontable b3)
(on b4 b1)
(on b5 b3)
(ontable b6)
(on b7 b5)
(on b8 b7)
(clear b2)
(clear b4)
(clear b6)
)

(:goal
(and
(on b2 b8)
(on b3 b2)
(on b4 b3)
(on b5 b6)
(on b6 b1)
(on b8 b5))
)
)


