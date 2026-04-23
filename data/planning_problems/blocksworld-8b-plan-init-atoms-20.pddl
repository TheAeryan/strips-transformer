

(define (problem BW-rand-8)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7 b8  - block)

(:init
(handempty)
(on b1 b7)
(on b2 b3)
(ontable b3)
(on b4 b2)
(on b5 b8)
(ontable b6)
(ontable b7)
(ontable b8)
(clear b1)
(clear b4)
(clear b5)
(clear b6)
)

(:goal
(and
(on b3 b1)
(on b4 b2)
(on b5 b6)
(on b6 b4)
(on b8 b5))
)
)


