

(define (problem BW-rand-8)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7 b8  - block)

(:init
(handempty)
(on b1 b7)
(ontable b2)
(on b3 b8)
(on b4 b2)
(on b5 b4)
(on b6 b1)
(ontable b7)
(ontable b8)
(clear b3)
(clear b5)
(clear b6)
)

(:goal
(and
(on b2 b4)
(on b3 b6)
(on b6 b8)
(on b7 b2)
(on b8 b1))
)
)


