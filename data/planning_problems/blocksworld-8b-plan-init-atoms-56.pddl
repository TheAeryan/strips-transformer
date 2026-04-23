

(define (problem BW-rand-8)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7 b8  - block)

(:init
(handempty)
(ontable b1)
(on b2 b7)
(ontable b3)
(on b4 b2)
(on b5 b4)
(ontable b6)
(on b7 b8)
(ontable b8)
(clear b1)
(clear b3)
(clear b5)
(clear b6)
)

(:goal
(and
(on b2 b5)
(on b3 b8)
(on b4 b2)
(on b5 b7)
(on b7 b3)
(on b8 b6))
)
)


