

(define (problem BW-rand-8)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7 b8  - block)

(:init
(handempty)
(on b1 b5)
(on b2 b4)
(ontable b3)
(ontable b4)
(on b5 b6)
(ontable b6)
(on b7 b2)
(on b8 b7)
(clear b1)
(clear b3)
(clear b8)
)

(:goal
(and
(on b1 b7)
(on b2 b4)
(on b3 b2)
(on b4 b6)
(on b5 b1)
(on b6 b8)
(on b8 b5))
)
)


