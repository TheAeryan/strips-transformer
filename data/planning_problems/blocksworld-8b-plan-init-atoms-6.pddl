

(define (problem BW-rand-8)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7 b8  - block)

(:init
(handempty)
(on b1 b3)
(on b2 b6)
(ontable b3)
(on b4 b7)
(ontable b5)
(ontable b6)
(on b7 b8)
(on b8 b2)
(clear b1)
(clear b4)
(clear b5)
)

(:goal
(and
(on b1 b6)
(on b2 b4)
(on b3 b5)
(on b4 b8)
(on b5 b2)
(on b7 b3)
(on b8 b1))
)
)


