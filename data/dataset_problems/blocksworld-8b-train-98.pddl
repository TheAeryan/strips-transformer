

(define (problem BW-rand-8)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7 b8  - block)

(:init
(handempty)
(ontable b1)
(on b2 b5)
(ontable b3)
(on b4 b8)
(ontable b5)
(on b6 b4)
(on b7 b2)
(ontable b8)
(clear b1)
(clear b3)
(clear b6)
(clear b7)
)

(:goal
(and
(on b2 b7)
(on b3 b1)
(on b4 b3)
(on b6 b4)
(on b7 b8)
(on b8 b5))
)
)


