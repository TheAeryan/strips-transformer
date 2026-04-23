

(define (problem BW-rand-8)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7 b8  - block)

(:init
(handempty)
(ontable b1)
(on b2 b3)
(ontable b3)
(on b4 b8)
(ontable b5)
(ontable b6)
(on b7 b5)
(ontable b8)
(clear b1)
(clear b2)
(clear b4)
(clear b6)
(clear b7)
)

(:goal
(and
(on b1 b2)
(on b2 b5)
(on b3 b6)
(on b4 b3)
(on b5 b8)
(on b6 b7))
)
)


