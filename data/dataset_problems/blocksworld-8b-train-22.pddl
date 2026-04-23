

(define (problem BW-rand-8)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7 b8  - block)

(:init
(handempty)
(on b1 b3)
(ontable b2)
(ontable b3)
(ontable b4)
(on b5 b4)
(ontable b6)
(on b7 b8)
(ontable b8)
(clear b1)
(clear b2)
(clear b5)
(clear b6)
(clear b7)
)

(:goal
(and
(on b2 b8)
(on b3 b1)
(on b4 b5)
(on b5 b3)
(on b6 b2)
(on b8 b7))
)
)


