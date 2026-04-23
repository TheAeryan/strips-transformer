

(define (problem BW-rand-8)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7 b8  - block)

(:init
(handempty)
(on b1 b5)
(ontable b2)
(ontable b3)
(on b4 b6)
(on b5 b4)
(ontable b6)
(on b7 b2)
(ontable b8)
(clear b1)
(clear b3)
(clear b7)
(clear b8)
)

(:goal
(and
(on b1 b2)
(on b3 b5)
(on b4 b8)
(on b7 b4)
(on b8 b1))
)
)


