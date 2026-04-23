

(define (problem BW-rand-8)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7 b8  - block)

(:init
(handempty)
(ontable b1)
(on b2 b3)
(ontable b3)
(ontable b4)
(ontable b5)
(on b6 b7)
(on b7 b1)
(on b8 b2)
(clear b4)
(clear b5)
(clear b6)
(clear b8)
)

(:goal
(and
(on b1 b7)
(on b2 b8)
(on b3 b4)
(on b4 b5)
(on b5 b2)
(on b6 b3)
(on b8 b1))
)
)


