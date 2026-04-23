

(define (problem BW-rand-8)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7 b8  - block)

(:init
(handempty)
(on b1 b7)
(on b2 b8)
(on b3 b5)
(on b4 b2)
(ontable b5)
(ontable b6)
(ontable b7)
(on b8 b3)
(clear b1)
(clear b4)
(clear b6)
)

(:goal
(and
(on b4 b2)
(on b5 b8)
(on b6 b3)
(on b7 b5)
(on b8 b1))
)
)


