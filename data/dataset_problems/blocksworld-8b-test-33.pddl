

(define (problem BW-rand-8)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7 b8  - block)

(:init
(handempty)
(on b1 b6)
(on b2 b1)
(on b3 b7)
(ontable b4)
(on b5 b8)
(ontable b6)
(on b7 b2)
(ontable b8)
(clear b3)
(clear b4)
(clear b5)
)

(:goal
(and
(on b1 b2)
(on b3 b5)
(on b4 b7)
(on b5 b1)
(on b8 b6))
)
)


