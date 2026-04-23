

(define (problem BW-rand-7)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7  - block)

(:init
(handempty)
(ontable b1)
(on b2 b3)
(ontable b3)
(ontable b4)
(on b5 b6)
(on b6 b7)
(on b7 b4)
(clear b1)
(clear b2)
(clear b5)
)

(:goal
(and
(on b1 b2)
(on b3 b7)
(on b5 b3))
)
)


