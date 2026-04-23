

(define (problem BW-rand-8)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7 b8  - block)

(:init
(handempty)
(on b1 b6)
(on b2 b7)
(on b3 b8)
(on b4 b1)
(on b5 b3)
(ontable b6)
(ontable b7)
(ontable b8)
(clear b2)
(clear b4)
(clear b5)
)

(:goal
(and
(on b2 b5)
(on b3 b6)
(on b5 b8)
(on b7 b4))
)
)


