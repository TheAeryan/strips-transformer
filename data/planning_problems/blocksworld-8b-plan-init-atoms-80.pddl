

(define (problem BW-rand-8)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7 b8  - block)

(:init
(handempty)
(ontable b1)
(ontable b2)
(ontable b3)
(ontable b4)
(ontable b5)
(on b6 b5)
(on b7 b6)
(on b8 b7)
(clear b1)
(clear b2)
(clear b3)
(clear b4)
(clear b8)
)

(:goal
(and
(on b1 b3)
(on b2 b7)
(on b4 b2)
(on b7 b8)
(on b8 b5))
)
)


