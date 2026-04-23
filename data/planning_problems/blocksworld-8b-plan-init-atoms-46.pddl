

(define (problem BW-rand-8)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7 b8  - block)

(:init
(handempty)
(on b1 b7)
(on b2 b4)
(ontable b3)
(ontable b4)
(on b5 b6)
(on b6 b3)
(ontable b7)
(on b8 b1)
(clear b2)
(clear b5)
(clear b8)
)

(:goal
(and
(on b1 b6)
(on b2 b5)
(on b3 b8)
(on b5 b3)
(on b7 b2)
(on b8 b1))
)
)


