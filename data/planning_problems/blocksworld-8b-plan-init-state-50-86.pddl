

(define (problem BW-rand-8)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7 b8  - block)

(:init
(handempty)
(on b1 b5)
(ontable b2)
(ontable b3)
(ontable b4)
(ontable b5)
(on b6 b1)
(on b7 b8)
(on b8 b2)
(clear b3)
(clear b4)
(clear b6)
(clear b7)
)

(:goal
(and
(on b2 b7)
(on b3 b4)
(on b4 b1)
(on b5 b8)
(on b6 b3)
(on b7 b6))
)
)


