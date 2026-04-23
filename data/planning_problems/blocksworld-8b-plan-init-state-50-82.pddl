

(define (problem BW-rand-8)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7 b8  - block)

(:init
(handempty)
(on b1 b2)
(ontable b2)
(on b3 b5)
(ontable b4)
(on b5 b4)
(on b6 b8)
(on b7 b6)
(ontable b8)
(clear b1)
(clear b3)
(clear b7)
)

(:goal
(and
(on b1 b6)
(on b3 b8)
(on b4 b2)
(on b5 b4)
(on b6 b7)
(on b7 b3)
(on b8 b5))
)
)


