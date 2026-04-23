

(define (problem BW-rand-8)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7 b8  - block)

(:init
(handempty)
(on b1 b5)
(on b2 b4)
(on b3 b2)
(ontable b4)
(ontable b5)
(on b6 b7)
(ontable b7)
(on b8 b3)
(clear b1)
(clear b6)
(clear b8)
)

(:goal
(and
(on b2 b6)
(on b4 b8)
(on b5 b4)
(on b6 b3)
(on b7 b5))
)
)


